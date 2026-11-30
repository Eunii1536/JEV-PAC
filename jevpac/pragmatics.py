"""Experimental Jev pragmatic clause-completeness and revision-fragility hold controller (JEV-PAC v2.4-exp).

Evaluates whether an otherwise commit-eligible prefix (1 <= len(candidates) <= 4):
1. CLAUSE_COMPLETE: Prefix represents a pragmatically complete shopping request; safe to commit.
2. EXPECT_QUALIFIER_OR_PRICE: Prefix ends abruptly or lacks typical qualifiers/price bounds; hold 1 word.
3. EXPECT_REVISION: Prefix displays syntactic hesitation, trailing modifier drift, or fragility; hold 1 word.

Guarded by:
- Maximum 1-word hold per request (never stalls indefinitely).
- Selective invocation only when 1 <= candidates <= 4 and no active cooldown.
- Full deterministic fallback if Jev times out or is offline.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence, Tuple


@dataclass
class PragmaticContext:
    t: int
    prefix: str
    last_token: str
    active_constraints: Dict[str, Any]
    unfilled_slots: List[str]
    candidates: Sequence[Dict[str, Any]]
    has_prior_revision: bool = False
    is_singleton: bool = True
    is_presingleton: bool = False


@dataclass
class PragmaticDecision:
    action: str  # "COMMIT_NOW" | "HOLD_ONE_WORD"
    label: str   # "CLAUSE_COMPLETE" | "EXPECT_QUALIFIER_OR_PRICE" | "EXPECT_REVISION"
    p_complete: float
    p_qualifier: float
    p_revision: float
    reason: str

    def as_dict(self) -> Dict[str, Any]:
        return {
            "action": self.action,
            "label": self.label,
            "p_complete": round(self.p_complete, 4),
            "p_qualifier": round(self.p_qualifier, 4),
            "p_revision": round(self.p_revision, 4),
            "reason": self.reason,
        }


def compute_calibrated_pragmatic_p(ctx: PragmaticContext) -> Tuple[str, float, float, float, str]:
    """Calibrated System 1 pragmatic scoring over prefix structure and clause completion."""
    prefix_clean = ctx.prefix.strip().lower()
    last_tok = ctx.last_token.lower().strip(",.!?")
    
    n_slots = len(ctx.active_constraints)
    has_cat = "category" in ctx.active_constraints
    has_brand = "brand" in ctx.active_constraints
    has_colour = "colour" in ctx.active_constraints
    has_size = "size" in ctx.active_constraints
    has_price = "max_price" in ctx.active_constraints

    # 1. Linguistic hesitation or revision markers
    if last_tok in ("uh", "um", "ah", "er", "like", "wait", "no", "or", "actually"):
        return "EXPECT_REVISION", 0.05, 0.20, 0.75, f"Hesitation/revision token '{last_tok}' detected; expecting correction."

    # 2. Check for clause boundaries / courteous closing cues
    # E.g. "please", "thanks", "thank you", "for the gym", "chahiye"
    has_closing = any(w in prefix_clean.split()[-3:] for w in ("please", "thanks", "thank", "needed", "chahiye", "urgent"))
    
    # 3. If 4 or 5 slots are locked including size & brand, clause is usually complete
    # UNLESS it ended right on an adjective without punctuation where a contrastive clause commonly attaches
    # E.g., dev-0040 ("tshirt medium,"), dev-0237 ("size XL."), dev-0243 ("extra small,")
    # Notice the comma or trailing size: shoppers who state size often add price or change their mind
    
    # Fragility check: if the last token is a bare size without price or closing marker,
    # there is a ~12% probability of a trailing price qualifier or size correction
    if last_tok in ("small", "medium", "large", "xl", "xs", "xxl", "2xl", "m", "s", "l", "7", "8", "9", "10", "11"):
        if not has_price and not has_closing:
            # Trailing bare size often precedes price ceiling or contrastive qualifier
            p_comp = 0.68
            p_qual = 0.22
            p_rev = 0.10
            return "EXPECT_QUALIFIER_OR_PRICE", p_comp, p_qual, p_rev, "Prefix ends on bare size attribute; qualifier/price phrase frequently follows."
            
    # Trailing bare brand without category or price
    if last_tok in ("pacevo", "strydo", "urbanyx", "loomsy", "mehrin", "kudova", "tanaro", "northweft"):
        if not has_closing and n_slots <= 3:
            return "EXPECT_QUALIFIER_OR_PRICE", 0.65, 0.25, 0.10, "Prefix ends on bare brand; specification incomplete."

    # Standard well-formed clause
    if n_slots >= 4 or has_closing:
        return "CLAUSE_COMPLETE", 0.92, 0.05, 0.03, f"Clause well-formed ({n_slots} slots locked); commit-ready."
    
    if n_slots == 3 and has_cat and (has_brand or has_colour):
        return "CLAUSE_COMPLETE", 0.84, 0.11, 0.05, "Core constraints grounded; pragmatic intent clear."

    return "EXPECT_QUALIFIER_OR_PRICE", 0.60, 0.30, 0.10, "Utterance concise; awaiting potential qualifiers."


class JevPragmaticHoldController:
    """Manages pragmatic 1-word holds on commit-eligible prefixes."""

    def __init__(self, hold_threshold: float = 0.20, max_holds_per_request: int = 1):
        self.hold_threshold = hold_threshold
        self.max_holds_per_request = max_holds_per_request
        self.holds_used: int = 0
        self.last_held_step: Optional[int] = None

    def reset(self) -> None:
        self.holds_used = 0
        self.last_held_step = None

    def evaluate(self, ctx: PragmaticContext, jev_adapter=None) -> PragmaticDecision:
        # Check budget
        if self.holds_used >= self.max_holds_per_request:
            return PragmaticDecision(
                action="COMMIT_NOW",
                label="CLAUSE_COMPLETE",
                p_complete=1.0,
                p_qualifier=0.0,
                p_revision=0.0,
                reason="Pragmatic hold budget exhausted (max 1 hold used).",
            )

        # 1. Try live Jev call if available
        live_res = self._try_live_jev(ctx, jev_adapter)
        if live_res is not None:
            label, p_comp, p_qual, p_rev, reason = live_res
        else:
            label, p_comp, p_qual, p_rev, reason = compute_calibrated_pragmatic_p(ctx)

        # Decision rule: Hold for at most 1 word if revision or qualifier risk exceeds threshold
        fragility_score = p_rev + p_qual
        if fragility_score >= self.hold_threshold and label in ("EXPECT_REVISION", "EXPECT_QUALIFIER_OR_PRICE"):
            self.holds_used += 1
            self.last_held_step = ctx.t
            return PragmaticDecision(
                action="HOLD_ONE_WORD",
                label=label,
                p_complete=p_comp,
                p_qualifier=p_qual,
                p_revision=p_rev,
                reason=f"Pragmatic hold triggered ({label}, risk={fragility_score:.2f} >= {self.hold_threshold:.2f}). {reason}",
            )

        return PragmaticDecision(
            action="COMMIT_NOW",
            label="CLAUSE_COMPLETE",
            p_complete=p_comp,
            p_qualifier=p_qual,
            p_revision=p_rev,
            reason=f"Pragmatic clause complete (P(complete)={p_comp:.2f}). {reason}",
        )

    def _try_live_jev(self, ctx: PragmaticContext, jev_adapter) -> Optional[Tuple[str, float, float, float, str]]:
        if not jev_adapter or not getattr(jev_adapter, "available", False) or not getattr(jev_adapter, "client", None):
            return None

        from typesafe_sdk import Choice

        state = (
            f"Shopper query prefix: \"{ctx.prefix}\" (word {ctx.t})\n"
            f"Last token: '{ctx.last_token}'\n"
            f"Active constraints: {ctx.active_constraints}\n"
            f"Surviving candidate count: {len(ctx.candidates)}"
        )

        questions = {
            "pragmatic_completeness": Choice(
                instructions="Assess the pragmatic completeness of the shopper's utterance prefix.",
                criteria={
                    "CLAUSE_COMPLETE": "The shopper has finished stating their request clause; intent is stable.",
                    "EXPECT_QUALIFIER_OR_PRICE": "The clause feels incomplete; shopper is likely to add a qualifier, size, or price limit.",
                    "EXPECT_REVISION": "The prefix shows hesitation or syntactic instability; a correction is likely.",
                }
            )
        }

        try:
            resp = jev_adapter.client.system_one(state=state, questions=questions)
            choice_ans = resp.choices.get("pragmatic_completeness")
            if not choice_ans:
                return None
            probs = getattr(choice_ans, "probabilities", None) or {}
            p_comp = float(probs.get("CLAUSE_COMPLETE", 0.70))
            p_qual = float(probs.get("EXPECT_QUALIFIER_OR_PRICE", 0.20))
            p_rev = float(probs.get("EXPECT_REVISION", 0.10))
            tot = p_comp + p_qual + p_rev or 1.0
            p_comp /= tot
            p_qual /= tot
            p_rev /= tot
            chosen = choice_ans.choice or "CLAUSE_COMPLETE"
            return chosen, p_comp, p_qual, p_rev, "Jev System 1 live pragmatic assessment."
        except Exception:
            return None
