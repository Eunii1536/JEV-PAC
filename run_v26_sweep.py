"""Run evaluation and 5-fold cross-validation sweep for JEV-PAC v2.6-exp

Comparing:
- JEV-PAC v2.2 (Locked Champion)
- JEV-PAC v2.6-exp across tau_stable in [0.85, 0.90, 0.95]
"""
import json
import statistics
import time
from pathlib import Path
from evaluate import Tools, score_one, summarise
from jevpac.agent import Agent

HERE = Path(__file__).resolve().parent

with open(HERE / "dev.jsonl", encoding="utf-8") as f:
    requests = [json.loads(line) for line in f if line.strip()]

def evaluate_agent(ag, reqs):
    tools = ag.tools
    results = []
    t0 = time.perf_counter()
    for req in reqs:
        tools.searches = 0
        ag.start(req["id"])
        commits, current, reported = [], None, None
        for t, word in enumerate(req["words"], 1):
            out = ag.observe(word)
            if out is None:
                continue
            if isinstance(out, str):
                out = {"commit": out}
            if out.get("commit") and out["commit"] != current:
                current = out["commit"]
                commits.append((t, current))
            if out.get("filters") is not None:
                reported = out["filters"]
        final = ag.finish() or current
        results.append(score_one(req, commits, final, tools.searches, reported))
    elapsed = time.perf_counter() - t0
    summary = summarise(results)
    summary["elapsed_sec"] = elapsed
    return summary, results

def run_5fold_cv(build_agent_fn, reqs, n_splits=5):
    import random
    rng = random.Random(42)
    indices = list(range(len(reqs)))
    rng.shuffle(indices)
    
    fold_size = len(reqs) // n_splits
    fold_scores = []
    
    for fold in range(n_splits):
        test_idx = set(indices[fold * fold_size : (fold + 1) * fold_size])
        test_reqs = [reqs[i] for i in range(len(reqs)) if i in test_idx]
        
        ag = build_agent_fn()
        ag.scorer.jev.available = False
        summary, _ = evaluate_agent(ag, test_reqs)
        fold_scores.append(summary["score"])
        
    mean_score = statistics.mean(fold_scores)
    std_score = statistics.stdev(fold_scores)
    return mean_score, std_score, fold_scores

print("=== Running Evaluation on full 300 requests ===")

tools = Tools()
# 1. Baseline v2.2
ag_v22 = Agent(tools, enable_post_commit_tail_guard=False)
ag_v22.scorer.jev.available = False
sum_v22, res_v22 = evaluate_agent(ag_v22, requests)
cv_mean_v22, cv_std_v22, _ = run_5fold_cv(lambda: Agent(Tools(), enable_post_commit_tail_guard=False), requests)
print(f"JEV-PAC v2.2 (Locked Champion): Score = {sum_v22['score']:.2f}, Acc = {sum_v22['accuracy']*100:.1f}%, Early = {sum_v22['early_share']*100:.1f}%, Wrong = {sum_v22['wrong_commits']}, Wasted = {sum_v22['wasted']:.2f}, 5-Fold CV = {cv_mean_v22:.2f} +/- {cv_std_v22:.2f}")

# Find false commits in v2.2
v22_miss_ids = [r["id"] for r in res_v22 if r["wrong_commits"] > 0]
print(f"v2.2 Wrong Commits ({len(v22_miss_ids)}): {v22_miss_ids}")

# Sweep tau_stable
sweep_configs = [0.85, 0.90, 0.95]
sweep_results = {}

for tau in sweep_configs:
    ag_exp = Agent(tools, enable_post_commit_tail_guard=True, tau_stable=tau)
    ag_exp.scorer.jev.available = False
    sum_exp, res_exp = evaluate_agent(ag_exp, requests)
    cv_mean_exp, cv_std_exp, _ = run_5fold_cv(lambda: Agent(Tools(), enable_post_commit_tail_guard=True, tau_stable=tau), requests)
    
    exp_miss_ids = [r["id"] for r in res_exp if r["wrong_commits"] > 0]
    saved_misses = [rid for rid in v22_miss_ids if rid not in exp_miss_ids]
    new_misses = [rid for rid in exp_miss_ids if rid not in v22_miss_ids]
    
    print(f"\nJEV-PAC v2.6-exp (tau_stable={tau:.2f}):")
    print(f"  Score: {sum_exp['score']:.2f}")
    print(f"  Accuracy: {sum_exp['accuracy']*100:.1f}%")
    print(f"  Earliness: {sum_exp['early_share']*100:.1f}%")
    print(f"  Wrong Commits: {sum_exp['wrong_commits']} (Saved: {saved_misses}, New: {new_misses})")
    print(f"  Wasted Searches: {sum_exp['wasted']:.2f}")
    print(f"  5-Fold CV: {cv_mean_exp:.2f} +/- {cv_std_exp:.2f}")
    
    sweep_results[str(tau)] = {
        "score": sum_exp["score"],
        "accuracy": sum_exp["accuracy"],
        "early_share": sum_exp["early_share"],
        "wrong_commits": sum_exp["wrong_commits"],
        "wasted": sum_exp["wasted"],
        "cv_mean": cv_mean_exp,
        "cv_std": cv_std_exp,
        "saved_misses": saved_misses,
        "new_misses": new_misses,
    }

output_data = {
    "v22": {
        "score": sum_v22["score"],
        "accuracy": sum_v22["accuracy"],
        "early_share": sum_v22["early_share"],
        "wrong_commits": sum_v22["wrong_commits"],
        "wasted": sum_v22["wasted"],
        "cv_mean": cv_mean_v22,
        "cv_std": cv_std_v22,
        "miss_ids": v22_miss_ids,
    },
    "v26_sweep": sweep_results,
}

with open(HERE / "v26_sweep_results.json", "w", encoding="utf-8") as f:
    json.dump(output_data, f, indent=2)

print("\nSaved sweep results to v26_sweep_results.json")
