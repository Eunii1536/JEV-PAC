"""JEV-PAC agent: exact evaluator lifecycle and deterministic-first pipeline."""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from .catalogue import CatalogueAdapter, RetrievalManager
from .controller import CommitController, CommitPolicy, CommitRecord
from .parser import parse, tokenize
from .scoring import HybridScorer, ScoringContext, JevAdapter
from .state import ConstraintState
from .stopping import JevStoppingController, JevStoppingContext
from .pragmatics import JevPragmaticHoldController, PragmaticContext
from .post4hold import Post4SlotHoldController
from .tailguard import PostCommitTailGuardController, DualStabilityDecision, TailRiskCheck


class Agent:
    """Anticipatory commerce agent.

    Lifecycle (must match the starter-kit evaluator exactly)::

        agent = Agent(tools)
        agent.start(request_id)
        agent.observe(word)   # -> None / {"filters": ...} / {"commit": pid, ...}
        agent.finish()        # -> product_id or None
    """

    def __init__(
        self,
        tools,
        enable_jev_stop_policy: bool = False,
        tau_jev_stop: float = 0.90,
        enable_jev_pragmatic_hold: bool = False,
        pragmatic_hold_threshold: float = 0.25,
        enable_post4_slot_hold: bool = False,
        enable_post_commit_tail_guard: bool = False,
        tau_stable: float = 0.90,
    ):
        self.tools = tools
        self.enable_jev_stop_policy = enable_jev_stop_policy
        self.tau_jev_stop = tau_jev_stop
        self.enable_jev_pragmatic_hold = enable_jev_pragmatic_hold
        self.pragmatic_hold_threshold = pragmatic_hold_threshold
        self.enable_post4_slot_hold = enable_post4_slot_hold
        self.enable_post_commit_tail_guard = enable_post_commit_tail_guard
        self.tau_stable = tau_stable
        # One tool-backed ingestion at init; per-request lookups use the index.
        self.catalogue = CatalogueAdapter.from_tools(tools)
        self.domain = self.catalogue.domain
        # Scorer and controller need the index itself (rank/by_id), while the
        # public `domain` attribute is the structured description.
        self.scorer = HybridScorer(self.catalogue, jev=JevAdapter())
        self.policy = CommitPolicy(
            lag_price=1,
            lag_other=0,
            cooldown=2,
            max_commits=1,
            tau_commit=0.80,
            tau_margin=0.30,
            require_singleton=True,
            enable_presingleton=True,
            min_slots_presingleton=3,
            verify_with_search=True,
        )
        self.controller = CommitController(self.catalogue, self.policy)
        self.stopping_controller = JevStoppingController(tau_stop=tau_jev_stop)
        self.pragmatic_controller = JevPragmaticHoldController(hold_threshold=pragmatic_hold_threshold)
        self.post4_controller = Post4SlotHoldController()
        self.tailguard_controller = PostCommitTailGuardController(tau_stable=tau_stable)
        self.retrieval = RetrievalManager(tools, self.catalogue, budget=1, enabled=True)
        self.state = ConstraintState()
        self.words: List[str] = []
        self.request_id: str = ""
        self.last_parse = None
        self.last_candidates: List[Dict[str, Any]] = []
        self.last_scored: Optional[Dict[str, Any]] = None
        self.last_stop_decision = None
        self.last_pragmatic_decision = None
        self.commits: List[Dict[str, Any]] = []

    # -- lifecycle ---------------------------------------------------------
    def start(self, request_id: str) -> None:
        """Reset per-request state in O(1)."""
        self.request_id = request_id
        self.words = []
        self.state = ConstraintState()
        self.state.reset(request_id)
        self.controller.reset()
        self.pragmatic_controller.reset()
        self.post4_controller.reset()
        self.tailguard_controller.reset()
        self.retrieval.reset()
        self.last_parse = None
        self.last_candidates = []
        self.last_scored = None
        self.last_stop_decision = None
        self.last_pragmatic_decision = None
        self.commits = []

    def observe(self, word: str):
        """Process one word; return None/analysis dict, or a commit payload."""
        self.words.append(word)
        prefix = " ".join(self.words)
        parsed = parse(prefix)
        self.last_parse = parsed
        self.state.update(word, parsed)

        effective = parsed.effective_filters
        candidates = self.catalogue.filter(effective)
        self.last_candidates = candidates
        query_tokens = [t for t in tokenize(prefix) if t != "|"]

        # Build/score dynamic option sets.  Cap the ranking pool so a very broad
        # prefix never costs more than a few milliseconds.
        context = ScoringContext(
            prefix=prefix,
            active_constraints=effective,
            candidates=candidates if len(candidates) <= 250 else candidates[:250],
            domain=self.catalogue,
            query_tokens=query_tokens,
        )
        scored = self.scorer.build_and_score(context, top_k=8)
        self.last_scored = scored

        # Experimental stopping gate vs. locked v2.2 commit controller
        if self.enable_jev_stop_policy:
            all_slots = ("category", "brand", "colour", "size", "max_price")
            unfilled = [s for s in all_slots if s not in effective]
            is_comp = any(kw in prefix.lower() for kw in ("under", "below", "within", "up to", "upto", "less than", "max", "tak", "andar", "kam", "<="))
            steps_since_rev = (len(self.words) - self.controller.last_cue_step) if self.controller.last_cue_step > 0 else 999

            ctx = JevStoppingContext(
                t=len(self.words),
                prefix=prefix,
                active_constraints=effective,
                unfilled_slots=unfilled,
                candidates=candidates,
                has_prior_correction=(self.controller.last_cue_step > 0),
                steps_since_revision=steps_since_rev,
                price_comparator_explicit=is_comp,
                is_dangling=parsed.dangling,
                is_price_incomplete=parsed.price_incomplete,
                revision_cue_active=parsed.revision_cue,
            )
            stop_decision = self.stopping_controller.decide(ctx, jev_adapter=getattr(self.scorer, "jev", None))
            self.last_stop_decision = stop_decision

            # Invalidate ledger if previously committed product no longer satisfies constraints
            self.controller._invalidate_if_needed(len(self.words), candidates, effective)

            # Hardened gate: only 1 commit per request
            if stop_decision.action == "STOP_AND_COMMIT" and not (self.controller.ledger.committed or self.controller.hardened):
                pid = stop_decision.candidate_id
                rec = self.controller.ledger.add(CommitRecord(
                    step=len(self.words),
                    product_id=pid,
                    confidence=stop_decision.p_stop,
                    margin=stop_decision.p_stop - stop_decision.p_wait,
                    reason=stop_decision.reason,
                ))
                commit = {
                    "commit": pid,
                    "filters": dict(parsed.filters),
                    "confidence": round(stop_decision.p_stop, 4),
                    "margin": round(stop_decision.p_stop - stop_decision.p_wait, 4),
                }
                self.commits.append(commit)
                return commit

            if parsed.filters:
                return {"filters": dict(parsed.filters)}
            return None

        commit = self.controller.step(
            t=len(self.words),
            parse_result=parsed,
            candidates=candidates,
            scored=scored,
            query=prefix,
            retrieval=self.retrieval,
        )

        # Experimental Run v2.4-exp: Pragmatic & Revision-Fragility Hold
        if self.enable_jev_pragmatic_hold and commit is not None:
            # Check if Jev advises holding 1 word due to pragmatic incompleteness or revision fragility
            all_slots = ("category", "brand", "colour", "size", "max_price")
            unfilled = [s for s in all_slots if s not in effective]
            p_ctx = PragmaticContext(
                t=len(self.words),
                prefix=prefix,
                last_token=self.words[-1] if self.words else "",
                active_constraints=effective,
                unfilled_slots=unfilled,
                candidates=candidates,
                has_prior_revision=(self.controller.last_cue_step > 0),
                is_singleton=(len(candidates) == 1),
                is_presingleton=(len(candidates) > 1),
            )
            prag_dec = self.pragmatic_controller.evaluate(p_ctx, jev_adapter=getattr(self.scorer, "jev", None))
            self.last_pragmatic_decision = prag_dec
            if prag_dec.action == "HOLD_ONE_WORD":
                # Withhold commit for this step; invalidate ledger record so it does not count as committed yet
                if self.controller.ledger.records:
                    self.controller.ledger.records.pop()
                if parsed.filters:
                    return {"filters": dict(parsed.filters)}
                return None

        # Experimental Run v2.5-exp: One-shot Post-4-Attribute 1-Word Hold & Jev Re-Decision
        if self.enable_post4_slot_hold and commit is not None:
            pid = commit.get("commit")
            should_hold, hold_reason = self.post4_controller.check_hold(
                t=len(self.words),
                active_slots=effective,
                candidate_count=len(candidates),
                target_pid=pid,
            )
            if should_hold:
                # Suppress commit on step t of 4-slot transition
                if self.controller.ledger.records:
                    self.controller.ledger.records.pop()
                if parsed.filters:
                    return {"filters": dict(parsed.filters)}
                return None

        # Experimental Run v2.6-exp: Post-Commit Tail Guard & Dual Stability Check
        if self.enable_post_commit_tail_guard:
            # 1. Continuous post-commit observation & invalidation monitoring
            if self.tailguard_controller.committed_pid:
                invalidated = self.tailguard_controller.check_post_commit_invalidation(
                    t=len(self.words),
                    surviving_candidates=candidates,
                    active_constraints=effective,
                )
                if invalidated:
                    # Invalidate commit controller state so it can re-arm over surviving candidates
                    self.controller.ledger.invalidate(len(self.words), "post_commit_tail_invalidation")
                    self.controller.hardened = False
                    self.controller.pending_pid = None
                    self.controller.pending_since = None

            # 2. Pre-commit Unfinished-Tail Risk Gate & Dual Stability Agreement
            if commit is not None:
                pid = commit.get("commit")
                dual_dec = self.tailguard_controller.evaluate_dual_stability(
                    t=len(self.words),
                    words=self.words,
                    active_constraints=effective,
                    candidates=candidates,
                    candidate_pid=pid,
                    last_cue_step=self.controller.last_cue_step,
                    jev_adapter=getattr(self.scorer, "jev", None),
                )
                if dual_dec.action == "HOLD_TAIL_RISK":
                    # Withhold commit for this step; invalidate ledger record
                    if self.controller.ledger.records:
                        self.controller.ledger.records.pop()
                    if parsed.filters:
                        return {"filters": dict(parsed.filters)}
                    return None
                else:
                    self.tailguard_controller.record_commit(len(self.words), pid)

        if commit is not None:
            self.commits.append(commit)
            return commit

        # Optional analysis payload (never a commit): lets the evaluator report
        # filter accuracy at the last word.  Returning a dict without "commit"
        # is explicitly supported by the harness.
        if parsed.filters:
            return {"filters": dict(parsed.filters)}
        return None

    def finish(self):
        """Resolve the best valid product under the final active constraints."""
        prefix = " ".join(self.words)
        parsed = parse(prefix)
        self.last_parse = parsed
        # At the final word no price phrase can be extended any further, so use
        # the fully parsed filters rather than the conservative observe-time set.
        effective = dict(parsed.filters)
        candidates = self.catalogue.filter(effective)
        query_tokens = [t for t in tokenize(prefix) if t != "|"]

        def relaxation():
            # Only used when the hard parse produced zero candidates: try
            # dropping the least-certain constraint first, then rank.
            for drop in ("max_price", "size", "brand", "colour", "category"):
                f = dict(effective)
                f.pop(drop, None)
                pool = self.catalogue.filter(f)
                if pool:
                    return self.catalogue.rank(pool, query_tokens, f, k=1)
            return []

        answer = self.controller.resolve(candidates, parsed, query_tokens, relaxation=relaxation)
        if answer is None:
            # Last-resort lexical retrieval so an unsatisfiable parse still has
            # a chance on unseen wording.  The PRD prefers None over invention;
            # we only rank rows that match at least the category if present.
            fallback = self._fallback(query_tokens, effective)
            if fallback:
                answer = fallback
        return answer

    # -- helpers -----------------------------------------------------------
    def _fallback(self, query_tokens: List[str], filters: Dict[str, Any]) -> Optional[str]:
        cat = filters.get("category")
        if cat:
            pool = self.catalogue.filter({"category": cat})
        else:
            pool = self.catalogue.rows
        if not pool:
            return None
        ranked = self.catalogue.rank(pool, query_tokens, filters, k=1)
        if not ranked:
            return None
        # Require a minimum lexical signal before inventing an answer.
        q = set(query_tokens)
        pid = ranked[0]["product_id"]
        overlap = len(q & self.catalogue._row_tokens.get(pid, set()))
        return pid if overlap >= 2 else None

    # -- introspection (tests / demo / abstract) ---------------------------
    def diagnostics(self) -> Dict[str, Any]:
        return {
            "request_id": self.request_id,
            "domain": self.domain.as_dict(),
            "state": self.state.as_dict(),
            "commit_ledger": self.controller.ledger.as_list(),
            "commits": list(self.commits),
            "last_decision": self.controller.last_decision,
            "last_candidates": [r["product_id"] for r in self.last_candidates[:20]],
            "searches": self.retrieval.searches,
            "scorer": (self.last_scored or {}).get("scorer"),
            "jev_available": (self.last_scored or {}).get("jev_available", False),
            "enable_jev_stop_policy": self.enable_jev_stop_policy,
            "last_stop_decision": self.last_stop_decision.as_dict() if self.last_stop_decision else None,
        }
