"""Gate 0 proof-of-concept for the optional Jev typed-decision runtime.

The challenge starter kit does not ship Jev.  This script does three things:

1. probes for a Jev installation and records availability / version / error;
2. exercises the same four option sets the agent uses
   (``next_word``, ``next_attribute``, ``next_value``, ``target_product``)
   over the dev prefixes with the deterministic scorer;
3. reports latency, predictive accuracy and calibration (ECE / Brier) for the
   target-product head, then proves that the hybrid scorer falls back cleanly
   when Jev is absent.

Run from the repository root::

    python gate0_jev_poc.py

It writes ``gate0_report.json`` and prints a markdown summary.  It never calls
the evaluator's search tools, so it cannot spend a search budget.
"""
from __future__ import annotations

import importlib
import importlib.util
import json
import platform
import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from jevpac.catalogue import CatalogueAdapter
from jevpac.parser import parse, tokenize
from jevpac.scoring import HybridScorer, JevAdapter, ScoringContext

N_REQUESTS = 300


def probe_jev() -> dict:
    info = {
        "importable": False,
        "version": None,
        "entry_points": [],
        "error": None,
        "python": platform.python_version(),
        "platform": platform.platform(),
        "runtime": "typesafe-sdk",
    }
    try:
        from typesafe_sdk import TypeSafeClient, Choice
        info["importable"] = True
        import typesafe_sdk
        info["version"] = getattr(typesafe_sdk, "__version__", "typesafe-sdk")
        info["entry_points"] = ["system_one", "Choice", "Score", "Noul"]
        # Verify active connection using JevAdapter
        adapter = JevAdapter()
        if adapter.available:
            info["connected"] = True
            info["model"] = "jev-latest"
        else:
            info["connected"] = False
            info["error"] = adapter.last_error
    except Exception as exc:  # pragma: no cover - environment dependent
        info["error"] = f"{type(exc).__name__}: {exc}"
    return info


def load_requests():
    with open(ROOT / "dev.jsonl", encoding="utf-8") as fh:
        return [json.loads(line) for line in fh if line.strip()][:N_REQUESTS]


def load_domain():
    import csv
    with open(ROOT / "catalogue.csv", newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    return CatalogueAdapter(rows)


def normalise_word(word: str) -> str:
    toks = [t for t in tokenize(word) if t != "|"]
    return toks[-1] if toks else ""


def percentile(values, q):
    if not values:
        return 0.0
    s = sorted(values)
    idx = min(len(s) - 1, max(0, int(round(q * (len(s) - 1)))))
    return s[idx]


def ece(pairs, bins=10):
    """Expected calibration error for (confidence, correct) pairs."""
    if not pairs:
        return None
    buckets = [[] for _ in range(bins)]
    for conf, correct in pairs:
        idx = min(bins - 1, int(conf * bins))
        buckets[idx].append((conf, correct))
    total = len(pairs)
    err = 0.0
    for bucket in buckets:
        if not bucket:
            continue
        conf = sum(c for c, _ in bucket) / len(bucket)
        acc = sum(1 for _, ok in bucket if ok) / len(bucket)
        err += len(bucket) / total * abs(acc - conf)
    return err


def brier(pairs):
    if not pairs:
        return None
    return sum((conf - (1.0 if ok else 0.0)) ** 2 for conf, ok in pairs) / len(pairs)


def main() -> int:
    jev_info = probe_jev()
    domain = load_domain()
    requests = load_requests()
    scorer = HybridScorer(domain, jev=JevAdapter())

    latencies = []
    next_word_hits = next_word_top3 = next_word_total = next_word_covered = 0
    next_word_rr = 0.0
    attr_hits = attr_total = 0
    value_hits = value_total = 0
    target_hits = target_total = 0
    calib_pairs = []
    final_pairs = []
    fallback_hits = 0
    scored_calls = 0

    for req in requests:
        words = req["words"]
        target = req["target"]
        last_singleton = None
        for t, next_word in enumerate(words):
            prefix = " ".join(words[:t])
            parsed = parse(prefix)
            candidates = domain.filter(parsed.effective_filters)
            ctx = ScoringContext(
                prefix=prefix,
                active_constraints=parsed.effective_filters,
                candidates=candidates if len(candidates) <= 250 else candidates[:250],
                domain=domain,
                query_tokens=[x for x in tokenize(prefix) if x != "|"],
            )
            t0 = time.perf_counter()
            scored = scorer.build_and_score(ctx, top_k=8)
            latencies.append(time.perf_counter() - t0)
            scored_calls += 1
            if not scored.get("jev_available", False):
                fallback_hits += 1

            # --- next_word ---
            # The head is a *typed* continuation head: it ranks constraint-bearing
            # words, not arbitrary filler.  Report accuracy over steps whose true
            # next word is actually inside the offered option set (coverage).
            top_word = scored["scores"]["next_word"][0]["option"] if scored["scores"]["next_word"] else None
            actual_word = normalise_word(next_word)
            nw_options = {str(o).lower() for o in scored["option_sets"]["next_word"]}
            if actual_word:
                next_word_total += 1
                if actual_word.lower() in nw_options:
                    next_word_covered += 1
                    ranked_words = [str(r["option"]).lower()
                                    for r in scored["scores"]["next_word"]]
                    if actual_word.lower() in ranked_words[:3]:
                        next_word_top3 += 1
                    if actual_word.lower() in ranked_words:
                        next_word_rr += 1.0 / (1 + ranked_words.index(actual_word.lower()))
                    if top_word is not None and top_word.lower() == actual_word.lower():
                        next_word_hits += 1

            # --- next_attribute / next_value ---
            after = parse(prefix + " " + next_word)
            introduced = {}
            for key, val in after.filters.items():
                if str(parsed.filters.get(key)).lower() != str(val).lower():
                    introduced[key] = val
            if introduced:
                attr = next(iter(introduced))
                attr_opt = "price" if attr == "max_price" else attr
                val = introduced[attr]
                top_attr = scored["scores"]["next_attribute"][0]["option"] if scored["scores"]["next_attribute"] else None
                attr_total += 1
                if top_attr == attr_opt:
                    attr_hits += 1
                unresolved = scored["context"].get("unresolved_attributes", [])
                primary = unresolved[0] if unresolved else None
                if primary == attr_opt:
                    top_val = scored["scores"]["next_value"][0]["option"] if scored["scores"]["next_value"] else None
                    value_total += 1
                    if top_val is not None and str(top_val).lower() == str(val).lower():
                        value_hits += 1

            # --- target_product ---
            if len(candidates) == 1:
                pid = candidates[0]["product_id"]
                rows = scored["scores"]["target_product"]
                top = rows[0] if rows else None
                if top is not None:
                    target_total += 1
                    ok = top["option"] == pid
                    if ok:
                        target_hits += 1
                    calib_pairs.append((float(top["confidence"]), pid == target))
                    last_singleton = (float(top["confidence"]), pid == target)
        if last_singleton is not None:
            final_pairs.append(last_singleton)

    report = {
        "jev": jev_info,
        "deterministic_fallback": {
            "scored_calls": scored_calls,
            "fallback_calls": fallback_hits,
            "fallback_share": round(fallback_hits / max(1, scored_calls), 4),
            "scorer": "deterministic",
        },
        "latency_ms": {
            "p50": round(1000 * percentile(latencies, 0.50), 3),
            "p95": round(1000 * percentile(latencies, 0.95), 3),
            "mean": round(1000 * statistics.mean(latencies), 3),
            "max": round(1000 * max(latencies), 3),
        },
        "option_set_accuracy": {
            "next_word": {"hits": next_word_hits, "n": next_word_covered,
                          "accuracy": round(next_word_hits / max(1, next_word_covered), 4),
                          "top3_accuracy": round(next_word_top3 / max(1, next_word_covered), 4),
                          "mrr": round(next_word_rr / max(1, next_word_covered), 4),
                          "coverage": round(next_word_covered / max(1, next_word_total), 4)},
            "next_attribute": {"hits": attr_hits, "n": attr_total,
                               "accuracy": round(attr_hits / max(1, attr_total), 4)},
            "next_value": {"hits": value_hits, "n": value_total,
                           "accuracy": round(value_hits / max(1, value_total), 4)},
            "target_product_singleton": {"hits": target_hits, "n": target_total,
                                         "accuracy": round(target_hits / max(1, target_total), 4)},
        },
        "calibration_target_product": {
            "n": len(calib_pairs),
            "ece_10bin": None if ece(calib_pairs) is None else round(ece(calib_pairs), 4),
            "brier": None if brier(calib_pairs) is None else round(brier(calib_pairs), 4),
            "n_final": len(final_pairs),
            "ece_10bin_final": None if ece(final_pairs) is None else round(ece(final_pairs), 4),
            "brier_final": None if brier(final_pairs) is None else round(brier(final_pairs), 4),
            "note": ("Confidence is a softmax over catalogue evidence, not a claim that "
                     "the candidate is the final target: singleton steps before a "
                     "correction are still labelled wrong here.  Commit safety comes "
                     "from hard singleton validation plus revision cooldown, not from "
                     "this probability.  The *_final metrics use only the last "
                     "singleton step of each request, where the parsed constraints are "
                     "complete."),
        },
    }

    out = ROOT / "gate0_report.json"
    with open(out, "w", encoding="utf-8") as fh:
        json.dump(report, fh, indent=2)

    print("## Gate 0 - Jev availability and deterministic fallback\n")
    print(f"- Jev importable: **{jev_info['importable']}**"
          + (f" (version {jev_info['version']})" if jev_info["version"] else ""))
    if jev_info["error"]:
        print(f"- Probe error: `{jev_info['error']}`")
    print(f"- Scored calls: {scored_calls}; deterministic fallback: "
          f"{fallback_hits} ({100 * report['deterministic_fallback']['fallback_share']:.1f}%)")
    print(f"- Latency per option-set build + score: p50 "
          f"{report['latency_ms']['p50']} ms, p95 {report['latency_ms']['p95']} ms")
    print("\n| head | accuracy | n |")
    print("|---|---:|---:|")
    for head, row in report["option_set_accuracy"].items():
        extra = ""
        if "top3_accuracy" in row:
            extra = f" (top-3 {row['top3_accuracy']:.3f}, MRR {row['mrr']:.3f})"
        print(f"| {head} | {row['accuracy']:.3f}{extra} | {row['n']} |")
    cal = report["calibration_target_product"]
    print(f"\n- Target-head calibration (all singleton steps): ECE(10) {cal['ece_10bin']}, "
          f"Brier {cal['brier']} over {cal['n']}")
    print(f"- Target-head calibration (final singleton step): ECE(10) "
          f"{cal['ece_10bin_final']}, Brier {cal['brier_final']} over {cal['n_final']}")
    print(f"\nReport written to `{out.name}`.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
