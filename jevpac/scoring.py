"""Dynamic option-set construction and typed-decision scoring.

The option sets follow the JEV-PAC contract:

    next_word, next_attribute, next_value, target_product (+ __WAIT__)

Scoring is deterministic by default.  A :class:`JevAdapter` is provided so a
verified Jev runtime can be plugged in without touching the agent; when Jev is
unavailable the hybrid scorer falls back seamlessly to the deterministic ranker
and records that fact for the Gate 0 report.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence, Tuple

from .parser import tokenize

WAIT = "__WAIT__"
END = "<END>"

ATTRIBUTE_PRIORITY = ("size", "colour", "price", "brand", "category")

COMMON_NEXT_WORDS = [
    "size", "under", "below", "from", "by", "in", "and", "for", "with",
    "please", "only", "budget", "max", "upto", "if", END,
]

CONTINUATION_PRIORS = {
    "size": 0.9, "under": 0.8, "below": 0.7, "from": 0.6, "by": 0.6,
    "in": 0.7, "and": 0.5, "for": 0.4, "with": 0.3, "please": 0.2,
    "only": 0.4, "budget": 0.6, "max": 0.5, "upto": 0.4, "if": 0.2,
    END: 0.5,
}


def _softmax(scores: Sequence[float], temperature: float = 1.0) -> List[float]:
    if not scores:
        return []
    t = max(1e-6, temperature)
    mx = max(scores)
    exps = [math.exp((s - mx) / t) for s in scores]
    total = sum(exps) or 1.0
    return [e / total for e in exps]


@dataclass
class ScoringContext:
    prefix: str
    active_constraints: Dict[str, Any]
    candidates: List[Dict[str, Any]]
    domain: Any
    query_tokens: List[str] = field(default_factory=list)


class OptionSetBuilder:
    """Build compact, catalogue-grounded option sets from surviving records."""

    def __init__(self, domain):
        self.domain = domain

    def _values_present(self, attr: str, candidates: Sequence[Dict[str, Any]], limit: int = 12) -> List[str]:
        key = {"price": "price"}.get(attr, attr)
        counts: Dict[str, int] = {}
        for r in candidates:
            val = r.get(key)
            if val is None:
                continue
            sval = str(val).strip()
            if not sval:
                continue
            counts[sval] = counts.get(sval, 0) + 1
        ordered = sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))
        return [k for k, _ in ordered[:limit]]

    def unresolved(self, constraints: Dict[str, Any]) -> List[str]:
        return [a for a in ATTRIBUTE_PRIORITY
                if (a == "price" and "max_price" not in constraints)
                or (a != "price" and a not in constraints)]

    @staticmethod
    def _cue_attribute(prefix: str) -> Optional[str]:
        """Infer which attribute the *next* word is most likely to fill."""
        toks = [t for t in tokenize(prefix) if t != "|"]
        if not toks:
            return None
        last = toks[-1]
        if last in ("size", "uk", "us", "eu", "waist", "fit", "number"):
            return "size"
        if last in ("under", "below", "within", "budget", "max", "up",
                    "less", "than", "around", "about", "price", "cost"):
            return "price"
        if last in ("from", "by"):
            return "brand"
        if last in ("in", "with", "colour", "color"):
            return "colour"
        return None

    def ordered_unresolved(self, constraints: Dict[str, Any], prefix: str) -> List[str]:
        unresolved = self.unresolved(constraints)
        cued = self._cue_attribute(prefix)
        if cued in unresolved:
            unresolved.remove(cued)
            unresolved.insert(0, cued)
        return unresolved

    def build(self, context: ScoringContext, top_k: int = 8) -> Dict[str, Any]:
        cands = context.candidates
        constraints = context.active_constraints
        unresolved = self.ordered_unresolved(constraints, context.prefix)

        # Head A: next lexical continuation
        next_word: List[str] = []
        for attr in unresolved:
            if attr == "size":
                vals = self._values_present("size", cands, 4)
                if vals:
                    next_word += ["size"] + vals
            elif attr == "price":
                next_word += ["under", "below", "budget", "max"]
            elif attr == "brand":
                next_word += ["from", "by"] + self._values_present("brand", cands, 2)
            elif attr == "colour":
                next_word += self._values_present("colour", cands, 3)
            elif attr == "category":
                next_word += self._values_present("category", cands, 2)
        next_word += COMMON_NEXT_WORDS
        seen = set()
        next_word = [w for w in next_word if not (w in seen or seen.add(w))][:12]
        if END not in next_word:
            next_word.append(END)

        # Head B: next attribute and next value
        next_attribute = unresolved + ["none"]
        next_value: List[str] = []
        if unresolved:
            primary = unresolved[0]
            if primary == "price":
                next_value = self._values_present("price", cands, 12)
            elif primary == "size":
                next_value = self._values_present("size", cands, 12)
            else:
                next_value = self._values_present(primary, cands, 12)
        if not next_value:
            next_value = ["none"]

        # Head C: target product + abstain
        ranked = self.domain.rank(cands, context.query_tokens, constraints, k=top_k) if cands else []
        target_product = [r["product_id"] for r in ranked] + [WAIT]

        return {
            "context": {
                "prefix": context.prefix,
                "active_constraints": dict(constraints),
                "surviving_candidates": len(cands),
                "unresolved_attributes": unresolved,
            },
            "option_sets": {
                "next_word": next_word,
                "next_attribute": next_attribute,
                "next_value": next_value,
                "target_product": target_product,
            },
            "candidate_rows": ranked,
        }


class DeterministicScorer:
    """Catalogue-evidence scorer used when Jev is absent or unverified."""

    name = "deterministic"

    def score(self, option_sets: Dict[str, Any], context: ScoringContext) -> Dict[str, Any]:
        cands = context.candidates
        constraints = context.active_constraints
        ranked = context.domain.rank(cands, context.query_tokens, constraints, k=len(cands) or 1)
        sets = option_sets.get("option_sets", option_sets)

        # --- target product distribution ---
        target_opts = list(sets["target_product"])
        scores: List[float] = []
        for opt in target_opts:
            if opt == WAIT:
                # Abstain is attractive when the candidate pool is ambiguous.
                scores.append(-1.0 if len(cands) <= 1 else 0.6)
                continue
            row = next((r for r in ranked if r["product_id"] == opt), None)
            if row is None:
                scores.append(-5.0)
                continue
            s = float(row.get("score", 0.0))
            # Exact constraint satisfaction is mandatory; already true here.
            # Variant uniqueness: reward a fully specified size when present.
            if constraints.get("size"):
                s += 0.5
            # Metadata completeness.
            for attr in ("colour", "size", "price"):
                if str(row.get(attr, "")).strip():
                    s += 0.1
            scores.append(s)
        probs = _softmax(scores, temperature=1.0) if scores else []
        target_scores = [
            {"option": opt, "confidence": round(p, 6)}
            for opt, p in zip(target_opts, probs)
        ]

        # --- next word distribution ---
        nw = list(sets["next_word"])
        nw_scores = [CONTINUATION_PRIORS.get(w, 0.1) for w in nw]
        nw_probs = _softmax(nw_scores, temperature=0.7)
        next_word_scores = [
            {"option": w, "confidence": round(p, 6)}
            for w, p in zip(nw, nw_probs)
        ]

        # --- next attribute distribution (information gain proxy) ---
        na = list(sets["next_attribute"])
        na_scores = []
        for idx, attr in enumerate(na):
            if attr == "none":
                na_scores.append(1.2 if len(cands) <= 1 else 0.1)
                continue
            key = "price" if attr == "price" else attr
            distinct = len({str(r.get(key, "")).strip() for r in cands if str(r.get(key, "")).strip()})
            # The builder puts a cue-matched attribute first (e.g. "size" after
            # the word "size"); give that ordering a modest prior.
            na_scores.append(float(distinct) + (4.0 if idx == 0 else 0.0))
        na_probs = _softmax(na_scores, temperature=1.0)
        next_attr_scores = [
            {"option": a, "confidence": round(p, 6)}
            for a, p in zip(na, na_probs)
        ]

        # --- next value distribution (over the primary unresolved attribute) ---
        nv = list(sets["next_value"])
        unresolved = option_sets.get("context", {}).get("unresolved_attributes", [])
        primary = unresolved[0] if unresolved else ""
        key = "price" if primary == "price" else primary
        nv_counts: Dict[str, int] = {}
        for r in cands:
            val = str(r.get(key, "")).strip()
            if val in nv:
                nv_counts[val] = nv_counts.get(val, 0) + 1
        nv_scores = [max(1, nv_counts.get(v, 1)) for v in nv]
        nv_probs = _softmax([math.log(s) for s in nv_scores], temperature=1.0)
        next_value_scores = [
            {"option": v, "confidence": round(p, 6)}
            for v, p in zip(nv, nv_probs)
        ]

        return {
            "context": option_sets["context"],
            "option_sets": sets,
            "scores": {
                "next_word": next_word_scores,
                "next_attribute": next_attr_scores,
                "next_value": next_value_scores,
                "target_product": target_scores,
            },
            "scorer": self.name,
        }

    # Convenience accessor used by the commit controller.
    @staticmethod
    def target_confidence(scored: Dict[str, Any], product_id: str) -> Tuple[float, float]:
        rows = scored.get("scores", {}).get("target_product", [])
        probs = {r["option"]: float(r["confidence"]) for r in rows}
        top = probs.get(product_id, 0.0)
        runner = max((p for opt, p in probs.items() if opt != product_id), default=0.0)
        return top, top - runner


class JevAdapter:
    """Adapter for the Jev typed-decision runtime via TypeSafeClient.

    Connects to the `jev-latest` model using `typesafe-sdk`. When available,
    it executes a single system_one call with discrete Choice heads for:
      - next_attribute
      - next_value
      - target_product
    If the SDK or API key is absent or a call fails, it gracefully falls back
    to the deterministic catalogue ranker.
    """

    def __init__(self, model_name: str = "jev-latest", client=None, api_key: Optional[str] = None):
        self.model_name = model_name
        self.client = client
        self.available = False
        self.last_error: Optional[str] = None
        self._init_client(api_key)

    def _init_client(self, api_key: Optional[str] = None) -> None:
        if self.client is not None:
            self.available = True
            return
        import os
        from pathlib import Path
        # Auto-load from .env if present
        env_file = Path(".env")
        if env_file.exists():
            for line in env_file.read_text(encoding="utf-8").splitlines():
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    k, v = line.split("=", 1)
                    k, v = k.strip(), v.strip()
                    if k in ("TYPESAFE_API_KEY", "JEVAPIKEY") and not os.environ.get("TYPESAFE_API_KEY"):
                        os.environ["TYPESAFE_API_KEY"] = v

        key = api_key or os.environ.get("TYPESAFE_API_KEY") or os.environ.get("JEVAPIKEY")
        if not key:
            self.last_error = "No TYPESAFE_API_KEY or JEVAPIKEY configured."
            self.available = False
            return

        try:
            from typesafe_sdk import TypeSafeClient
            self.client = TypeSafeClient(model=self.model_name, api_key=key)
            self.available = True
        except Exception as exc:
            self.last_error = f"{type(exc).__name__}: {exc}"
            self.available = False

    def score(self, option_sets: Dict[str, Any], context: ScoringContext) -> Optional[Dict[str, Any]]:
        if not self.available or self.client is None:
            return None

        from typesafe_sdk import Choice

        sets = option_sets.get("option_sets", option_sets)
        questions = {}

        # 1. next_attribute choice
        na_opts = [a for a in sets.get("next_attribute", []) if a][:6]
        if na_opts:
            crit = {a: f"User will constrain {a} next" for a in na_opts}
            questions["next_attribute"] = Choice(
                instructions="Which product attribute will the shopper specify next?",
                criteria=crit
            )

        # 2. next_value choice
        nv_opts = [str(v) for v in sets.get("next_value", []) if v and str(v) != "none"][:8]
        if nv_opts:
            crit = {v: f"Constraint value '{v}'" for v in nv_opts}
            questions["next_value"] = Choice(
                instructions="Which attribute value will the shopper mention next?",
                criteria=crit
            )

        # 3. target_product choice
        tp_opts = [p for p in sets.get("target_product", []) if p][:8]
        if tp_opts:
            crit = {}
            for pid in tp_opts:
                if pid == WAIT:
                    crit[pid] = "Wait for more user input; intent is still ambiguous"
                else:
                    row = context.domain.by_id.get(pid, {})
                    title = row.get("title", "")
                    price = row.get("price", "")
                    crit[pid] = f"{title} (Rs {price})" if title else f"Product {pid}"
            questions["target_product"] = Choice(
                instructions="Which product best fulfills the shopper request?",
                criteria=crit
            )

        if not questions:
            return None

        state = f"Shopper query prefix: \"{context.prefix}\"\nActive constraints: {context.active_constraints}"
        try:
            resp = self.client.system_one(state=state, questions=questions)
            head_scores: Dict[str, List[Dict[str, Any]]] = {}

            for qname, choice_ans in resp.choices.items():
                probs = getattr(choice_ans, "probabilities", None) or {}
                # Ensure all queried options have a score entry
                assigned = []
                for opt in questions[qname].criteria.keys():
                    p = float(probs.get(opt, 0.0))
                    assigned.append({"option": opt, "confidence": round(p, 4)})
                assigned.sort(key=lambda x: -x["confidence"])
                head_scores[qname] = assigned

            return {"scores": head_scores, "scorer": "jev-system-one"}
        except Exception as exc:
            self.last_error = f"{type(exc).__name__}: {exc}"
            return None


class HybridScorer:
    """Fuse Jev probabilities with deterministic catalogue evidence."""

    def __init__(self, domain, jev: Optional[JevAdapter] = None, jev_weight: float = 0.7):
        self.domain = domain
        self.option_builder = OptionSetBuilder(domain)
        self.deterministic = DeterministicScorer()
        self.jev = jev or JevAdapter()
        self.jev_weight = jev_weight
        self.last_scored: Optional[Dict[str, Any]] = None

    def build_and_score(self, context: ScoringContext, top_k: int = 8) -> Dict[str, Any]:
        options = self.option_builder.build(context, top_k=top_k)
        det = self.deterministic.score(options, context)
        # Gate Decision Rule (PRD Section 8 & Section 11.2):
        # The agent invokes Jev when candidate ambiguity is tight (2 <= candidates <= 6)
        # to break ties and score next_attribute/next_value/target_product.
        # Singletons already satisfy hard validation and do not need extra network latency.
        should_invoke_jev = (
            self.jev.available
            and (2 <= len(context.candidates) <= 6)
            and not context.prefix.endswith(" ")
        )
        jev = self.jev.score(options, context) if should_invoke_jev else None
        if not jev:
            det["jev_available"] = False
            if self.jev.last_error:
                det["jev_error"] = self.jev.last_error
            self.last_scored = det
            return det

        # Fuse only over options that are valid in the deterministic set.
        fused_scores: Dict[str, List[Dict[str, Any]]] = {}
        for head, det_rows in det["scores"].items():
            valid = {r["option"]: float(r["confidence"]) for r in det_rows}
            jev_rows = jev.get("scores", {}).get(head, [])
            jev_map = {r.get("option"): float(r.get("confidence", 0.0)) for r in jev_rows}
            out = []
            for opt, dp in valid.items():
                jp = jev_map.get(opt)
                if jp is None:
                    p = dp
                else:
                    p = self.jev_weight * jp + (1.0 - self.jev_weight) * dp
                out.append({"option": opt, "confidence": round(p, 6)})
            total = sum(r["confidence"] for r in out) or 1.0
            for r in out:
                r["confidence"] = round(r["confidence"] / total, 6)
            out.sort(key=lambda r: -r["confidence"])
            fused_scores[head] = out
        fused = dict(det)
        fused["scores"] = fused_scores
        fused["scorer"] = "hybrid(jev+deterministic)"
        fused["jev_available"] = True
        self.last_scored = fused
        return fused

    @staticmethod
    def target_confidence(scored: Dict[str, Any], product_id: str) -> Tuple[float, float]:
        return DeterministicScorer.target_confidence(scored, product_id)
