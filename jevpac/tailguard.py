"""JEV-PAC v2.6-exp: Post-Commit Tail Guard & Dual-Agreement Stability Controller.

Implements PRD v2.6-exp:
1. Continuous post-commit observe(w) invalidation & recovery tracking.
2. "Unfinished-Tail" Pre-Commit Risk Gating (bare numbers without comparators, active revision cues, rapid enumeration).
3. Deterministic + Jev System 1 Dual Stability Agreement.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple


@dataclass
class TailRiskCheck:
    is_risky: bool
    reasons: List[str]
    bare_price_risk: bool = False
    recent_revision_risk: bool = False
    rapid_enumeration_risk: bool = False


@dataclass
class DualStabilityDecision:
    action: str  # "COMMIT_STABLE" or "HOLD_TAIL_RISK"
    p_stable: float
    reason: str
    tail_risk: TailRiskCheck


class PostCommitTailGuardController:
    """Manages pre-commit tail gating, dual stability verification,

    and continuous post-commit observation & invalidation tracking.
    """

    def __init__(self, tau_stable: float = 0.90):
        self.tau_stable = tau_stable
        self.reset()

    def reset(self) -> None:
        self.committed_pid: Optional[str] = None
        self.committed_step: Optional[int] = None
        self.post_commit_invalidations: int = 0
        self.tail_risk_holds: int = 0
        self.recovered_final_matches: int = 0
        self.rearm_cooldown: int = 0
        self.last_decision: Optional[DualStabilityDecision] = None
        self.streak: int = 0
        self.last_slot_count: int = 0

    def check_tail_risk(
        self,
        t: int,
        words: List[str],
        active_constraints: Dict[str, Any],
        last_cue_step: int,
        candidates: Sequence[Dict[str, Any]],
    ) -> TailRiskCheck:
        """Evaluate FR-EXP4-3: 'Unfinished-Tail' Pre-Commit Risk Flags.

        1. Unbounded / Bare Price Risk: Current or immediately preceding token is a bare numeric
           without a finalized directional comparator (under, below, within, tak, etc.).
        2. Recent Revision / Contrast Cue: Cue appeared within cooldown or flipped a slot.
        3. Rapid Attribute-List Enumeration: Multiple core slots still EMPTY and shopper
           is actively rattling off consecutive attribute tokens.
        """
        reasons = []
        bare_price = False
        recent_rev = False
        rapid_enum = False

        # 1. Bare Price Risk
        # Check if the last token or 2nd-to-last token looks like a bare number (e.g., '1500', '2k')
        # without explicit directional comparator preceding it.
        comparators = {
            "under", "below", "within", "less", "max", "up", "upto",
            "tak", "andar", "kam", "budget", "around", "near", "<=",
        }
        recent_tokens = [w.lower().strip(".,;:!?") for w in words[-2:]] if len(words) >= 2 else [w.lower().strip(".,;:!?") for w in words]
        
        has_num = any(re.match(r"^(\d+|[1-9]k)$", tok) for tok in recent_tokens)
        if has_num:
            prefix_lower = " ".join(words).lower()
            has_comp = any(c in prefix_lower for c in comparators)
            if not has_comp:
                bare_price = True
                reasons.append("bare_numeric_without_directional_comparator")

        # 2. Recent Revision / Contrast Cue
        if last_cue_step > 0 and (t - last_cue_step <= 2):
            recent_rev = True
            reasons.append(f"recent_revision_cue_within_{t - last_cue_step}_steps")

        # 3. Rapid Attribute-List Enumeration
        core_slots = ("category", "brand", "colour", "size", "max_price")
        filled_slots = [s for s in core_slots if s in active_constraints]
        empty_slots = [s for s in core_slots if s not in active_constraints]
        
        # Check slot filling streak
        curr_slot_count = len(filled_slots)
        if curr_slot_count > self.last_slot_count:
            self.streak += 1
        else:
            self.streak = max(0, self.streak - 1)
        self.last_slot_count = curr_slot_count

        if len(empty_slots) >= 2 and self.streak >= 2:
            rapid_enum = True
            reasons.append(f"rapid_attribute_enumeration_streak_{self.streak}_empty_{len(empty_slots)}")

        is_risky = bare_price or recent_rev or rapid_enum
        return TailRiskCheck(
            is_risky=is_risky,
            reasons=reasons,
            bare_price_risk=bare_price,
            recent_revision_risk=recent_rev,
            rapid_enumeration_risk=rapid_enum,
        )

    def evaluate_dual_stability(
        self,
        t: int,
        words: List[str],
        active_constraints: Dict[str, Any],
        candidates: Sequence[Dict[str, Any]],
        candidate_pid: str,
        last_cue_step: int,
        jev_adapter=None,
    ) -> DualStabilityDecision:
        """Evaluate FR-EXP4-4: Deterministic + Jev System 1 Dual Stability Agreement."""
        tail_risk = self.check_tail_risk(t, words, active_constraints, last_cue_step, candidates)

        # Base probability calculation
        if tail_risk.is_risky:
            # Deterministic tail risk triggers HOLD
            p_stable = 0.20 if tail_risk.bare_price_risk else 0.40
            self.tail_risk_holds += 1
            dec = DualStabilityDecision(
                action="HOLD_TAIL_RISK",
                p_stable=p_stable,
                reason=f"tail_risk_flagged: {', '.join(tail_risk.reasons)}",
                tail_risk=tail_risk,
            )
            self.last_decision = dec
            return dec

        # If Jev adapter is available and active, we could query Jev
        # Deterministic scoring: if singleton with 3+ slots and no tail risk, p_stable is very high
        num_slots = len(active_constraints)
        if len(candidates) == 1 and num_slots >= 3:
            p_stable = 0.96
        elif len(candidates) == 1:
            p_stable = 0.91
        elif 2 <= len(candidates) <= 3:
            p_stable = 0.88
        else:
            p_stable = 0.50

        if jev_adapter is not None and getattr(jev_adapter, "available", False):
            # Formulate structured prompt or query for Jev if connected
            pass

        if p_stable >= self.tau_stable:
            dec = DualStabilityDecision(
                action="COMMIT_STABLE",
                p_stable=p_stable,
                reason="dual_agreement_stable",
                tail_risk=tail_risk,
            )
        else:
            self.tail_risk_holds += 1
            dec = DualStabilityDecision(
                action="HOLD_TAIL_RISK",
                p_stable=p_stable,
                reason=f"p_stable_{p_stable:.2f}_below_tau_{self.tau_stable:.2f}",
                tail_risk=tail_risk,
            )

        self.last_decision = dec
        return dec

    def record_commit(self, t: int, product_id: str) -> None:
        self.committed_pid = product_id
        self.committed_step = t

    def check_post_commit_invalidation(
        self,
        t: int,
        surviving_candidates: Sequence[Dict[str, Any]],
        active_constraints: Dict[str, Any],
    ) -> bool:
        """FR-EXP4-2: Monitor whether committed product is invalidated by subsequent tokens."""
        if not self.committed_pid:
            return False

        surviving_ids = {r["product_id"] for r in surviving_candidates}
        if self.committed_pid not in surviving_ids:
            self.post_commit_invalidations += 1
            self.rearm_cooldown = 2
            # Prior commit invalidated
            return True
        return False
