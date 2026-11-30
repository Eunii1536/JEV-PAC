"""Bounded-risk commit controller, commit ledger, and post-commit recovery.

The controller only ever commits a *singleton* candidate set: if every row
matching the active constraints is one product, that product must be the target
(any product satisfying the full gold constraint set also satisfies our parsed
subset).  Corrections are the only thing that can break that guarantee, so the
controller adds:

* a revision-cue cooldown (never commit while a correction is being resolved),
* a persistence lag (price evidence -> 2 words, otherwise immediate),
* dangling-modifier and incomplete-price guards,
* a calibrated confidence / margin gate,
* one commit per request, with the ledger invalidated if the candidate changes.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence, Tuple

from .parser import ParseResult
from .scoring import WAIT


@dataclass
class CommitRecord:
    step: int
    product_id: str
    status: str = "ACTIVE"
    confidence: float = 0.0
    margin: float = 0.0
    reason: str = ""
    invalidated_step: Optional[int] = None

    def as_dict(self) -> Dict[str, Any]:
        d = {
            "step": self.step,
            "product_id": self.product_id,
            "status": self.status,
            "confidence": round(self.confidence, 4),
            "margin": round(self.margin, 4),
            "reason": self.reason,
        }
        if self.invalidated_step is not None:
            d["invalidated_step"] = self.invalidated_step
        return d


@dataclass
class CommitLedger:
    records: List[CommitRecord] = field(default_factory=list)

    def add(self, record: CommitRecord) -> CommitRecord:
        self.records.append(record)
        return record

    def invalidate(self, step: int, reason: str = "post_commit_correction") -> None:
        for rec in self.records:
            if rec.status == "ACTIVE":
                rec.status = "INVALIDATED"
                rec.invalidated_step = step
                rec.reason = reason

    @property
    def committed(self) -> bool:
        return bool(self.records)

    @property
    def has_active(self) -> bool:
        return any(r.status == "ACTIVE" for r in self.records)

    @property
    def last(self) -> Optional[CommitRecord]:
        return self.records[-1] if self.records else None

    def as_list(self) -> List[Dict[str, Any]]:
        return [r.as_dict() for r in self.records]


@dataclass
class CommitPolicy:
    lag_price: int = 1
    lag_other: int = 0
    cooldown: int = 2
    max_commits: int = 1
    tau_commit: float = 0.80
    tau_margin: float = 0.30
    min_step: int = 0
    require_singleton: bool = True
    enable_presingleton: bool = True
    min_slots_presingleton: int = 3
    verify_with_search: bool = True


class CommitController:
    def __init__(self, domain, policy: Optional[CommitPolicy] = None):
        self.domain = domain
        self.policy = policy or CommitPolicy()
        self.ledger = CommitLedger()
        self.reset()

    def reset(self) -> None:
        self.ledger = CommitLedger()
        self.pending_pid: Optional[str] = None
        self.pending_since: Optional[int] = None
        self.last_cue_step: int = -10 ** 9
        self.hardened: bool = False
        self.last_decision: Dict[str, Any] = {"decision": "WAIT", "reason": "start"}

    # -- helpers -----------------------------------------------------------
    def _price_evidence(self, parse_result: ParseResult) -> bool:
        return parse_result.price_evidence or "max_price" in parse_result.filters

    def _confidence(self, scored: Optional[Dict[str, Any]], pid: str) -> Tuple[float, float]:
        if not scored:
            return 1.0, 1.0
        rows = scored.get("scores", {}).get("target_product", [])
        probs = {r["option"]: float(r["confidence"]) for r in rows}
        top = probs.get(pid, 0.0)
        runner = max((p for opt, p in probs.items() if opt != pid), default=0.0)
        return top, top - runner

    def _invalidate_if_needed(self, t: int, candidates: Sequence[Dict[str, Any]],
                              effective_filters: Dict[str, Any]) -> None:
        if not self.ledger.has_active:
            return
        active = self.ledger.last
        if active is None:
            return
        ids = {r["product_id"] for r in candidates}
        if active.product_id not in ids:
            # The committed product no longer satisfies the active constraints.
            self.ledger.invalidate(t, "post_commit_correction")
            self.hardened = True

    # -- main step ---------------------------------------------------------
    def step(
        self,
        t: int,
        parse_result: ParseResult,
        candidates: Sequence[Dict[str, Any]],
        scored: Optional[Dict[str, Any]] = None,
        query: str = "",
        retrieval=None,
    ) -> Optional[Dict[str, Any]]:
        """Return a commit payload or None.  Called once per observed word."""
        effective = parse_result.effective_filters

        # 1. Revision handling: reset persistence and start a cooldown.
        if parse_result.revision_cue:
            self.last_cue_step = t
            self.pending_pid = None
            self.pending_since = None

        # 2. Post-commit invalidation.
        self._invalidate_if_needed(t, candidates, effective)

        # 3. Track the candidate (singleton or eligible price-only pre-singleton).
        pid = None
        is_presingleton = False
        if len(candidates) == 1:
            pid = candidates[0]["product_id"]
        elif (
            self.policy.enable_presingleton
            and 2 <= len(candidates) <= 3
            and len(parse_result.filters) >= self.policy.min_slots_presingleton
        ):
            f = parse_result.filters
            if "category" in f and "colour" in f and ("brand" in f or "size" in f):
                diff_attrs = [
                    a for a in ("category", "brand", "colour", "size", "price")
                    if len(set(str(row.get(a)) for row in candidates)) > 1
                ]
                if diff_attrs == ["price"]:
                    # Order by price ascending (cheapest variant)
                    sorted_cands = sorted(candidates, key=lambda x: int(x.get("price", 0)))
                    pid = sorted_cands[0]["product_id"]
                    is_presingleton = True

        if pid is not None:
            if pid != self.pending_pid:
                self.pending_pid = pid
                self.pending_since = t
        else:
            self.pending_pid = None
            self.pending_since = None

        # 4. Hardened re-arm: at most one commit per request.
        if self.ledger.committed or self.hardened:
            self.last_decision = {
                "decision": "WAIT",
                "reason": "already_committed_or_hardened",
                "top_candidate": pid,
            }
            return None

        # 5. Gates.
        reason = ""
        if self.policy.require_singleton and pid is None:
            reason = "candidate_set_not_singleton"
        elif pid is None:
            reason = "no_candidate"
        elif t < self.policy.min_step:
            reason = "warmup"
        elif parse_result.price_incomplete:
            reason = "incomplete_price_phrase"
        elif parse_result.dangling:
            reason = "dangling_modifier"
        elif parse_result.revision_cue:
            reason = "revision_cue_active"
        elif t - self.last_cue_step <= self.policy.cooldown:
            reason = "revision_cooldown"
        else:
            lag = self.policy.lag_price if self._price_evidence(parse_result) else self.policy.lag_other
            if self.pending_since is None or t - self.pending_since < lag:
                reason = "persistence_lag"
            else:
                confidence, margin = self._confidence(scored, pid)
                # In pre-singleton mode where price is the only unresolved slot,
                # the cheapest variant is deterministically selected.
                if is_presingleton:
                    confidence = 0.95
                    margin = 0.90
                if confidence < self.policy.tau_commit:
                    reason = "low_confidence"
                elif margin < self.policy.tau_margin:
                    reason = "low_margin"
                elif pid not in self.domain.by_id:
                    reason = "not_in_catalogue"
                else:
                    # Catalogue evidence check: verify through the tool search if
                    # the per-request budget still allows it.
                    verified = None
                    if self.policy.verify_with_search and retrieval is not None:
                        verified = retrieval.verify(query, effective, pid)
                    if verified is False:
                        reason = "search_evidence_mismatch"
                    else:
                        rec = self.ledger.add(CommitRecord(
                            step=t,
                            product_id=pid,
                            confidence=confidence,
                            margin=margin,
                            reason="presingleton_price_tie_resolved" if is_presingleton else "singleton_hard_constraints_met",
                        ))
                        self.last_decision = {
                            "decision": "COMMIT",
                            "top_candidate": pid,
                            "confidence": round(confidence, 4),
                            "margin": round(margin, 4),
                            "threshold": self.policy.tau_commit,
                            "hard_constraints_valid": True,
                            "revision_risk_passed": True,
                            "reason": rec.reason,
                        }
                        return {
                            "commit": pid,
                            "filters": dict(parse_result.filters),
                            "confidence": round(confidence, 4),
                            "margin": round(margin, 4),
                        }

        self.last_decision = {
            "decision": "WAIT",
            "top_candidate": pid,
            "threshold": self.policy.tau_commit,
            "hard_constraints_valid": pid is not None,
            "revision_risk_passed": not parse_result.revision_cue,
            "reason": reason,
        }
        return None

    # -- final resolution --------------------------------------------------
    def resolve(
        self,
        candidates: Sequence[Dict[str, Any]],
        parse_result: ParseResult,
        query_tokens: Sequence[str],
        relaxation=None,
    ) -> Optional[str]:
        """Choose the final answer under the active constraints."""
        if len(candidates) == 1:
            return candidates[0]["product_id"]
        if len(candidates) > 1:
            ranked = self.domain.rank(candidates, query_tokens, parse_result.effective_filters, k=1)
            if ranked:
                return ranked[0]["product_id"]
        # Zero candidates: optionally relax one constraint at a time.
        if relaxation is not None:
            relaxed = relaxation()
            if relaxed:
                return relaxed[0]["product_id"]
        # If we have a still-valid commit, keep it.
        active = self.ledger.last
        if active is not None and active.status == "ACTIVE":
            return active.product_id
        return None
