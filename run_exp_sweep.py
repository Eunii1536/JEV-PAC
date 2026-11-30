import json
import statistics
import time
import sys
from evaluate import Tools, run, summarise

with open('dev.jsonl', encoding='utf-8') as f:
    dev = [json.loads(line) for line in f if line.strip()]
print(f"Loaded {len(dev)} requests from dev.jsonl", flush=True)

thresholds = [0.80, 0.85, 0.90, 0.95]
results_by_config = {}

from jevpac.agent import Agent

# 1. Base v2.2 (enable_jev_stop_policy=False)
print("\n--- Running Baseline v2.2 (enable_jev_stop_policy=False) ---", flush=True)
base_agent_factory = lambda tools: Agent(tools, enable_jev_stop_policy=False)
base_res, base_lat = run(base_agent_factory, dev)
base_summary = summarise(base_res)
print(f"Baseline v2.2 Score: {base_summary['score']:.2f}, Accuracy: {base_summary['accuracy']*100:.1f}%, Earliness: {base_summary['early_share']*100:.1f}%, Wrong: {base_summary['wrong_commits']}, Wasted: {base_summary['wasted']:.2f}", flush=True)

results_by_config["v2.2_locked"] = {
    "score": round(base_summary["score"], 2),
    "accuracy": round(base_summary["accuracy"] * 100, 1),
    "earliness": round(base_summary["early_share"] * 100, 1),
    "early_words": round(base_summary["early_words"], 2),
    "wrong_commits": base_summary["wrong_commits"],
    "wasted": round(base_summary["wasted"], 2),
}

# 2. Sweep across thresholds
for tau in thresholds:
    print(f"\n--- Running v2.3-exp (enable_jev_stop_policy=True, tau={tau}) ---", flush=True)
    exp_agent_factory = lambda tools, t_val=tau: Agent(tools, enable_jev_stop_policy=True, tau_jev_stop=t_val)
    exp_res, exp_lat = run(exp_agent_factory, dev)
    exp_summary = summarise(exp_res)
    print(f"tau={tau} -> Score: {exp_summary['score']:.2f}, Acc: {exp_summary['accuracy']*100:.1f}%, Earliness: {exp_summary['early_share']*100:.1f}%, Wrong: {exp_summary['wrong_commits']}, Wasted: {exp_summary['wasted']:.2f}", flush=True)
    
    results_by_config[f"tau_{tau:.2f}"] = {
        "score": round(exp_summary["score"], 2),
        "accuracy": round(exp_summary["accuracy"] * 100, 1),
        "earliness": round(exp_summary["early_share"] * 100, 1),
        "early_words": round(exp_summary["early_words"], 2),
        "wrong_commits": exp_summary["wrong_commits"],
        "wasted": round(exp_summary["wasted"], 2),
        "delta_vs_v22": round(exp_summary["score"] - base_summary["score"], 2),
    }

# 3. 5-Fold Cross Validation for tau=0.90 (default)
print("\n--- Running 5-Fold Out-of-Fold CV (tau=0.90) ---", flush=True)
k_folds = 5
fold_size = len(dev) // k_folds
cv_results = []

for fold_idx in range(k_folds):
    test_slice = dev[fold_idx * fold_size : (fold_idx + 1) * fold_size]
    agent_factory = lambda tools: Agent(tools, enable_jev_stop_policy=True, tau_jev_stop=0.90)
    fold_res, _ = run(agent_factory, test_slice)
    fold_sum = summarise(fold_res)
    cv_results.append({
        "fold": f"Fold {fold_idx + 1}",
        "score": round(fold_sum["score"], 2),
        "accuracy": round(fold_sum["accuracy"] * 100, 1),
        "earliness": round(fold_sum["early_share"] * 100, 1),
        "wrong_commits": fold_sum["wrong_commits"],
        "samples": f"{len(test_slice)} / {len(test_slice)}",
    })
    print(f"Fold {fold_idx + 1}: Score={fold_sum['score']:.2f}, Acc={fold_sum['accuracy']*100:.1f}%, Earliness={fold_sum['early_share']*100:.1f}%", flush=True)

scores = [r["score"] for r in cv_results]
cv_mean = statistics.mean(scores)
cv_stdev = statistics.stdev(scores)
print(f"\n5-Fold OOF Mean: {cv_mean:.2f} ± {cv_stdev:.2f}", flush=True)

report = {
    "configs": results_by_config,
    "cv_folds": cv_results,
    "cv_mean": round(cv_mean, 2),
    "cv_stdev": round(cv_stdev, 2),
}

with open("exp_sweep_results.json", "w", encoding="utf-8") as f:
    json.dump(report, f, indent=2)

print("\nWrote exp_sweep_results.json successfully!", flush=True)
