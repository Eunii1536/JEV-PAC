"""Incremental constraint state and correction ledger (FR-03 / FR-04).

The parser already resolves corrections with last-mention-wins semantics; this
state object records the *transitions* so the agent can expose a transparent
constraint history and support post-commit recovery analysis.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from .parser import ParseResult


@dataclass
class ConstraintState:
    request_id: str = ""
    observed_words: List[str] = field(default_factory=list)
    active_constraints: Dict[str, Any] = field(default_factory=dict)
    superseded_constraints: List[Dict[str, Any]] = field(default_factory=list)
    negated_constraints: List[Dict[str, Any]] = field(default_factory=list)
    step: int = 0

    def reset(self, request_id: str) -> None:
        self.request_id = request_id
        self.observed_words = []
        self.active_constraints = {}
        self.superseded_constraints = []
        self.negated_constraints = []
        self.step = 0

    def update(self, word: str, parse_result: ParseResult) -> None:
        self.step += 1
        self.observed_words.append(word)
        new = dict(parse_result.filters)
        old = dict(self.active_constraints)

        # Record replaced / removed values.
        for attr, old_val in old.items():
            if attr not in new:
                self.superseded_constraints.append({
                    "attribute": attr,
                    "value": old_val,
                    "step": self.step,
                    "reason": "correction" if parse_result.revision_cue else "revised",
                })
            elif str(new[attr]).lower() != str(old_val).lower():
                self.superseded_constraints.append({
                    "attribute": attr,
                    "value": old_val,
                    "step": self.step,
                    "reason": "correction" if parse_result.revision_cue else "revision",
                })

        # Explicit negation cues without a replacement (best-effort).
        if parse_result.revision_cue and not new:
            for attr, old_val in old.items():
                self.negated_constraints.append({
                    "attribute": attr,
                    "value": old_val,
                    "step": self.step,
                    "reason": "negation_cue",
                })

        self.active_constraints = new

    def as_dict(self) -> Dict[str, Any]:
        return {
            "request_id": self.request_id,
            "observed_words": list(self.observed_words),
            "active_constraints": dict(self.active_constraints),
            "superseded_constraints": list(self.superseded_constraints),
            "negated_constraints": list(self.negated_constraints),
        }
