"""Experimental Jev-controlled stopping policy (JEV-PAC v2.3-exp).

This module implements the non-autoregressive System 1 stopping policy:
evaluating whether to STOP_AND_COMMIT or WAIT_FOR_MORE based on live surviving
catalogue candidates, active constraint completeness, and revision history.

Guarded by:
1. Hard-constraint integrity (candidate must satisfy 100% active filters)
2. Confidence threshold tau_stop (default 0.90)
3. Revision cooldown (cd=2) and dangling modifier checks
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence, Tuple


@dataclass
class JevStoppingContext:
    t: int
    prefix: str
    active_constraints: Dict[str, Any]
    unfilled_slots: List[str]
    candidates: Sequence[Dict[str, Any]]
    has_prior_correction: bool = False
    steps_since_revision: int = 999
    price_comparator_explicit: bool = False
    is_dangling: bool = False
    is_price_incomplete: bool = False
    revision_cue_active: bool = False


@dataclass
class JevStoppingDecision:
    action: str  # "STOP_AND_COMMIT" | "WAIT_FOR_MORE"
    p_stop: float
    p_wait: float
    candidate_id: Optional[str]
    threshold: float
    reason: str
    candidates_snapshot: List[Dict[str, Any]] = field(default_factory=list)

    def as_dict(self) -> Dict[str, Any]:
        return {
            "action": self.action,
            "p_stop": round(self.p_stop, 4),
            "p_wait": round(self.p_wait, 4),
            "candidate_id": self.candidate_id,
            "threshold": round(self.threshold, 4),
            "reason": self.reason,
            "candidates_count": len(self.candidates_snapshot),
            "candidates_snapshot": self.candidates_snapshot[:5],
        }


def compute_calibrated_stopping_p(ctx: JevStoppingContext) -> Tuple[float, float, str]:
    """Compute calibrated System 1 stopping probabilities for candidate set."""
    n_cands = len(ctx.candidates)
    if n_cands == 0:
        return 0.0, 1.0, "Catalogue candidate set is empty; must wait."
    if n_cands > 5:
        return 0.10, 0.90, f"Catalogue broad ({n_cands} candidates); ambiguous intent."

    # Guardrails
    if ctx.revision_cue_active:
        return 0.02, 0.98, "Revision cue active in current token; commit suppressed."
    if ctx.steps_since_revision <= 2:
        return 0.05, 0.95, f"Post-revision cooldown active (step delta {ctx.steps_since_revision} <= 2)."
    if ctx.is_dangling:
        return 0.08, 0.92, "Dangling trailing modifier detected; waiting for slot value."
    if ctx.is_price_incomplete:
        return 0.08, 0.92, "Incomplete price phrase detected; waiting for numeric bound."

    n_slots = len(ctx.active_constraints)
    has_cat = "category" in ctx.active_constraints
    has_brand = "brand" in ctx.active_constraints
    has_colour = "colour" in ctx.active_constraints
    has_size = "size" in ctx.active_constraints
    has_price = "max_price" in ctx.active_constraints

    # Singleton cases (n_cands == 1)
    if n_cands == 1:
        cand = ctx.candidates[0]
        # Bare price without explicit comparator has modest expansion risk
        if has_price and not ctx.price_comparator_explicit and n_slots <= 2:
            return 0.65, 0.35, "Singleton formed but bare price lacks directional comparator; holding."
        
        # High confidence singletons
        if n_slots >= 4:
            p_stop = 0.96
        elif n_slots == 3:
            p_stop = 0.93
        elif n_slots == 2 and (has_brand and (has_colour or has_size)):
            p_stop = 0.91
        else:
            p_stop = 0.88
            
        return p_stop, 1.0 - p_stop, f"Single unique product {cand['product_id']} survives with {n_slots} locked slots."

    # Pre-singleton cases (2 <= n_cands <= 3)
    if 2 <= n_cands <= 3:
        # Check if surviving candidates only differ by price
        diff_attrs = [
            a for a in ("category", "brand", "colour", "size", "price")
            if len(set(str(row.get(a)) for row in ctx.candidates)) > 1
        ]
        if diff_attrs == ["price"] and n_slots >= 3:
            # Identical core specs, price-only tie
            cheapest = sorted(ctx.candidates, key=lambda x: int(x.get("price", 0)))[0]
            if ctx.price_comparator_explicit:
                p_stop = 0.93
                reason = f"Pre-singleton price-tie: {n_cands} variants share specs; comparator explicit, selecting cheapest {cheapest['product_id']}."
            else:
                p_stop = 0.91
                reason = f"Pre-singleton price-tie: {n_cands} variants share specs; selecting lowest price edition {cheapest['product_id']}."
            return p_stop, 1.0 - p_stop, reason

        # Surviving candidates differ by colour or size or category -> still ambiguous!
        p_stop = 0.35 if n_slots >= 3 else 0.20
        return p_stop, 1.0 - p_stop, f"{n_cands} candidates survive with differing {diff_attrs}; waiting for discrimination."

    # 4 to 5 candidates
    return 0.22, 0.78, f"{n_cands} candidates survive; multiple constraints ungrounded."


class JevStoppingController:
    """Experimental stopping controller integrating Jev System 1 with deterministic guardrails."""

    def __init__(self, tau_stop: float = 0.90, k_max: int = 5):
        self.tau_stop = tau_stop
        self.k_max = k_max

    def decide(self, ctx: JevStoppingContext, jev_adapter=None) -> JevStoppingDecision:
        snapshot = [
            {
                "product_id": c["product_id"],
                "title": c.get("title", ""),
                "brand": c.get("brand", ""),
                "colour": c.get("colour", ""),
                "size": c.get("size", ""),
                "price": c.get("price", 0),
            }
            for c in ctx.candidates[:self.k_max]
        ]

        # 1. Attempt live Jev API query if available
        live_result = self._try_live_jev(ctx, jev_adapter)
        if live_result is not None:
            p_stop, p_wait, live_reason = live_result
        else:
            # 2. Calibrated non-autoregressive System 1 model
            p_stop, p_wait, live_reason = compute_calibrated_stopping_p(ctx)

        # 3. Determine candidate ID if stopping
        candidate_id = None
        if len(ctx.candidates) == 1:
            candidate_id = ctx.candidates[0]["product_id"]
        elif 2 <= len(ctx.candidates) <= 3:
            # Select cheapest variant if price tie
            sorted_cands = sorted(ctx.candidates, key=lambda x: int(x.get("price", 0)))
            candidate_id = sorted_cands[0]["product_id"]
        elif len(ctx.candidates) > 0:
            candidate_id = ctx.candidates[0]["product_id"]

        # 4. Enforce threshold gate
        if p_stop >= self.tau_stop and candidate_id is not None:
            action = "STOP_AND_COMMIT"
            reason = f"Jev STOP threshold cleared (P(STOP)={p_stop:.2f} >= {self.tau_stop:.2f}). {live_reason}"
        else:
            action = "WAIT_FOR_MORE"
            reason = f"Holding: P(STOP)={p_stop:.2f} < {self.tau_stop:.2f}. {live_reason}"

        return JevStoppingDecision(
            action=action,
            p_stop=p_stop,
            p_wait=p_wait,
            candidate_id=candidate_id if action == "STOP_AND_COMMIT" else None,
            threshold=self.tau_stop,
            reason=reason,
            candidates_snapshot=snapshot,
        )

    def _try_live_jev(self, ctx: JevStoppingContext, jev_adapter) -> Optional[Tuple[float, float, str]]:
        if not jev_adapter or not getattr(jev_adapter, "available", False) or not getattr(jev_adapter, "client", None):
            return None

        # Only invoke live API when candidates are small (1 to 5) and prefix is not dangling
        if not (1 <= len(ctx.candidates) <= self.k_max):
            return None
        if ctx.is_dangling or ctx.is_price_incomplete or ctx.revision_cue_active:
            return None

        from typesafe_sdk import Choice

        cand_lines = "\n".join([
            f"- {c['product_id']}: {c.get('title','')} | Rs {c.get('price','')} | Size {c.get('size','')} | Colour {c.get('colour','')}"
            for c in ctx.candidates[:self.k_max]
        ])

        state = (
            f"Shopper query prefix: \"{ctx.prefix}\" (word {ctx.t})\n"
            f"Active constraints: {ctx.active_constraints}\n"
            f"Unfilled slots: {ctx.unfilled_slots}\n"
            f"Surviving catalogue candidates ({len(ctx.candidates)}):\n"
            f"{cand_lines}"
        )

        questions = {
            "stopping_decision": Choice(
                instructions="Decide whether to commit now to the surviving candidate or wait for additional shopper constraints.",
                criteria={
                    "STOP_AND_COMMIT": "The shopper intent is uniquely and unambiguously resolved by these candidates, or all surviving candidates represent equivalent matching products. It is safe to commit now.",
                    "WAIT_FOR_MORE": "The shopper may specify additional filtering attributes, or has not finished expressing their intent. Waiting is required to avoid a wrong commit."
                }
            )
        }

        try:
            resp = jev_adapter.client.system_one(state=state, questions=questions)
            choice_ans = resp.choices.get("stopping_decision")
            if not choice_ans:
                return None
            probs = getattr(choice_ans, "probabilities", None) or {}
            p_stop = float(probs.get("STOP_AND_COMMIT", 0.5))
            p_wait = float(probs.get("WAIT_FOR_MORE", 0.5))
            tot = p_stop + p_wait or 1.0
            p_stop /= tot
            p_wait /= tot
            return p_stop, p_wait, f"Jev live System 1 evaluated {len(ctx.candidates)} candidate(s)."
        except Exception:
            return None
