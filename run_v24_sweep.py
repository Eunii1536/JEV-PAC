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

# Test configurations
# 1. v2.2 Locked
# 2. v2.4-exp with hold_threshold in [0.20, 0.25, 0.30, 0.35]
configs = [
    ("v2.2_locked", False, 0.25),
    ("v2.4_exp_thresh_0.20", True, 0.20),
    ("v2.4_exp_thresh_0.25", True, 0.25),
    ("v2.4_exp_thresh_0.30", True, 0.30),
    ("v2.4_exp_thresh_0.35", True, 0.35),
]

agents = {}
for name, enable_hold, thresh in configs:
    ag = Agent(tools, enable_jev_pragmatic_hold=enable_hold, pragmatic_hold_threshold=thresh)
    ag.catalogue = cat
    ag.domain = cat.domain
    ag.scorer.jev.available = False
    ag.pragmatic_controller._try_live_jev = lambda ctx, adapter: None
    agents[name] = ag

all_results = {name: [] for name, _, _ in configs}

t0 = time.time()
for req_idx, req in enumerate(dev):
    words = req["words"]
    req_id = req["id"]

    for name, _, _ in configs:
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
print("\n=== v2.4-exp PRAGMATIC HOLD SWEEP RESULTS ===", flush=True)
for name, _, _ in configs:
    s = summarise(all_results[name])
    summary_by_config[name] = {
        "score": round(s["score"], 2),
        "accuracy": round(s["accuracy"] * 100, 1),
        "earliness": round(s["early_share"] * 100, 1),
        "early_words": round(s["early_words"], 2),
        "wrong_commits": s["wrong_commits"],
        "wasted": round(s["wasted"], 2),
    }
    print(f"{name:22}: Score={s['score']:.2f}, Acc={s['accuracy']*100:.1f}%, Earliness={s['early_share']*100:.1f}%, Wrong={s['wrong_commits']}", flush=True)

# 5-fold CV for best configuration vs v2.2
k_folds = 5
fold_size = len(dev) // k_folds

for test_name in ["v2.2_locked", "v2.4_exp_thresh_0.25"]:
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

output = {
    "configs": summary_by_config,
}

with open("v24_sweep_results.json", "w", encoding="utf-8") as f:
    json.dump(output, f, indent=2)

print("\nSaved v24_sweep_results.json successfully!", flush=True)
