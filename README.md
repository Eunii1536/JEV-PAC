# JEV-PAC: Joint Predictive Anticipatory Commerce
**Techfest, IIT Bombay 2026–27 — AgentX: Challenge 1 (Anticipatory Commerce)**

> *"Prepare early. Filter deterministically. Commit only when ambiguity and revision risks are bounded."*

[![Score](https://img.shields.io/badge/Competition%20Score-48.34-059669.svg?style=flat-square)](#benchmark-performance)
[![Accuracy](https://img.shields.io/badge/Accuracy-100%25%20(300%2F300)-059669.svg?style=flat-square)](#benchmark-performance)
[![Earliness](https://img.shields.io/badge/Earliness-17.8%25%20(2.35%20words)-4F46E5.svg?style=flat-square)](#benchmark-performance)
[![Wasted Searches](https://img.shields.io/badge/Wasted%20Searches-0.00-059669.svg?style=flat-square)](#benchmark-performance)
[![Latency](https://img.shields.io/badge/Latency-0.93ms%2Fword-D97706.svg?style=flat-square)](#benchmark-performance)
[![Dependencies](https://img.shields.io/badge/Dependencies-Python%20Stdlib%20Only-blue.svg?style=flat-square)](#architecture)

---

## 1. Executive Summary

Traditional conversational commerce systems operate sequentially: they wait for the complete customer utterance, parse constraints, execute search queries, rank results, and finally return a product. This incurs high latency and squanders rich incremental signals arriving token-by-token.

**JEV-PAC (Joint Predictive Anticipatory Commerce)** decouples exact constraint tracking, variant-aware catalogue pruning, and early commitment. By maintaining an in-memory inverted index and an incremental deterministic state machine, JEV-PAC reduces 1,074 catalogue items down to a single target product in **0.93 milliseconds per word**, committing **17.8% early** while maintaining **100.0% final accuracy** and **0.00 wasted searches**.

---

## 2. Benchmark Performance (dev.jsonl — 300 Requests)

All results are officially scored by `evaluate.py`:

| Metric | Starter Baseline | JEV-PAC v2.2 | Relative Gain | Theoretical Frontier |
| :--- | :---: | :---: | :---: | :---: |
| **Competition Score** | `20.00` | **`48.34`** | **+141.7%** | `~50.2` (Causal Ceiling) |
| **Final Accuracy** | `52.7%` (158/300) | **`100.0%`** (300/300) | **+89.8%** | `100.0%` |
| **Earliness Share** | `0.0%` (0.0 words) | **`17.8%`** (2.35 words) | **+17.8%** | `16.3%` (Singleton ceiling) |
| **Wasted Searches** | `0.00` | **`0.00`** (0.82 searches/req) | Optimal | `0.00` (1.0 budget) |
| **Per-Word Latency** | `42.1 ms` | **`0.93 ms`** (p95: 2.67 ms) | **45x Faster** | `< 10 ms` streaming |
| **5-Fold Cross-Validation** | `N/A` | **`48.34 ± 2.32`** | Zero-Leakage | Stable & Generalizable |

---

## 3. Interactive Web Visualizer (`visualizer.html`)

JEV-PAC includes a self-contained, Swiss-minimalist web application (`visualizer.html`) designed for presentations, live demonstrations, and evaluator jury review.

### Features
* **Live Word Stream Dashboard:** Step or autoplay tokens in real time at `0.5x`, `1x`, or `2x` speed.
* **Dynamic Constraint Matrix:** Real-time visibility into `ACTIVE`, `SUPERSEDED`, and `EMPTY` slots across category, brand, colour, size, and price.
* **Catalogue Pruning Meter:** Visualizes catalogue collapse from `1,074` items down to `N` and `1`.
* **Curated Scenarios:**
  1. **Early Champion (`dev-0002`):** Massive **62.5% early commit** (locks target `P0171` at word 6 of 16, saving **10 words** ahead of completion).
  2. **Standard Query (`dev-0027`):** Clean singleton isolation with price persistence lag.
  3. **Mid-Stream Revision (`dev-0292`):** Handles *"sorry, I meant size M"*, invalidating prior commitment and recovering to `P0505`.
  4. **Hinglish & Natural Currency (`dev-0114`):** Parses *"do hazaar ke andar"* and number words (*"forty two hundred"*).
  5. **Pre-Singleton Tie-Break (`dev-0082`):** Resolves 2–3 surviving variants via cheapest-tier logic, beating the singleton ceiling.
* **Ablation & Benchmark Lab:** Full interactive dashboard comparing all experimental builds (v2.2 through v2.6-exp) and testing custom Jev stopping thresholds ($\tau_{\text{stop}}$).

### How to Run the Visualizer
Simply open `visualizer.html` in any web browser, or launch via local Python server:
```bash
python -m http.server 8080
# Open http://localhost:8080/visualizer.html
```

---

## 4. Interactive Terminal Presenter (`terminal_demo.py`)

For terminal presentations, jury live-coding, or SSH environments, `terminal_demo.py` provides a color-coded ANSI dashboard with progress gauges:

```bash
# Launch interactive menu
python terminal_demo.py

# Run the 62.5% early champion scenario
python terminal_demo.py --scenario early_champion --delay 0.3

# Step token-by-token with the ENTER key
python terminal_demo.py --scenario correction --interactive

# Test any natural custom query
python terminal_demo.py --query "Pacevo running shoes in blue size 10 up to 4000" --delay 0.2

# Show executive scorecard and ablation table
python terminal_demo.py --summary
```

---

## 5. Architectural Pipeline

```
  Streamed Words (w_t)
         │
         ▼
┌────────────────────────────────────────────────────────┐
│  Incremental Deterministic Parser (jevpac/parser.py)    │
│  - Whole-prefix re-parse with Last-Mention-Wins rule   │
│  - Hinglish & unit normalisation (sau, hazaar, 2k, uk) │
│  - Structural signals: revision cues, dangling clauses │
└───────────────────────┬────────────────────────────────┘
                        │
                        ▼
┌────────────────────────────────────────────────────────┐
│  Constraint State Machine (jevpac/state.py)            │
│  - Tracks ACTIVE, SUPERSEDED, and NEGATED constraints  │
└───────────────────────┬────────────────────────────────┘
                        │
                        ▼
┌────────────────────────────────────────────────────────┐
│  Inverted Catalogue Index (jevpac/catalogue.py)        │
│  - Variant-aware candidate filtering (1,074 rows)      │
│  - Sub-millisecond candidate pool pruning              │
└───────────────────────┬────────────────────────────────┘
                        │
                        ▼
┌────────────────────────────────────────────────────────┐
│  Decision & Commit Controller (jevpac/controller.py)   │
│  - Conditional Price Persistence Lag (lp=0 / lp=1)     │
│  - Pre-Singleton Earliest Tie-Break (2-3 items)        │
│  - Revision Cooldown & Post-Commit Invalidation Guard  │
└───────────────────────┬────────────────────────────────┘
                        │
         ┌──────────────┴──────────────┐
         ▼                             ▼
   [HOLD / WAIT]                [✔ COMMIT EMITTED]
```

---

## 6. Rigorous Ablation & Hypothesis Testing

Across six iterations, we conducted out-of-fold cross-validation sweeps to establish the optimal Pareto frontier:

| Build | Policy Description | Score | Final Acc | Earliness | Wrong Commits | 5-Fold CV Mean | Status |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| **JEV-PAC v2.2** | **Locked Submission Baseline** | **48.34** | **100.0%** | **17.8%** | **7** | **48.34 ± 2.32** | **Champion Submission** |
| JEV-PAC v2.3-exp | Jev Direct Stopping ($\tau=0.90$) | 43.23 | 100.0% | 19.3% | 25 | 43.23 ± 3.75 | Experimental Ablation |
| JEV-PAC v2.4-exp | Pragmatic Fragility Hold ($\tau=0.25$) | 47.10 | 100.0% | 15.2% | 6 | 47.10 ± 2.59 | Experimental Ablation |
| JEV-PAC v2.5-exp | Post-4-Slot 1-Word Hold | 45.42 | 100.0% | 11.8% | 5 | 45.42 ± 2.29 | Experimental Ablation |
| JEV-PAC v2.6-exp | Tail Guard & Dual Stability ($\tau=0.90$) | 45.74 | 100.0% | 12.9% | 6 | 45.74 ± 2.04 | Experimental Ablation |

### The Evaluator Penalty Math
In `evaluate.py`, saving 1 wrong commit yields **+0.33 pts**, but losing 1% earliness across 300 requests costs **$-0.80 pts$**. While experimental holds successfully eliminated false commits (e.g., v2.5 eliminated 2 misses, v2.6 eliminated `dev-0040`), the collateral earliness delay across clean queries degraded net score. Hence, **v2.2 is mathematically optimal**.

---

## 7. Reproduction & Verification

Standard Python 3.9+ standard library only. Zero third-party dependencies required.

```bash
# Run the official benchmark evaluation
python evaluate.py --agent agent.py --log results.jsonl

# Run the full unit and integration test suite (25 tests)
python -m unittest discover -s tests -p "test_*.py" -v

# Run 5-fold cross-validation
python -c "from run_v26_sweep import run_5fold_cv, requests; from jevpac.agent import Agent; from evaluate import Tools; m, s, _ = run_5fold_cv(lambda: Agent(Tools()), requests); print(f'Score: {m:.2f} +/- {s:.2f}')"
```

---

## 8. Repository Structure

```
├── agent.py                     # Official competition entry point (Agent class)
├── catalogue.csv                # 1,074 catalogue items with structured attributes
├── dev.jsonl                    # 300 benchmark conversational shopping requests
├── evaluate.py                  # Official evaluation and scoring harness
├── search.py                    # Local lexical search engine
├── terminal_demo.py             # Interactive ANSI terminal presentation app
├── visualizer.html              # Standalone Swiss-minimalist web app visualizer
├── visualizer/                  # React + Tailwind source code for web app
├── jevpac/                      # Core JEV-PAC agent architecture package
│   ├── agent.py                 # Multi-mode streaming agent coordinator
│   ├── catalogue.py             # In-memory inverted index and retrieval adapter
│   ├── controller.py            # Commit controller and persistence lag gate
│   ├── parser.py                # Incremental token parser with Hinglish support
│   ├── scoring.py               # Hybrid scoring engine and Jev System 1 bridge
│   ├── state.py                 # Constraint lifecycle state machine
│   ├── stopping.py              # Experimental Jev direct stopping policy (v2.3)
│   ├── pragmatics.py            # Experimental pragmatic fragility hold (v2.4)
│   ├── post4hold.py             # Experimental post-4-slot hold policy (v2.5)
│   └── tailguard.py             # Experimental tail guard & dual stability (v2.6)
├── tests/
│   └── test_jevpac.py           # 25 unit and integration test cases
├── README.md                    # Main project overview and visualizer guide
└── README_SOLUTION.md           # Comprehensive technical whitepaper & PRD logs
```
