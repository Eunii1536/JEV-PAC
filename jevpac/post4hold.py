"""Experimental Post-4-Attribute One-Word Hold & Jev Re-Decision Controller (JEV-PAC v2.5-exp).

Implements a one-shot state machine:
- When the count of locked active core slots (category, brand, colour, size, max_price)
  transitions from < 4 to >= 4, activate a single 1-word pause (post4_hold_active = True).
- Suppress commitment at step t.
- On step t+1, clear post4_hold_active, update state, and invoke Jev System 1
  to make the re-evaluated commit decision on the updated evidence.
- Strictly one-shot per request (post4_hold_used = True) so it never loops or stalls.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence, Tuple


@dataclass
class Post4HoldState:
    hold_used: bool = False
    hold_active: bool = False
    hold_step: Optional[int] = None
    prev_slot_count: int = 0
    held_candidate_id: Optional[str] = None
    telemetry: List[Dict[str, Any]] = field(default_factory=list)


class Post4SlotHoldController:
    """One-shot 1-word hold state machine upon locking 4th attribute."""

    def __init__(self, allow_rearm: bool = False):
        self.allow_rearm = allow_rearm
        self.state = Post4HoldState()

    def reset(self) -> None:
        self.state = Post4HoldState()

    def check_hold(
        self,
        t: int,
        active_slots: Dict[str, Any],
        candidate_count: int,
        target_pid: Optional[str] = None,
    ) -> Tuple[bool, str]:
        """Check whether to suppress commit on step t.

        Returns (should_hold, reason).
        """
        # Count core slots
        core_slots = ("category", "brand", "colour", "size", "max_price")
        n_slots = sum(1 for s in core_slots if s in active_slots)

        # 1. If currently in active hold from step t-1, release now (t = hold_step + 1)
        if self.state.hold_active and self.state.hold_step == t - 1:
            self.state.hold_active = False
            self.state.telemetry.append({
                "step": t,
                "event": "RELEASE_AND_RE_EVALUATE",
                "held_pid": self.state.held_candidate_id,
                "n_slots": n_slots,
            })
            return False, "Post-4-slot hold released; evaluating step t+1 under Jev System 1."

        # 2. Check transition from < 4 to >= 4
        is_transition = (self.state.prev_slot_count < 4 and n_slots >= 4)
        self.state.prev_slot_count = n_slots

        if is_transition and not self.state.hold_used:
            self.state.hold_used = True
            self.state.hold_active = True
            self.state.hold_step = t
            self.state.held_candidate_id = target_pid
            self.state.telemetry.append({
                "step": t,
                "event": "POST4_HOLD_TRIGGERED",
                "candidate_id": target_pid,
                "n_slots": n_slots,
                "candidate_count": candidate_count,
            })
            return True, f"Post-4-attribute threshold reached ({n_slots} slots locked); pausing 1 word for modifier/revision stability."

        return False, "No post-4 hold active."
