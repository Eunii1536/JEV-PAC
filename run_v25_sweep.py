import json
import statistics
import time
import sys
from evaluate import Tools, score_one, summarise
from jevpac.catalogue import CatalogueAdapter
from jevpac.parser import parse, tokenize, set_brands, set_colours
from jevpac.agent import Agent

with open('dev.jsonl', encoding='utf-8') as f:
    dev = [json.loads(line) for line in f if line.strip()]
print(f"Loaded {len(dev)} requests from dev.jsonl", flush=True)

tools = Tools()
cat = CatalogueAdapter.from_tools(tools)
set_brands(cat.domain.attribute_values.get('brand', []))
set_colours(cat.domain.attribute_values.get('colour', []))

configs = [
    ("v2.2_locked", False),
    ("v2.5_exp_post4_hold", True),
]

agents = {}
for name, enable_p4 in configs:
    ag = Agent(tools, enable_post4_slot_hold=enable_p4)
    ag.catalogue = cat
    ag.domain = cat.domain
    ag.scorer.jev.available = False
    agents[name] = ag

all_results = {name: [] for name, _ in configs}

t0 = time.time()
for req_idx, req in enumerate(dev):
    words = req["words"]
    req_id = req["id"]

    for name, _ in configs:
        agent = agents[name]
        agent.start(req_id)
        
        commits = []
        reported = None
        current = None

        for t, w in enumerate(words, 1):
            out = agent.observe(w)
            if out is None:
                continue
            if isinstance(out, str):
                out = {"commit": out}
            if out.get("commit") and out["commit"] != current:
                current = out["commit"]
                commits.append((t, current))
            if out.get("filters") is not None:
                reported = out["filters"]
        
        final = agent.finish() or current
        s_res = score_one(req, commits, final, agent.retrieval.searches, reported)
        all_results[name].append(s_res)

    if (req_idx + 1) % 50 == 0:
        elapsed = time.time() - t0
        print(f"Processed {req_idx + 1}/{len(dev)} requests ({elapsed:.1f}s)...", flush=True)

# Summarise results
summary_by_config = {}
print("\n=== v2.5-exp POST-4-SLOT HOLD RESULTS ===", flush=True)
for name, _ in configs:
    s = summarise(all_results[name])
    summary_by_config[name] = {
        "score": round(s["score"], 2),
        "accuracy": round(s["accuracy"] * 100, 1),
        "earliness": round(s["early_share"] * 100, 1),
        "early_words": round(s["early_words"], 2),
        "wrong_commits": s["wrong_commits"],
        "wasted": round(s["wasted"], 2),
    }
    print(f"{name:20}: Score={s['score']:.2f}, Acc={s['accuracy']*100:.1f}%, Earliness={s['early_share']*100:.1f}%, Wrong={s['wrong_commits']}", flush=True)

# 5-fold CV for both
k_folds = 5
fold_size = len(dev) // k_folds

for test_name in ["v2.2_locked", "v2.5_exp_post4_hold"]:
    print(f"\n=== 5-FOLD CV FOR {test_name} ===", flush=True)
    res_list = all_results[test_name]
    cv_folds = []
    for k in range(k_folds):
        fold_slice = res_list[k * fold_size : (k + 1) * fold_size]
        fs = summarise(fold_slice)
        cv_folds.append({
            "fold": f"Fold {k + 1}",
            "score": round(fs["score"], 2),
            "accuracy": round(fs["accuracy"] * 100, 1),
            "earliness": round(fs["early_share"] * 100, 1),
            "wrong_commits": fs["wrong_commits"],
        })
        print(f"Fold {k + 1}: Score={fs['score']:.2f}, Acc={fs['accuracy']*100:.1f}%, Earliness={fs['early_share']*100:.1f}%, Wrong={fs['wrong_commits']}", flush=True)
    scores = [r["score"] for r in cv_folds]
    cv_mean = statistics.mean(scores)
    cv_stdev = statistics.stdev(scores)
    print(f"5-Fold CV Mean: {cv_mean:.2f} ± {cv_stdev:.2f}", flush=True)

# Find which misses were changed
misses_v22 = [r["id"] for r in all_results["v2.2_locked"] if r["wrong_commits"] > 0]
misses_v25 = [r["id"] for r in all_results["v2.5_exp_post4_hold"] if r["wrong_commits"] > 0]
print("\nv2.2 False Commits:", misses_v22)
print("v2.5 False Commits:", misses_v25)
print("Saved False Commits:", set(misses_v22) - set(misses_v25))
print("Newly Introduced False Commits:", set(misses_v25) - set(misses_v22))

output = {
    "configs": summary_by_config,
    "misses_v22": misses_v22,
    "misses_v25": misses_v25,
}

with open("v25_sweep_results.json", "w", encoding="utf-8") as f:
    json.dump(output, f, indent=2)

print("\nSaved v25_sweep_results.json successfully!", flush=True)
