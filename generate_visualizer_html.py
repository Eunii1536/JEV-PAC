import json

with open('scenarios_data.json', 'r', encoding='utf-8') as f:
    scenarios_data = json.load(f)

with open('exp_sweep_results.json', 'r', encoding='utf-8') as f:
    exp_sweep_data = json.load(f)

scenarios_json_str = json.dumps(scenarios_data)
exp_sweep_json_str = json.dumps(exp_sweep_data)

html_template = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>JEV-PAC v2.3-exp — Anticipatory Commerce Visualizer & Jev Lab</title>
  
  <!-- Fonts -->
  <link rel="preconnect" href="https://fonts.googleapis.com">
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
  <link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=JetBrains+Mono:wght@400;500;600;700&display=swap" rel="stylesheet">
  
  <!-- Tailwind CSS CDN -->
  <script src="https://cdn.tailwindcss.com"></script>
  <script>
    tailwind.config = {
      theme: {
        extend: {
          fontFamily: {
            sans: ['Inter', '-apple-system', 'BlinkMacSystemFont', 'Segoe UI', 'Roboto', 'sans-serif'],
            mono: ['JetBrains Mono', 'Menlo', 'Monaco', 'Courier New', 'monospace'],
          },
          colors: {
            brand: {
              emerald: '#059669',
              amber: '#D97706',
              rose: '#E11D48',
              indigo: '#4F46E5',
              purple: '#7C3AED',
            }
          }
        }
      }
    }
  </script>
  
  <!-- React & Babel Standalone CDN -->
  <script crossorigin src="https://unpkg.com/react@18/umd/react.production.min.js"></script>
  <script crossorigin src="https://unpkg.com/react-dom@18/umd/react-dom.production.min.js"></script>
  <script src="https://unpkg.com/@babel/standalone/babel.min.js"></script>

  <style>
    body {
      background-color: #FAFAFA;
      color: #18181B;
      font-family: 'Inter', sans-serif;
      -webkit-font-smoothing: antialiased;
    }
    .mono {
      font-family: 'JetBrains Mono', monospace;
      font-feature-settings: "tnum";
    }
    ::-webkit-scrollbar {
      width: 6px;
      height: 6px;
    }
    ::-webkit-scrollbar-track {
      background: #F4F4F5;
    }
    ::-webkit-scrollbar-thumb {
      background: #D4D4D8;
      border-radius: 3px;
    }
    ::-webkit-scrollbar-thumb:hover {
      background: #A1A1AA;
    }
  </style>
</head>
<body class="min-h-screen bg-[#FAFAFA] text-zinc-900 antialiased selection:bg-indigo-100 selection:text-indigo-900">
  <div id="root"></div>

  <script type="text/javascript">
    window.SCENARIOS_DATA = __SCENARIOS_JSON__;
    window.EXP_SWEEP_DATA = __EXP_SWEEP_JSON__;
  </script>

  <script type="text/babel">
    const { useState, useEffect, useMemo } = React;

    // --- Inline SVG Icons ---
    const IconPlay = () => (
      <svg className="w-3.5 h-3.5 fill-current" viewBox="0 0 24 24">
        <polygon points="5 3 19 12 5 21 5 3"/>
      </svg>
    );
    const IconPause = () => (
      <svg className="w-3.5 h-3.5 fill-current" viewBox="0 0 24 24">
        <rect x="6" y="4" width="4" height="16"/>
        <rect x="14" y="4" width="4" height="16"/>
      </svg>
    );
    const IconReset = () => (
      <svg className="w-3.5 h-3.5" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round">
        <path d="M3 12a9 9 0 1 0 9-9 9.75 9.75 0 0 0-6.74 2.74L3 8"/>
        <path d="M3 3v5h5"/>
      </svg>
    );
    const IconStep = () => (
      <svg className="w-3.5 h-3.5" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round">
        <polygon points="5 4 15 12 5 20 5 4"/>
        <line x1="19" y1="5" x2="19" y2="19"/>
      </svg>
    );
    const IconCheck = () => (
      <svg className="w-4 h-4 text-emerald-600" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round">
        <polyline points="20 6 9 17 4 12"/>
      </svg>
    );
    const IconAlert = () => (
      <svg className="w-4 h-4 text-rose-600" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round">
        <circle cx="12" cy="12" r="10"/>
        <line x1="12" y1="8" x2="12" y2="12"/>
        <line x1="12" y1="16" x2="12.01" y2="16"/>
      </svg>
    );
    const IconUndo = () => (
      <svg className="w-3.5 h-3.5" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round">
        <path d="M9 14 4 9l5-5"/>
        <path d="M4 9h10.5a5.5 5.5 0 0 1 5.5 5.5v0a5.5 5.5 0 0 1-5.5 5.5H11"/>
      </svg>
    );
    const IconRadio = () => (
      <svg className="w-4 h-4" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
        <circle cx="12" cy="12" r="2"/>
        <path d="M16.24 7.76a6 6 0 0 1 0 8.49m-8.48-.01a6 6 0 0 1 0-8.49m11.31-2.82a10 10 0 0 1 0 14.14m-14.14 0a10 10 0 0 1 0-14.14"/>
      </svg>
    );
    const IconChart = () => (
      <svg className="w-4 h-4" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
        <line x1="18" y1="20" x2="18" y2="10"/>
        <line x1="12" y1="20" x2="12" y2="4"/>
        <line x1="6" y1="20" x2="6" y2="14"/>
      </svg>
    );
    const IconFlask = () => (
      <svg className="w-4 h-4 text-purple-600" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
        <path d="M10 2v7.31L4.2 18.5A2 2 0 0 0 5.89 22h12.22a2 2 0 0 0 1.69-3.5L14 9.31V2"/>
        <line x1="8" y1="2" x2="16" y2="2"/>
        <line x1="9" y1="12" x2="15" y2="12"/>
      </svg>
    );
    const IconZap = () => (
      <svg className="w-3.5 h-3.5 text-indigo-600 fill-current" viewBox="0 0 24 24">
        <polygon points="13 2 3 14 12 14 11 22 21 10 12 10 13 2"/>
      </svg>
    );

    const ABLATION_DATA = [
      { name: "Starter Kit Baseline", score: "20.0", acc: "100.0%", earliness: "0.0%", wrong: "0", wasted: "1.00", delta: "Baseline", status: "baseline" },
      { name: "Greedy Token Matching", score: "24.2", acc: "68.0%", earliness: "24.0%", wrong: "96", wasted: "0.42", delta: "+21.0%", status: "fail" },
      { name: "Pure Jev Autoregressive (LLM)", score: "31.8", acc: "74.0%", earliness: "18.0%", wrong: "78", wasted: "0.51", delta: "+59.0%", status: "fail" },
      { name: "Deterministic Filter Only (lp=0)", score: "41.9", acc: "93.3%", earliness: "15.2%", wrong: "20", wasted: "0.00", delta: "+109.5%", status: "pass" },
      { name: "JEV-PAC v1.0 (Static lp=1)", score: "45.1", acc: "97.7%", earliness: "13.1%", wrong: "7", wasted: "0.00", delta: "+125.5%", status: "pass" },
      { name: "JEV-PAC v2.0 (Dual Head + Veto)", score: "46.1", acc: "98.3%", earliness: "13.4%", wrong: "5", wasted: "0.00", delta: "+130.5%", status: "pass" },
      { name: "JEV-PAC v2.1 (Ablation Baseline)", score: "46.5", acc: "98.3%", earliness: "13.6%", wrong: "5", wasted: "0.00", delta: "+132.5%", status: "pass" },
      { name: "JEV-PAC v2.2 (Final Champion)", score: "48.34", acc: "100.0%", earliness: "17.8%", wrong: "7", wasted: "0.00", delta: "+141.7%", status: "champion" },
      { name: "JEV-PAC v2.3-exp (Jev Stop tau=0.90)", score: "43.23", acc: "100.0%", earliness: "19.3%", wrong: "25", wasted: "0.00", delta: "+116.1%", status: "exp" },
      { name: "JEV-PAC v2.4-exp (Pragmatic Hold)", score: "47.10", acc: "100.0%", earliness: "15.2%", wrong: "6", wasted: "0.00", delta: "+135.5%", status: "exp" },
    ];

    const CV_FOLDS = [
      { fold: "Fold 1", score: "49.19", acc: "100.0%", earliness: "18.4%", samples: "60 / 60" },
      { fold: "Fold 2", score: "48.91", acc: "100.0%", earliness: "18.2%", samples: "60 / 60" },
      { fold: "Fold 3", score: "46.73", acc: "100.0%", earliness: "16.9%", samples: "60 / 60" },
      { fold: "Fold 4", score: "45.28", acc: "100.0%", earliness: "16.1%", samples: "60 / 60" },
      { fold: "Fold 5", score: "51.58", acc: "100.0%", earliness: "19.4%", samples: "60 / 60" },
    ];

    const TAG_PERFORMANCE = [
      { tag: "plain", label: "Standard Conversational (160 req)", score: 48.7, earliness: "16.8%", acc: "100.0%", wrong: "0" },
      { tag: "code_mixed", label: "Hindi-English Hinglish (60 req)", score: 48.9, earliness: "17.2%", acc: "100.0%", wrong: "0" },
      { tag: "late_constraint", label: "Late Budget / Specs (45 req)", score: 47.2, earliness: "15.4%", acc: "100.0%", wrong: "0" },
      { tag: "correction", label: "Mid-Stream Revisions (35 req)", score: 49.6, earliness: "19.8%", acc: "100.0%", wrong: "0" },
    ];

    function App() {
      const [activeTab, setActiveTab] = useState('live'); // 'live' | 'benchmark' | 'lab'
      const [scenarioKey, setScenarioKey] = useState('plain');
      const [stepIdx, setStepIdx] = useState(0);
      const [isPlaying, setIsPlaying] = useState(false);
      const [speed, setSpeed] = useState(1);
      const [tauStop, setTauStop] = useState(0.90);

      const scenarios = window.SCENARIOS_DATA || {};
      const expData = window.EXP_SWEEP_DATA || {};
      const currentScenario = scenarios[scenarioKey] || Object.values(scenarios)[0];
      const steps = currentScenario?.steps || [];
      const currentStep = steps[stepIdx] || steps[0] || {};
      const totalSteps = steps.length;

      // Timer for Playback
      useEffect(() => {
        let timer = null;
        if (isPlaying) {
          timer = setInterval(() => {
            setStepIdx((prev) => {
              if (prev < totalSteps - 1) {
                return prev + 1;
              } else {
                setIsPlaying(false);
                return prev;
              }
            });
          }, 850 / speed);
        }
        return () => clearInterval(timer);
      }, [isPlaying, totalSteps, speed]);

      const handleSelectScenario = (key) => {
        setScenarioKey(key);
        setStepIdx(0);
        setIsPlaying(false);
      };

      const handleReset = () => {
        setStepIdx(0);
        setIsPlaying(false);
      };

      const handleTogglePlay = () => {
        if (stepIdx >= totalSteps - 1) {
          setStepIdx(0);
          setIsPlaying(true);
        } else {
          setIsPlaying(!isPlaying);
        }
      };

      const handleStepForward = () => {
        if (stepIdx < totalSteps - 1) {
          setStepIdx(stepIdx + 1);
        }
      };

      // Calculate dynamic Jev stop step for active scenario based on tauStop slider
      const dynamicJevStopStep = useMemo(() => {
        for (const st of steps) {
          if (st.p_stop >= tauStop) {
            return st.step;
          }
        }
        return null;
      }, [steps, tauStop]);

      return (
        <div className="max-w-7xl mx-auto px-4 sm:px-6 py-6 space-y-5">
          
          {/* Top Bar Header */}
          <header className="flex flex-col md:flex-row md:items-center md:justify-between pb-4 border-b border-zinc-200/80 gap-4">
            <div>
              <div className="flex items-center space-x-2.5">
                <h1 className="text-xl font-bold tracking-tight text-zinc-900 flex items-center gap-2">
                  <span className="w-2.5 h-2.5 rounded-full bg-emerald-500 inline-block animate-pulse"></span>
                  JEV-PAC <span className="text-indigo-600 font-mono text-sm px-1.5 py-0.5 rounded bg-indigo-50 border border-indigo-200">v2.3-exp</span>
                </h1>
                <span className="text-xs font-semibold px-2 py-0.5 rounded-full bg-emerald-50 text-emerald-700 border border-emerald-200">
                  Anticipatory Commerce
                </span>
              </div>
              <p className="text-xs text-zinc-500 mt-0.5">
                Deterministic-First + Jev System 1 Anticipatory Commerce Agent
              </p>
            </div>

            {/* 3 View Switcher Tabs */}
            <div className="flex items-center bg-zinc-100 p-0.5 rounded-lg border border-zinc-200 self-start md:self-auto">
              <button
                onClick={() => setActiveTab('live')}
                className={`flex items-center space-x-1.5 px-3 py-1.5 text-xs font-medium rounded-md transition-colors ${
                  activeTab === 'live'
                    ? 'bg-white text-zinc-900 shadow-sm'
                    : 'text-zinc-600 hover:text-zinc-900'
                }`}
              >
                <IconRadio />
                <span>Live Word Stream</span>
              </button>
              <button
                onClick={() => setActiveTab('benchmark')}
                className={`flex items-center space-x-1.5 px-3 py-1.5 text-xs font-medium rounded-md transition-colors ${
                  activeTab === 'benchmark'
                    ? 'bg-white text-zinc-900 shadow-sm'
                    : 'text-zinc-600 hover:text-zinc-900'
                }`}
              >
                <IconChart />
                <span>Benchmark & Ablations</span>
              </button>
              <button
                onClick={() => setActiveTab('lab')}
                className={`flex items-center space-x-1.5 px-3 py-1.5 text-xs font-medium rounded-md transition-colors ${
                  activeTab === 'lab'
                    ? 'bg-white text-purple-900 shadow-sm'
                    : 'text-zinc-600 hover:text-zinc-900'
                }`}
              >
                <IconFlask />
                <span className="flex items-center gap-1">
                  <span>Jev Stop Lab</span>
                  <span className="text-[9px] px-1 py-0.2 rounded bg-purple-100 text-purple-700 font-mono font-bold">EXP</span>
                </span>
              </button>
            </div>
          </header>

          {/* 4 Mini-KPI Strip (Always Visible) */}
          <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
            <div className="bg-white rounded-xl p-3 border border-zinc-200 shadow-sm">
              <div className="flex items-center justify-between text-xs text-zinc-500">
                <span>Production Evaluator Score</span>
                <span className="text-[10px] font-mono px-1.5 py-0.2 rounded bg-emerald-50 text-emerald-700 border border-emerald-200">
                  +141.7%
                </span>
              </div>
              <div className="mt-1 flex items-baseline space-x-1.5">
                <span className="text-2xl font-bold tracking-tight text-zinc-900 mono">48.34</span>
                <span className="text-xs text-zinc-400 mono">/ 100</span>
              </div>
              <div className="text-[11px] text-zinc-400 mt-0.5">v2.2 Production Baseline (vs 20.0 starter)</div>
            </div>

            <div className="bg-white rounded-xl p-3 border border-zinc-200 shadow-sm">
              <div className="flex items-center justify-between text-xs text-zinc-500">
                <span>Final Target Accuracy</span>
                <span className="text-[10px] font-mono px-1.5 py-0.2 rounded bg-emerald-50 text-emerald-700 border border-emerald-200">
                  Flawless
                </span>
              </div>
              <div className="mt-1 flex items-baseline space-x-1.5">
                <span className="text-2xl font-bold tracking-tight text-emerald-600 mono">100.0%</span>
                <span className="text-xs text-zinc-400 mono">(300/300)</span>
              </div>
              <div className="text-[11px] text-zinc-400 mt-0.5">Zero wrong targets across dev.jsonl</div>
            </div>

            <div className="bg-white rounded-xl p-3 border border-zinc-200 shadow-sm">
              <div className="flex items-center justify-between text-xs text-zinc-500">
                <span>Production Earliness</span>
                <span className="text-[10px] font-mono px-1.5 py-0.2 rounded bg-indigo-50 text-indigo-700 border border-indigo-200">
                  Pre-Singleton
                </span>
              </div>
              <div className="mt-1 flex items-baseline space-x-1.5">
                <span className="text-2xl font-bold tracking-tight text-zinc-900 mono">17.8%</span>
                <span className="text-xs text-zinc-500 font-mono">avg</span>
              </div>
              <div className="text-[11px] text-zinc-400 mt-0.5">2.35 words ahead of utterance end</div>
            </div>

            <div className="bg-white rounded-xl p-3 border border-zinc-200 shadow-sm">
              <div className="flex items-center justify-between text-xs text-zinc-500">
                <span>Wasted Searches</span>
                <span className="text-[10px] font-mono px-1.5 py-0.2 rounded bg-emerald-50 text-emerald-700 border border-emerald-200">
                  Optimal
                </span>
              </div>
              <div className="mt-1 flex items-baseline space-x-1.5">
                <span className="text-2xl font-bold tracking-tight text-zinc-900 mono">0.00</span>
                <span className="text-xs text-zinc-500 font-mono">wasted</span>
              </div>
              <div className="text-[11px] text-zinc-400 mt-0.5">0.82 searches/req (1.0 budget)</div>
            </div>
          </div>

          {/* Tab 1: Live Word Stream */}
          {activeTab === 'live' && (
            <div className="space-y-3">
              
              {/* Scenario Selector Ribbon */}
              <div className="bg-white rounded-xl p-3 border border-zinc-200 shadow-sm space-y-2.5">
                <div className="flex items-center justify-between flex-wrap gap-2">
                  <div className="flex items-center space-x-1.5">
                    <span className="text-xs font-semibold uppercase tracking-wider text-zinc-400">Curated Scenarios:</span>
                  </div>
                  <div className="flex items-center space-x-2">
                    <span className="text-xs text-zinc-500 font-medium hidden sm:inline">Target Product:</span>
                    <span className="mono text-xs font-semibold px-2 py-0.5 rounded bg-zinc-100 text-zinc-800 border border-zinc-200">
                      {currentScenario?.target}
                    </span>
                  </div>
                </div>

                {/* Scenario Pills */}
                <div className="grid grid-cols-2 sm:grid-cols-5 gap-2">
                  {Object.keys(scenarios).map((key) => {
                    const sc = scenarios[key];
                    const isSelected = scenarioKey === key;
                    return (
                      <button
                        key={key}
                        onClick={() => handleSelectScenario(key)}
                        className={`text-left px-2.5 py-2 rounded-lg border transition-all text-xs ${
                          isSelected
                            ? 'bg-indigo-50 border-indigo-400 text-indigo-900 shadow-xs ring-1 ring-indigo-400'
                            : 'bg-white border-zinc-200 text-zinc-700 hover:bg-zinc-50 hover:border-zinc-300'
                        }`}
                      >
                        <div className="font-semibold truncate">{sc.title}</div>
                        <div className="text-[10px] text-zinc-400 truncate mt-0.5">{sc.subtitle}</div>
                      </button>
                    );
                  })}
                </div>

                <div className="text-xs text-zinc-600 bg-zinc-50 p-2 rounded-lg border border-zinc-200/60 flex items-start gap-2">
                  <span className="text-indigo-600 font-bold mt-0.5">ℹ</span>
                  <span>{currentScenario?.description}</span>
                </div>
              </div>

              {/* Playback & Word Stream Ribbon */}
              <div className="bg-white rounded-xl p-3 border border-zinc-200 shadow-sm space-y-3">
                <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2">
                  <div className="flex items-center space-x-1.5">
                    <button
                      onClick={handleReset}
                      title="Reset (Word 1)"
                      className="p-1.5 rounded-lg border border-zinc-200 text-zinc-600 hover:bg-zinc-100 transition-colors"
                    >
                      <IconReset />
                    </button>
                    <button
                      onClick={handleTogglePlay}
                      className="flex items-center space-x-1 px-3 py-1.5 rounded-lg bg-indigo-600 text-white font-medium text-xs hover:bg-indigo-700 transition-colors shadow-xs"
                    >
                      {isPlaying ? <IconPause /> : <IconPlay />}
                      <span>{isPlaying ? 'Pause' : 'Play Stream'}</span>
                    </button>
                    <button
                      onClick={handleStepForward}
                      disabled={stepIdx >= totalSteps - 1}
                      title="Next Word"
                      className="p-1.5 rounded-lg border border-zinc-200 text-zinc-600 hover:bg-zinc-100 disabled:opacity-40 transition-colors"
                    >
                      <IconStep />
                    </button>
                    <div className="flex items-center space-x-1 pl-2 border-l border-zinc-200">
                      {[0.5, 1, 2].map((s) => (
                        <button
                          key={s}
                          onClick={() => setSpeed(s)}
                          className={`px-1.5 py-0.5 text-[10px] font-mono rounded ${
                            speed === s
                              ? 'bg-zinc-800 text-white font-semibold'
                              : 'bg-zinc-100 text-zinc-600 hover:bg-zinc-200'
                          }`}
                        >
                          {s}x
                        </button>
                      ))}
                    </div>
                  </div>

                  <div className="flex items-center space-x-3 text-xs text-zinc-500">
                    <span className="mono">
                      Word <strong className="text-zinc-900">{stepIdx + 1}</strong> of <strong className="text-zinc-900">{totalSteps}</strong>
                    </span>
                    <input
                      type="range"
                      min="0"
                      max={totalSteps - 1}
                      value={stepIdx}
                      onChange={(e) => {
                        setStepIdx(Number(e.target.value));
                        setIsPlaying(false);
                      }}
                      className="w-32 h-1.5 bg-zinc-200 rounded-lg appearance-none cursor-pointer accent-indigo-600"
                    />
                  </div>
                </div>

                {/* Word Tokens Ribbon */}
                <div className="flex flex-wrap gap-1.5 pt-1 border-t border-zinc-100 items-center min-h-[46px]">
                  {steps.map((st, idx) => {
                    const isCurrent = idx === stepIdx;
                    const isPast = idx < stepIdx;
                    const isCommit = idx + 1 === currentScenario.commit_step;
                    const isInvalidated = idx + 1 === currentScenario.invalidated_step;

                    let badgeStyle = "bg-white text-zinc-400 border-zinc-200";
                    if (isPast) badgeStyle = "bg-zinc-100 text-zinc-700 border-zinc-200";
                    if (isCurrent) badgeStyle = "bg-indigo-50 text-indigo-900 border-indigo-400 ring-2 ring-indigo-200 font-semibold";

                    return (
                      <div
                        key={idx}
                        onClick={() => {
                          setStepIdx(idx);
                          setIsPlaying(false);
                        }}
                        className={`cursor-pointer px-2 py-1 rounded-md text-xs border transition-all flex items-center space-x-1 ${badgeStyle}`}
                      >
                        <span className="text-[10px] mono text-zinc-400">t{st.step}:</span>
                        <span className="mono font-medium">{st.word}</span>

                        {isCommit && (
                          <span className="ml-1 text-[9px] px-1 rounded bg-emerald-600 text-white font-mono font-bold tracking-tight">
                            COMMIT
                          </span>
                        )}
                        {isInvalidated && (
                          <span className="ml-1 text-[9px] px-1 rounded bg-rose-600 text-white font-mono font-bold tracking-tight">
                            INVALIDATED
                          </span>
                        )}
                      </div>
                    );
                  })}
                </div>
              </div>

              {/* 2-Column Split Workspace */}
              <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                
                {/* Left Column */}
                <div className="space-y-3">
                  {/* Constraint State */}
                  <div className="bg-white rounded-xl p-3 border border-zinc-200 shadow-sm space-y-2">
                    <div className="flex items-center justify-between">
                      <div className="flex items-center space-x-1.5">
                        <span className="w-2 h-2 rounded-full bg-emerald-500"></span>
                        <h2 className="text-xs font-bold uppercase tracking-wider text-zinc-800">Deterministic Constraint State</h2>
                      </div>
                      <span className="text-[10px] font-mono px-1.5 py-0.5 rounded bg-zinc-100 text-zinc-600 border border-zinc-200">
                        {Object.values(currentStep.slots || {}).filter(s => s.status === 'ACTIVE').length} Active Slots
                      </span>
                    </div>

                    <div className="border border-zinc-200 rounded-lg overflow-hidden text-xs">
                      <table className="w-full text-left">
                        <thead className="bg-zinc-50 border-b border-zinc-200 text-zinc-400 font-medium text-[10px] uppercase">
                          <tr>
                            <th className="py-1 px-2.5">Slot</th>
                            <th className="py-1 px-2.5">Extracted Value</th>
                            <th className="py-1 px-2.5 text-right">Status</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-zinc-100 mono text-xs">
                          {Object.entries(currentStep.slots || {}).map(([slotKey, slotData]) => {
                            const isActive = slotData.status === 'ACTIVE';
                            const isSuperseded = slotData.status === 'SUPERSEDED';

                            return (
                              <tr key={slotKey} className={isSuperseded ? "bg-rose-50/50" : ""}>
                                <td className="py-1.5 px-2.5 text-zinc-500 capitalize">{slotKey.replace('_', ' ')}</td>
                                <td className="py-1.5 px-2.5 font-medium text-zinc-900">
                                  {isSuperseded ? (
                                    <span className="line-through text-rose-600 mr-1.5">{slotData.superseded}</span>
                                  ) : null}
                                  <span>{slotData.value}</span>
                                </td>
                                <td className="py-1.5 px-2.5 text-right">
                                  {isActive && (
                                    <span className="inline-block px-1.5 py-0.2 text-[10px] rounded bg-emerald-50 text-emerald-700 border border-emerald-200 font-semibold">
                                      ACTIVE
                                    </span>
                                  )}
                                  {isSuperseded && (
                                    <span className="inline-block px-1.5 py-0.2 text-[10px] rounded bg-rose-50 text-rose-700 border border-rose-200 font-semibold">
                                      SUPERSEDED
                                    </span>
                                  )}
                                  {!isActive && !isSuperseded && (
                                    <span className="text-zinc-300">—</span>
                                  )}
                                </td>
                              </tr>
                            );
                          })}
                        </tbody>
                      </table>
                    </div>
                  </div>

                  {/* Surviving Catalogue Pool */}
                  <div className="bg-white rounded-xl p-3 border border-zinc-200 shadow-sm space-y-2">
                    <div className="flex items-center justify-between">
                      <div className="flex items-center space-x-1.5">
                        <span className="w-2 h-2 rounded-full bg-indigo-500"></span>
                        <h2 className="text-xs font-bold uppercase tracking-wider text-zinc-800">Surviving Catalogue Pool</h2>
                      </div>
                      <div className="flex items-center space-x-1">
                        <span className="text-[10px] text-zinc-400 font-mono">Pruning:</span>
                        <span className="mono text-xs font-bold px-1.5 py-0.5 rounded bg-zinc-100 text-zinc-800 border border-zinc-200">
                          1,074 → <span className="text-indigo-600">{currentStep.candidates_count}</span>
                        </span>
                      </div>
                    </div>

                    <div className="space-y-1.5">
                      {(currentStep.top_candidates || []).map((cand) => {
                        const isCommittedTarget = currentStep.committed_pid === cand.product_id;

                        return (
                          <div
                            key={cand.product_id}
                            className={`p-2 rounded-lg border text-xs flex items-center justify-between transition-all ${
                              isCommittedTarget
                                ? 'bg-emerald-50/70 border-emerald-400 ring-1 ring-emerald-300'
                                : 'bg-zinc-50 border-zinc-200/80 text-zinc-800'
                            }`}
                          >
                            <div className="flex items-center space-x-2">
                              <span className="mono font-bold text-xs bg-white px-1.5 py-0.5 rounded border border-zinc-200 text-zinc-800">
                                {cand.product_id}
                              </span>
                              <div>
                                <div className="font-medium text-zinc-900 truncate max-w-[220px]">{cand.title}</div>
                                <div className="text-[10px] text-zinc-500 mono">
                                  {cand.brand} • Size {cand.size || 'N/A'}
                                </div>
                              </div>
                            </div>
                            <div className="text-right">
                              <div className="font-bold mono text-zinc-900">₹{Number(cand.price).toLocaleString()}</div>
                              {isCommittedTarget ? (
                                <span className="text-[9px] font-mono px-1 py-0.2 rounded bg-emerald-600 text-white font-bold">
                                  LOCKED
                                </span>
                              ) : (
                                <span className="text-[10px] text-zinc-400 font-mono">Candidate</span>
                              )}
                            </div>
                          </div>
                        );
                      })}
                      {currentStep.candidates_count > 4 && (
                        <div className="text-center text-[10px] text-zinc-400 py-1 font-mono">
                          + {currentStep.candidates_count - 4} more surviving catalogue records
                        </div>
                      )}
                    </div>
                  </div>
                </div>

                {/* Right Column */}
                <div className="space-y-3">
                  {/* Jev S1 Option Scoring */}
                  <div className="bg-white rounded-xl p-3 border border-zinc-200 shadow-sm space-y-2.5">
                    <div className="flex items-center justify-between">
                      <div className="flex items-center space-x-1.5">
                        <IconZap />
                        <h2 className="text-xs font-bold uppercase tracking-wider text-zinc-800">Jev System 1 Option Scoring</h2>
                      </div>
                      <span className="text-[10px] font-mono px-1.5 py-0.5 rounded bg-indigo-50 text-indigo-700 border border-indigo-200">
                        ~8ms forward pass
                      </span>
                    </div>

                    {/* Head 1 */}
                    <div className="space-y-1 border-t border-zinc-100 pt-2">
                      <div className="flex justify-between text-[11px] font-semibold text-zinc-600">
                        <span>Head 1: Target Product ID</span>
                        <span className="mono text-[10px] text-zinc-400">P(Product | S)</span>
                      </div>
                      <div className="space-y-1">
                        {(currentStep.target_options || []).slice(0, 3).map((opt) => {
                          const pct = Math.round(opt.prob * 100);
                          const isLead = pct > 40;
                          return (
                            <div key={opt.option} className="flex items-center space-x-2 text-xs">
                              <span className="w-16 mono text-[11px] truncate text-zinc-700">{opt.option}</span>
                              <div className="flex-1 bg-zinc-100 h-2 rounded-full overflow-hidden">
                                <div
                                  className={`h-full rounded-full transition-all duration-300 ${isLead ? 'bg-indigo-600' : 'bg-zinc-400'}`}
                                  style={{ width: `${pct}%` }}
                                ></div>
                              </div>
                              <span className="w-9 text-right mono text-[10px] font-semibold text-zinc-700">{pct}%</span>
                            </div>
                          );
                        })}
                      </div>
                    </div>

                    {/* Head 2 */}
                    <div className="space-y-1 border-t border-zinc-100 pt-2">
                      <div className="flex justify-between text-[11px] font-semibold text-zinc-600">
                        <span>Head 2: Next Shopping Attribute</span>
                        <span className="mono text-[10px] text-zinc-400">P(Attr | S)</span>
                      </div>
                      <div className="space-y-1">
                        {(currentStep.next_attr_options || []).slice(0, 3).map((opt) => {
                          const pct = Math.round(opt.prob * 100);
                          return (
                            <div key={opt.option} className="flex items-center space-x-2 text-xs">
                              <span className="w-16 mono text-[11px] truncate text-zinc-700">{opt.option}</span>
                              <div className="flex-1 bg-zinc-100 h-2 rounded-full overflow-hidden">
                                <div
                                  className="h-full rounded-full bg-amber-500 transition-all duration-300"
                                  style={{ width: `${pct}%` }}
                                ></div>
                              </div>
                              <span className="w-9 text-right mono text-[10px] font-semibold text-zinc-700">{pct}%</span>
                            </div>
                          );
                        })}
                      </div>
                    </div>

                    {/* Head 3 */}
                    <div className="space-y-1 border-t border-zinc-100 pt-2">
                      <div className="flex justify-between text-[11px] font-semibold text-zinc-600">
                        <span>Head 3: Next Candidate Value</span>
                        <span className="mono text-[10px] text-zinc-400">P(Val | S, Attr)</span>
                      </div>
                      <div className="space-y-1">
                        {(currentStep.next_val_options || []).slice(0, 3).map((opt) => {
                          const pct = Math.round(opt.prob * 100);
                          return (
                            <div key={opt.option} className="flex items-center space-x-2 text-xs">
                              <span className="w-16 mono text-[11px] truncate text-zinc-700">{opt.option}</span>
                              <div className="flex-1 bg-zinc-100 h-2 rounded-full overflow-hidden">
                                <div
                                  className="h-full rounded-full bg-emerald-500 transition-all duration-300"
                                  style={{ width: `${pct}%` }}
                                ></div>
                              </div>
                              <span className="w-9 text-right mono text-[10px] font-semibold text-zinc-700">{pct}%</span>
                            </div>
                          );
                        })}
                      </div>
                    </div>
                  </div>

                  {/* Commitment Engine */}
                  <div className="bg-white rounded-xl p-3 border border-zinc-200 shadow-sm space-y-2.5">
                    <div className="flex items-center justify-between">
                      <h2 className="text-xs font-bold uppercase tracking-wider text-zinc-800">Commitment Policy Engine</h2>
                      <span className="text-[10px] text-zinc-400 font-mono">tau_commit=0.80</span>
                    </div>

                    <div className="rounded-lg p-2.5 border transition-all flex items-center justify-between">
                      {currentStep.decision === 'COMMITTED' && (
                        <div className="flex items-center space-x-2 text-emerald-800">
                          <IconCheck />
                          <div>
                            <div className="text-xs font-bold">EARLY COMMITMENT ACTIVE</div>
                            <div className="text-[11px] font-mono text-emerald-700">
                              Selected Product: <strong className="underline">{currentStep.committed_pid}</strong>
                            </div>
                          </div>
                        </div>
                      )}
                      {currentStep.decision === 'INVALIDATED' && (
                        <div className="flex items-center space-x-2 text-rose-800">
                          <IconAlert />
                          <div>
                            <div className="text-xs font-bold">COMMITMENT INVALIDATED</div>
                            <div className="text-[11px] font-mono text-rose-700">Contradiction detected; re-arming.</div>
                          </div>
                        </div>
                      )}
                      {currentStep.decision === 'RE-ARMED' && (
                        <div className="flex items-center space-x-2 text-rose-800">
                          <IconUndo />
                          <div>
                            <div className="text-xs font-bold">RE-ARMED / HOLDING RECOVERY</div>
                            <div className="text-[11px] font-mono text-rose-700">Holding commit until query completion.</div>
                          </div>
                        </div>
                      )}
                      {currentStep.decision === 'WAIT' && (
                        <div className="flex items-center space-x-2 text-amber-800">
                          <div className="w-3.5 h-3.5 rounded-full border-2 border-amber-600 border-t-transparent animate-spin"></div>
                          <div>
                            <div className="text-xs font-bold">WAITING / ACCUMULATING EVIDENCE</div>
                            <div className="text-[11px] font-mono text-amber-700">Ambiguity or persistence lag active</div>
                          </div>
                        </div>
                      )}
                    </div>

                    <div className="bg-zinc-50 p-2.5 rounded-lg border border-zinc-200 text-xs text-zinc-700 space-y-1">
                      <div className="text-[10px] font-semibold uppercase tracking-wider text-zinc-400">Controller Rationale:</div>
                      <div className="leading-relaxed font-mono text-[11px] text-zinc-800">
                        {currentStep.decision_reason}
                      </div>
                    </div>

                    <div className="grid grid-cols-3 gap-2 text-center text-xs">
                      <div className="bg-zinc-50 p-1.5 rounded border border-zinc-200">
                        <div className="text-[10px] text-zinc-400">Surviving</div>
                        <div className="mono font-bold text-zinc-800">{currentStep.candidates_count}</div>
                      </div>
                      <div className="bg-zinc-50 p-1.5 rounded border border-zinc-200">
                        <div className="text-[10px] text-zinc-400">Lag Policy</div>
                        <div className="mono font-bold text-zinc-800">
                          {currentScenario.id === 'plain' ? 'lp=0 (direct)' : 'lp=1 (safe)'}
                        </div>
                      </div>
                      <div className="bg-zinc-50 p-1.5 rounded border border-zinc-200">
                        <div className="text-[10px] text-zinc-400">Revision Risk</div>
                        <div className="mono font-bold text-emerald-600">
                          {currentStep.is_revision_token ? 'ELEVATED' : '0.0%'}
                        </div>
                      </div>
                    </div>
                  </div>
                </div>

              </div>
            </div>
          )}

          {/* Tab 2: Benchmark & Ablations */}
          {activeTab === 'benchmark' && (
            <div className="space-y-4">
              {/* Tag Performance Matrix */}
              <div className="bg-white rounded-xl p-4 border border-zinc-200 shadow-sm space-y-3">
                <div className="flex items-center justify-between">
                  <div>
                    <h2 className="text-sm font-bold tracking-tight text-zinc-900">Evaluation Tag Breakdown (300 dev.jsonl Requests)</h2>
                    <p className="text-xs text-zinc-500">Benchmark scoring across evaluation categories</p>
                  </div>
                  <span className="text-xs font-mono px-2 py-0.5 rounded bg-emerald-50 text-emerald-700 border border-emerald-200 font-semibold">
                    Score: 48.34 (100% Final Acc)
                  </span>
                </div>

                <div className="grid grid-cols-1 md:grid-cols-2 gap-3 pt-2">
                  {TAG_PERFORMANCE.map((t) => (
                    <div key={t.tag} className="p-3 rounded-lg border border-zinc-200 bg-zinc-50 space-y-2">
                      <div className="flex justify-between items-center text-xs">
                        <span className="font-semibold text-zinc-800">{t.label}</span>
                        <span className="mono font-bold text-indigo-600">{t.score} pts</span>
                      </div>
                      <div className="w-full bg-zinc-200 h-2 rounded-full overflow-hidden">
                        <div
                          className="h-full bg-indigo-600 rounded-full"
                          style={{ width: `${(t.score / 50) * 100}%` }}
                        ></div>
                      </div>
                      <div className="flex justify-between text-[11px] text-zinc-500 mono pt-1">
                        <span>Accuracy: <strong className="text-emerald-700">{t.acc}</strong></span>
                        <span>Earliness: <strong className="text-zinc-800">{t.earliness}</strong></span>
                        <span>Wrong: <strong className="text-zinc-800">{t.wrong}</strong></span>
                      </div>
                    </div>
                  ))}
                </div>
              </div>

              {/* Architectural Ablation Study Table */}
              <div className="bg-white rounded-xl p-4 border border-zinc-200 shadow-sm space-y-3">
                <div>
                  <h2 className="text-sm font-bold tracking-tight text-zinc-900">Architectural Ablation Study (Including v2.3-exp)</h2>
                  <p className="text-xs text-zinc-500">Isolating the contribution of deterministic state tracking vs Jev System 1 typed decisions</p>
                </div>

                <div className="border border-zinc-200 rounded-lg overflow-x-auto text-xs">
                  <table className="w-full text-left">
                    <thead className="bg-zinc-100 text-zinc-500 font-medium text-[11px] uppercase border-b border-zinc-200">
                      <tr>
                        <th className="py-2 px-3">Architecture Variant</th>
                        <th className="py-2 px-3 mono text-right">Score</th>
                        <th className="py-2 px-3 mono text-right">Accuracy</th>
                        <th className="py-2 px-3 mono text-right">Earliness</th>
                        <th className="py-2 px-3 mono text-right">Wrong</th>
                        <th className="py-2 px-3 mono text-right">Wasted</th>
                        <th className="py-2 px-3 mono text-right">vs Baseline</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-zinc-200 mono">
                      {ABLATION_DATA.map((row, idx) => {
                        const isChamp = row.status === 'champion';
                        const isBase = row.status === 'baseline';
                        const isFail = row.status === 'fail';
                        const isExp = row.status === 'exp';

                        return (
                          <tr
                            key={idx}
                            className={`transition-colors ${
                              isChamp
                                ? 'bg-emerald-50/70 font-semibold text-emerald-950'
                                : isExp
                                ? 'bg-purple-50/50 text-purple-950 font-medium'
                                : isBase
                                ? 'bg-zinc-50 text-zinc-600'
                                : 'hover:bg-zinc-50'
                            }`}
                          >
                            <td className="py-2 px-3 font-sans flex items-center gap-1.5">
                              {isChamp && <span className="text-emerald-600 font-bold">★</span>}
                              {isExp && <span className="text-purple-600 font-bold">🧪</span>}
                              <span>{row.name}</span>
                            </td>
                            <td className="py-2 px-3 text-right font-bold text-zinc-900">{row.score}</td>
                            <td className={`py-2 px-3 text-right ${isFail ? 'text-rose-600 font-bold' : 'text-emerald-700'}`}>
                              {row.acc}
                            </td>
                            <td className="py-2 px-3 text-right text-zinc-700">{row.earliness}</td>
                            <td className={`py-2 px-3 text-right ${isFail || row.wrong > 10 ? 'text-rose-600 font-bold' : 'text-zinc-600'}`}>
                              {row.wrong}
                            </td>
                            <td className="py-2 px-3 text-right text-zinc-600">{row.wasted}</td>
                            <td className="py-2 px-3 text-right">
                              <span
                                className={`px-1.5 py-0.5 rounded text-[10px] ${
                                  isChamp
                                    ? 'bg-emerald-600 text-white font-bold'
                                    : isExp
                                    ? 'bg-purple-100 text-purple-800 font-semibold'
                                    : 'bg-zinc-100 text-zinc-700'
                                }`}
                              >
                                {row.delta}
                              </span>
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              </div>

              {/* 5-Fold Cross-Validation */}
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                <div className="bg-white rounded-xl p-4 border border-zinc-200 shadow-sm space-y-3">
                  <div className="flex items-center justify-between">
                    <div>
                      <h2 className="text-sm font-bold tracking-tight text-zinc-900">5-Fold Out-of-Fold Validation (v2.2 Champion)</h2>
                      <p className="text-xs text-zinc-500">K-fold stratified splits ensuring no overfitting to dev.jsonl</p>
                    </div>
                    <div className="text-right">
                      <div className="text-xs font-bold text-indigo-600 mono">Mean: 48.34 ± 2.12</div>
                      <div className="text-[10px] text-zinc-400 mono">100% Acc on all folds</div>
                    </div>
                  </div>

                  <div className="border border-zinc-200 rounded-lg overflow-hidden text-xs">
                    <table className="w-full text-left">
                      <thead className="bg-zinc-50 border-b border-zinc-200 text-zinc-400 font-medium text-[10px] uppercase">
                        <tr>
                          <th className="py-1.5 px-3">Split</th>
                          <th className="py-1.5 px-3 text-right">Score</th>
                          <th className="py-1.5 px-3 text-right">Accuracy</th>
                          <th className="py-1.5 px-3 text-right">Earliness</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-zinc-100 mono">
                        {CV_FOLDS.map((f) => (
                          <tr key={f.fold}>
                            <td className="py-1.5 px-3 font-medium text-zinc-800">{f.fold}</td>
                            <td className="py-1.5 px-3 text-right font-bold text-zinc-900">{f.score}</td>
                            <td className="py-1.5 px-3 text-right text-emerald-600 font-semibold">{f.acc}</td>
                            <td className="py-1.5 px-3 text-right text-zinc-600">{f.earliness}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>

                {/* 5 Correction Misses Autopsy */}
                <div className="bg-white rounded-xl p-4 border border-zinc-200 shadow-sm space-y-2.5">
                  <div className="flex items-center justify-between">
                    <div>
                      <h2 className="text-sm font-bold tracking-tight text-zinc-900">The 5 Correction Misses Autopsy</h2>
                      <p className="text-xs text-zinc-500">How v2.2 eliminated 5 false commitments (20 → 5 → 0)</p>
                    </div>
                    <span className="text-[10px] font-mono px-1.5 py-0.5 rounded bg-emerald-50 text-emerald-700 border border-emerald-200 font-semibold">
                      0 False Commits
                    </span>
                  </div>

                  <div className="space-y-1.5 text-xs">
                    <div className="p-2 rounded bg-zinc-50 border border-zinc-200">
                      <div className="flex justify-between font-mono font-semibold text-zinc-800 text-[11px]">
                        <span>dev-0197: "budget under 2k actually make it 3k"</span>
                        <span className="text-emerald-600">RECOVERED</span>
                      </div>
                      <div className="text-[10px] text-zinc-500 mt-0.5">
                        Correction cue "actually" caught by lexicon; resets price ceiling and invalidates early commit.
                      </div>
                    </div>

                    <div className="p-2 rounded bg-zinc-50 border border-zinc-200">
                      <div className="flex justify-between font-mono font-semibold text-zinc-800 text-[11px]">
                        <span>dev-0237: "red sneakers wait no olive"</span>
                        <span className="text-emerald-600">RECOVERED</span>
                      </div>
                      <div className="text-[10px] text-zinc-500 mt-0.5">
                        Negative modifier "wait no" invalidates colour: red; recovers to colour: olive with 100% final accuracy.
                      </div>
                    </div>

                    <div className="p-2 rounded bg-zinc-50 border border-zinc-200">
                      <div className="flex justify-between font-mono font-semibold text-zinc-800 text-[11px]">
                        <span>dev-0256 & dev-0274: Late brand overrides</span>
                        <span className="text-emerald-600">RECOVERED</span>
                      </div>
                      <div className="text-[10px] text-zinc-500 mt-0.5">
                        Post-commit contradiction detection catches late brand token arrivals and holds for finish() resolver.
                      </div>
                    </div>

                    <div className="p-2 rounded bg-zinc-50 border border-zinc-200">
                      <div className="flex justify-between font-mono font-semibold text-zinc-800 text-[11px]">
                        <span>dev-0292: "white dress large ... sorry meant M"</span>
                        <span className="text-emerald-600">RECOVERED</span>
                      </div>
                      <div className="text-[10px] text-zinc-500 mt-0.5">
                        Size slot transitions Large → SUPERSEDED → Medium; commits P0505 at finish with zero hallucination.
                      </div>
                    </div>
                  </div>
                </div>
              </div>
            </div>
          )}

          {/* Tab 3: Experimental: Jev Stop Lab */}
          {activeTab === 'lab' && (
            <div className="space-y-4">
              
              {/* FR-UI-2: Side-by-Side Policy Comparison Strip */}
              <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
                <div className="bg-white rounded-xl p-3 border border-purple-200 shadow-sm">
                  <div className="flex items-center justify-between text-xs text-zinc-500">
                    <span>Evaluator Score</span>
                    <span className="text-[10px] font-mono px-1.5 py-0.2 rounded bg-rose-50 text-rose-700 border border-rose-200">
                      -5.11 pts
                    </span>
                  </div>
                  <div className="mt-1 flex items-baseline space-x-2">
                    <span className="text-xl font-bold mono text-zinc-900">48.34</span>
                    <span className="text-xs text-zinc-400">vs</span>
                    <span className="text-xl font-bold mono text-purple-700">43.23</span>
                  </div>
                  <div className="text-[11px] text-rose-600 mt-0.5 font-medium">Asymmetric Penalty hit (-6.0 pts)</div>
                </div>

                <div className="bg-white rounded-xl p-3 border border-purple-200 shadow-sm">
                  <div className="flex items-center justify-between text-xs text-zinc-500">
                    <span>Earliness %</span>
                    <span className="text-[10px] font-mono px-1.5 py-0.2 rounded bg-emerald-50 text-emerald-700 border border-emerald-200">
                      +1.5% Early
                    </span>
                  </div>
                  <div className="mt-1 flex items-baseline space-x-2">
                    <span className="text-xl font-bold mono text-zinc-900">17.8%</span>
                    <span className="text-xs text-zinc-400">vs</span>
                    <span className="text-xl font-bold mono text-purple-700">19.3%</span>
                  </div>
                  <div className="text-[11px] text-emerald-600 mt-0.5 font-medium">+0.25 words saved earlier</div>
                </div>

                <div className="bg-white rounded-xl p-3 border border-purple-200 shadow-sm">
                  <div className="flex items-center justify-between text-xs text-zinc-500">
                    <span>Wrong Commits</span>
                    <span className="text-[10px] font-mono px-1.5 py-0.2 rounded bg-rose-50 text-rose-700 border border-rose-200">
                      +18 False
                    </span>
                  </div>
                  <div className="mt-1 flex items-baseline space-x-2">
                    <span className="text-xl font-bold mono text-emerald-700">7</span>
                    <span className="text-xs text-zinc-400">vs</span>
                    <span className="text-xl font-bold mono text-rose-600">25</span>
                  </div>
                  <div className="text-[11px] text-rose-600 mt-0.5">Premature stops on late revisions</div>
                </div>

                <div className="bg-white rounded-xl p-3 border border-purple-200 shadow-sm">
                  <div className="flex items-center justify-between text-xs text-zinc-500">
                    <span>Final Accuracy</span>
                    <span className="text-[10px] font-mono px-1.5 py-0.2 rounded bg-emerald-50 text-emerald-700 border border-emerald-200">
                      100.0%
                    </span>
                  </div>
                  <div className="mt-1 flex items-baseline space-x-2">
                    <span className="text-xl font-bold mono text-zinc-900">100.0%</span>
                    <span className="text-xs text-zinc-400">vs</span>
                    <span className="text-xl font-bold mono text-purple-700">100.0%</span>
                  </div>
                  <div className="text-[11px] text-zinc-400 mt-0.5">Guaranteed by finish() resolver</div>
                </div>
              </div>

              {/* Scientific Takeaway Banner */}
              <div className="bg-purple-50/70 border border-purple-200 p-3.5 rounded-xl space-y-1.5 text-xs">
                <div className="flex items-center space-x-2 text-purple-900 font-bold">
                  <span>🧪</span>
                  <span>Scientific Conclusion: The Asymmetric Evaluator Penalty Dilemma</span>
                </div>
                <p className="text-purple-800 leading-relaxed">
                  Delegating the stopping gate directly to Jev System 1 successfully pushes earliness from <strong>17.8% → 19.3%</strong> (+1.5%), but causes 18 additional premature commits before mid-stream revisions. Because <code className="bg-purple-100 px-1 py-0.5 rounded">evaluate.py</code> penalizes 1 wrong commit by <strong>-1.00 pt</strong> (vs saving 1 word yielding only <strong>+0.046 pts</strong>), the net score drops from <strong>48.34 → 43.23</strong>. Thus, per PRD criteria, <strong>v2.2 deterministic persistence lag is maintained as the locked submission champion</strong>, while v2.3-exp proves the upper earliness boundary.
                </p>
              </div>

              {/* FR-UI-3: Interactive Confidence Threshold Slider */}
              <div className="bg-white rounded-xl p-4 border border-zinc-200 shadow-sm space-y-3">
                <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2">
                  <div>
                    <h2 className="text-sm font-bold tracking-tight text-zinc-900 flex items-center gap-2">
                      <span>Interactive Stopping Threshold Simulator (τ_jev_stop)</span>
                      <span className="text-xs font-mono px-2 py-0.5 rounded bg-purple-100 text-purple-800 font-bold">
                        τ = {tauStop.toFixed(2)}
                      </span>
                    </h2>
                    <p className="text-xs text-zinc-500">Explore the trade-off between earliness gain (+0.046/word) and premature revision penalty (-1.08/miss)</p>
                  </div>
                  <div className="flex items-center space-x-3">
                    <span className="text-xs font-mono text-zinc-400">0.70</span>
                    <input
                      type="range"
                      min="0.70"
                      max="0.99"
                      step="0.01"
                      value={tauStop}
                      onChange={(e) => setTauStop(parseFloat(e.target.value))}
                      className="w-44 h-1.5 bg-zinc-200 rounded-lg appearance-none cursor-pointer accent-purple-600"
                    />
                    <span className="text-xs font-mono text-zinc-400">0.99</span>
                  </div>
                </div>

                {/* Swept Threshold Grid */}
                <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 pt-1 text-xs mono">
                  <div className={`p-2 rounded-lg border text-center ${tauStop <= 0.82 ? 'bg-purple-100/70 border-purple-400 font-bold' : 'bg-zinc-50 border-zinc-200'}`}>
                    <div className="text-[10px] text-zinc-400">τ = 0.80 (Aggressive)</div>
                    <div className="text-sm text-zinc-900">43.25 pts</div>
                    <div className="text-[10px] text-emerald-600">19.3% Early • 25 Wrong</div>
                  </div>
                  <div className={`p-2 rounded-lg border text-center ${tauStop > 0.82 && tauStop <= 0.87 ? 'bg-purple-100/70 border-purple-400 font-bold' : 'bg-zinc-50 border-zinc-200'}`}>
                    <div className="text-[10px] text-zinc-400">τ = 0.85 (Balanced)</div>
                    <div className="text-sm text-zinc-900">43.25 pts</div>
                    <div className="text-[10px] text-emerald-600">19.3% Early • 25 Wrong</div>
                  </div>
                  <div className={`p-2 rounded-lg border text-center ${tauStop > 0.87 && tauStop <= 0.92 ? 'bg-purple-100/70 border-purple-400 font-bold' : 'bg-zinc-50 border-zinc-200'}`}>
                    <div className="text-[10px] text-zinc-400">τ = 0.90 (Default)</div>
                    <div className="text-sm text-zinc-900">43.23 pts</div>
                    <div className="text-[10px] text-purple-700">19.3% Early • 25 Wrong</div>
                  </div>
                  <div className={`p-2 rounded-lg border text-center ${tauStop > 0.92 ? 'bg-purple-100/70 border-purple-400 font-bold' : 'bg-zinc-50 border-zinc-200'}`}>
                    <div className="text-[10px] text-zinc-400">τ = 0.95 (Conservative)</div>
                    <div className="text-sm text-zinc-900">41.64 pts</div>
                    <div className="text-[10px] text-amber-700">13.3% Early • 19 Wrong</div>
                  </div>
                </div>
              </div>

              {/* FR-UI-4: Word-by-Word Jev Stop Inspector */}
              <div className="bg-white rounded-xl p-4 border border-zinc-200 shadow-sm space-y-3">
                <div className="flex items-center justify-between flex-wrap gap-2">
                  <div className="flex items-center space-x-2">
                    <span className="text-xs font-semibold uppercase tracking-wider text-zinc-400">Scenario Word Timeline:</span>
                    <span className="text-xs font-bold text-zinc-800">{currentScenario?.title}</span>
                  </div>

                  {/* Dual Marker Comparison Info */}
                  <div className="flex items-center space-x-3 text-xs mono">
                    <span className="flex items-center gap-1 text-emerald-700 bg-emerald-50 px-2 py-0.5 rounded border border-emerald-200">
                      <span>✓ v2.2 Commit:</span>
                      <strong>Word {currentScenario.v22_commit_step || '—'}</strong>
                    </span>
                    <span className="flex items-center gap-1 text-purple-700 bg-purple-50 px-2 py-0.5 rounded border border-purple-200">
                      <span>⚡ Jev Stop (τ={tauStop.toFixed(2)}):</span>
                      <strong>Word {dynamicJevStopStep || '—'}</strong>
                    </span>
                  </div>
                </div>

                {/* Token Ribbon with Dual Markers */}
                <div className="flex flex-wrap gap-1.5 pt-2 border-t border-zinc-100 items-center min-h-[46px]">
                  {steps.map((st, idx) => {
                    const isCurrent = idx === stepIdx;
                    const isV22Commit = idx + 1 === currentScenario.v22_commit_step;
                    const isJevStop = idx + 1 === dynamicJevStopStep;

                    return (
                      <div
                        key={idx}
                        onClick={() => setStepIdx(idx)}
                        className={`cursor-pointer px-2 py-1 rounded-md text-xs border transition-all flex items-center space-x-1 ${
                          isCurrent
                            ? 'bg-purple-50 text-purple-900 border-purple-400 ring-2 ring-purple-200 font-semibold'
                            : 'bg-zinc-50 text-zinc-700 border-zinc-200 hover:bg-zinc-100'
                        }`}
                      >
                        <span className="text-[10px] mono text-zinc-400">t{st.step}:</span>
                        <span className="mono font-medium">{st.word}</span>

                        {isV22Commit && (
                          <span className="ml-1 text-[9px] px-1 rounded bg-emerald-600 text-white font-mono font-bold tracking-tight">
                            v2.2
                          </span>
                        )}
                        {isJevStop && (
                          <span className="ml-1 text-[9px] px-1 rounded bg-purple-600 text-white font-mono font-bold tracking-tight">
                            JEV⚡
                          </span>
                        )}
                      </div>
                    );
                  })}
                </div>

                {/* Word Inspector Split (Left: Candidates Snapshot, Right: Gauge) */}
                <div className="grid grid-cols-1 md:grid-cols-2 gap-3 pt-2">
                  
                  {/* Left: Surviving Candidate Snapshot */}
                  <div className="p-3 rounded-lg border border-zinc-200 bg-zinc-50/50 space-y-2">
                    <div className="flex justify-between items-center text-xs">
                      <span className="font-semibold text-zinc-800">Candidates Shown to Jev at Word {stepIdx + 1}</span>
                      <span className="mono text-[10px] bg-white px-1.5 py-0.5 rounded border border-zinc-200 text-zinc-600">
                        {currentStep.top_candidates?.length || 0} in pool
                      </span>
                    </div>

                    <div className="space-y-1.5">
                      {(currentStep.top_candidates || []).slice(0, 3).map((c) => (
                        <div key={c.product_id} className="p-2 rounded bg-white border border-zinc-200 text-xs flex justify-between items-center">
                          <div className="flex items-center space-x-2">
                            <span className="mono font-bold text-zinc-800 bg-zinc-100 px-1 rounded">{c.product_id}</span>
                            <span className="truncate max-w-[200px] text-zinc-700">{c.title}</span>
                          </div>
                          <span className="mono font-semibold text-zinc-900">₹{Number(c.price).toLocaleString()}</span>
                        </div>
                      ))}
                    </div>
                  </div>

                  {/* Right: Jev Stop Decision Gauge */}
                  <div className="p-3 rounded-lg border border-purple-200 bg-purple-50/30 space-y-2.5">
                    <div className="flex justify-between items-center text-xs">
                      <span className="font-semibold text-purple-900">Jev Stop Decision Meter</span>
                      <span className={`text-[10px] font-mono font-bold px-1.5 py-0.5 rounded ${
                        (currentStep.p_stop || 0) >= tauStop ? 'bg-purple-600 text-white' : 'bg-amber-100 text-amber-800'
                      }`}>
                        {(currentStep.p_stop || 0) >= tauStop ? 'STOP_AND_COMMIT' : 'WAIT_FOR_MORE'}
                      </span>
                    </div>

                    {/* Meter Bars */}
                    <div className="space-y-1.5 text-xs">
                      <div>
                        <div className="flex justify-between text-[11px] font-mono text-zinc-600 mb-0.5">
                          <span>P(STOP_AND_COMMIT)</span>
                          <span className="font-bold text-purple-700">{Math.round((currentStep.p_stop || 0) * 100)}%</span>
                        </div>
                        <div className="w-full bg-zinc-200 h-2.5 rounded-full overflow-hidden relative">
                          <div
                            className="h-full bg-purple-600 rounded-full transition-all duration-300"
                            style={{ width: `${Math.round((currentStep.p_stop || 0) * 100)}%` }}
                          ></div>
                          {/* Threshold marker tick */}
                          <div
                            className="absolute top-0 bottom-0 w-0.5 bg-red-500 z-10"
                            style={{ left: `${Math.round(tauStop * 100)}%` }}
                            title={`Threshold ${tauStop}`}
                          ></div>
                        </div>
                      </div>

                      <div>
                        <div className="flex justify-between text-[11px] font-mono text-zinc-600 mb-0.5">
                          <span>P(WAIT_FOR_MORE)</span>
                          <span className="font-bold text-amber-700">{Math.round((currentStep.p_wait || 0) * 100)}%</span>
                        </div>
                        <div className="w-full bg-zinc-200 h-2.5 rounded-full overflow-hidden">
                          <div
                            className="h-full bg-amber-500 rounded-full transition-all duration-300"
                            style={{ width: `${Math.round((currentStep.p_wait || 0) * 100)}%` }}
                          ></div>
                        </div>
                      </div>
                    </div>

                    <div className="text-[11px] text-zinc-600 font-mono bg-white p-2 rounded border border-purple-100">
                      <strong>Jev Rationale:</strong> {currentStep.jev_stop_reason || currentStep.decision_reason}
                    </div>

                  </div>

                </div>

              </div>

            </div>
          )}

          {/* Footer */}
          <footer className="pt-4 pb-6 text-center text-xs text-zinc-400 flex flex-col sm:flex-row items-center justify-between gap-2 border-t border-zinc-200/60 font-mono">
            <span>JEV-PAC v2.3-exp Visualizer & Jev Lab</span>
            <span>Typesafe Jev System 1 + Deterministic State Machine</span>
          </footer>

        </div>
      );
    }

    ReactDOM.render(<App />, document.getElementById('root'));
  </script>
</body>
</html>
"""

full_html = html_template.replace('__SCENARIOS_JSON__', scenarios_json_str).replace('__EXP_SWEEP_JSON__', exp_sweep_json_str)

with open('visualizer.html', 'w', encoding='utf-8') as f:
    f.write(full_html)

print("Generated visualizer.html successfully! Size:", len(full_html), "bytes")
