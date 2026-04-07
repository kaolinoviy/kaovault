"use client";

import { useState } from "react";
import { motion } from "framer-motion";
import Navbar from "@/components/Navbar";
import { api } from "@/lib/api";
import {
  Play,
  Loader2,
  AlertCircle,
  TrendingUp,
  TrendingDown,
  BarChart2,
  Shield,
  RefreshCw,
  GitCompare,
} from "lucide-react";

interface BacktestMetrics {
  total_return_pct: number;
  annualized_return_pct: number;
  sharpe_ratio: number;
  max_drawdown_pct: number;
  volatility_annualized: number;
  var_95: number;
  cvar_95: number;
  win_rate_pct: number;
  num_trades: number;
  avg_trade_duration_hours: number;
  total_fees_sol: number;
  initial_deposit_sol: number;
  final_value_sol: number;
}

interface BacktestResult {
  params: { days: number; initial_deposit_sol: number; risk_profile: string; decision_interval_hours: number };
  metrics: BacktestMetrics;
  period: { start: string; end: string };
  equity_curve: { t: string; v: number }[];
  allocation_history: any[];
}

interface CompareResult {
  params: { days: number; initial_deposit_sol: number };
  comparison: Record<string, {
    total_return_pct: number;
    annualized_return_pct: number;
    sharpe_ratio: number;
    max_drawdown_pct: number;
    var_95: number;
    final_value_sol: number;
    win_rate_pct: number;
  }>;
}

const RISK_COLORS: Record<string, string> = {
  conservative: "hsl(185,80%,52%)",
  balanced:     "hsl(148,76%,42%)",
  aggressive:   "hsl(22,90%,55%)",
};

function pctColor(v: number) { return v >= 0 ? "hsl(148,76%,42%)" : "hsl(0,72%,51%)"; }
function pctGlow(v: number)  { return v >= 0 ? "0 0 10px hsla(148,76%,42%,0.40)" : "0 0 10px hsla(0,72%,51%,0.40)"; }

function MetricCard({ label, value, sub, highlight }: { label: string; value: string; sub?: string; highlight?: boolean }) {
  return (
    <div
      className="border border-[hsla(148,100%,66%,0.16)] bg-[hsla(148,100%,66%,0.02)] p-4 hover:border-[hsla(148,100%,66%,0.32)] transition-colors"
      style={{ boxShadow: "0 0 20px hsla(148,100%,66%,0.03)" }}
    >
      <div className="font-terminal text-[9px] uppercase tracking-[0.2em] text-[hsl(var(--muted-foreground))] opacity-65 mb-2">{label}</div>
      <div
        className="font-terminal font-bold text-lg"
        style={highlight !== undefined
          ? { color: highlight ? "hsl(148,76%,42%)" : "hsl(0,72%,51%)", textShadow: highlight ? "0 0 14px hsla(148,76%,42%,0.45)" : "0 0 14px hsla(0,72%,51%,0.40)" }
          : { color: "hsl(var(--phosphor))", textShadow: "0 0 14px hsla(148,100%,66%,0.45)" }
        }
      >
        {value}
      </div>
      {sub && <div className="font-terminal text-[9px] text-[hsl(var(--muted-foreground))] opacity-50 mt-1">{sub}</div>}
    </div>
  );
}

function MiniEquityChart({ data }: { data: { t: string; v: number }[] }) {
  if (data.length < 2) return null;
  const vals = data.map((d) => d.v);
  const min = Math.min(...vals);
  const max = Math.max(...vals);
  const range = max - min || 1;
  const w = 600;
  const h = 120;

  const points = data.map((d, i) => {
    const x = (i / (data.length - 1)) * w;
    const y = h - ((d.v - min) / range) * (h - 8) - 4;
    return `${x},${y}`;
  }).join(" ");

  const finalUp = vals[vals.length - 1] >= vals[0];

  return (
    <div className="border border-[hsla(148,100%,66%,0.14)] bg-[hsla(148,100%,66%,0.02)] p-4">
      <div className="font-terminal text-[9px] uppercase tracking-[0.2em] text-[hsl(var(--muted-foreground))] opacity-60 mb-3">
        EQUITY CURVE · {data.length} datapoints
      </div>
      <div className="overflow-hidden">
        <svg viewBox={`0 0 ${w} ${h}`} className="w-full" style={{ height: 80 }}>
          <defs>
            <linearGradient id="eq-grad" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor={finalUp ? "hsl(148,76%,42%)" : "hsl(0,72%,51%)"} stopOpacity="0.3" />
              <stop offset="100%" stopColor={finalUp ? "hsl(148,76%,42%)" : "hsl(0,72%,51%)"} stopOpacity="0.0" />
            </linearGradient>
          </defs>
          <polyline
            points={points}
            fill="none"
            stroke={finalUp ? "hsl(148,76%,42%)" : "hsl(0,72%,51%)"}
            strokeWidth="1.5"
            style={{ filter: `drop-shadow(0 0 3px ${finalUp ? "hsl(148,76%,42%)" : "hsl(0,72%,51%)"})` }}
          />
        </svg>
      </div>
      <div className="flex justify-between mt-1">
        <span className="font-terminal text-[9px] text-[hsl(var(--muted-foreground))] opacity-45">{new Date(data[0].t).toLocaleDateString()}</span>
        <span className="font-terminal text-[9px] text-[hsl(var(--muted-foreground))] opacity-45">{new Date(data[data.length - 1].t).toLocaleDateString()}</span>
      </div>
    </div>
  );
}

export default function BacktestPage() {
  const [days, setDays]           = useState(30);
  const [deposit, setDeposit]     = useState(100);
  const [profile, setProfile]     = useState("balanced");
  const [interval, setInterval]   = useState(1);
  const [result, setResult]       = useState<BacktestResult | null>(null);
  const [compare, setCompare]     = useState<CompareResult | null>(null);
  const [loading, setLoading]     = useState(false);
  const [comparing, setComparing] = useState(false);
  const [error, setError]         = useState<string | null>(null);
  const [mode, setMode]           = useState<"single" | "compare">("single");

  const handleRun = async () => {
    setLoading(true);
    setError(null);
    setResult(null);
    try {
      const data = await api.runBacktest({
        days,
        initial_deposit_sol: deposit,
        risk_profile: profile,
        decision_interval_hours: interval,
      });
      setResult(data);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Backtest failed");
    } finally {
      setLoading(false);
    }
  };

  const handleCompare = async () => {
    setComparing(true);
    setError(null);
    setCompare(null);
    try {
      const data = await api.compareBacktest(days, deposit);
      setCompare(data);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Comparison failed");
    } finally {
      setComparing(false);
    }
  };

  return (
    <div className="min-h-screen bg-[hsl(var(--bg-deep))] text-[hsl(var(--foreground))]">
      <Navbar />
      <main className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-10">

        {/* ── Header ── */}
        <div className="mb-8">
          <div className="flex items-center gap-2 mb-1">
            <span className="font-terminal text-[9px] uppercase tracking-[0.24em] text-[hsl(var(--phosphor-dim))] opacity-70">──[SIMULATION]──</span>
            <span className="font-terminal text-[9px] text-[hsl(var(--muted-foreground))] opacity-35">(ﾉ°▽°)ﾉ</span>
          </div>
          <h1 className="font-terminal text-2xl font-bold text-[hsl(var(--phosphor))]"
            style={{ textShadow: "0 0 28px hsla(148,100%,66%,0.50)" }}>
            Strategy Backtest
          </h1>
          <p className="font-terminal text-[11px] text-[hsl(var(--muted-foreground))] opacity-60 mt-1">
            Historical simulation · no real funds · TZ Point 6 compliance
          </p>
        </div>

        {/* ── Mode Toggle ── */}
        <div className="flex gap-1 mb-6">
          {(["single", "compare"] as const).map((m) => (
            <button
              key={m}
              onClick={() => setMode(m)}
              className="font-terminal text-[10px] uppercase tracking-[0.16em] px-4 py-2 border transition-all"
              style={mode === m
                ? { color: "hsl(var(--phosphor))", borderColor: "hsla(148,100%,66%,0.50)", background: "hsla(148,100%,66%,0.09)" }
                : { color: "hsl(var(--muted-foreground))", borderColor: "hsla(148,100%,66%,0.14)", background: "transparent" }
              }
            >
              {m === "single" ? "Single Profile" : "Compare All"}
            </button>
          ))}
        </div>

        {/* ── Params ── */}
        <div className="border border-[hsla(148,100%,66%,0.18)] bg-[hsla(148,100%,66%,0.02)] p-5 mb-6"
          style={{ boxShadow: "0 0 28px hsla(148,100%,66%,0.04)" }}>
          <div className="font-terminal text-[9px] uppercase tracking-[0.2em] text-[hsl(var(--phosphor))] mb-4 opacity-80">
            ──[ PARAMETERS ]──
          </div>
          <div className="grid grid-cols-2 md:grid-cols-4 gap-4">

            <div>
              <label className="font-terminal text-[9px] uppercase tracking-[0.15em] text-[hsl(var(--muted-foreground))] opacity-65 block mb-1.5">
                Window (days)
              </label>
              <input
                type="number" min={7} max={180} value={days}
                onChange={(e) => setDays(Math.min(180, Math.max(7, parseInt(e.target.value) || 30)))}
                className="w-full bg-[hsla(0,0%,0%,0.40)] border border-[hsla(148,100%,66%,0.18)] text-[hsl(var(--foreground))] font-terminal text-sm px-3 py-2 focus:outline-none focus:border-[hsla(148,100%,66%,0.50)]"
              />
            </div>

            <div>
              <label className="font-terminal text-[9px] uppercase tracking-[0.15em] text-[hsl(var(--muted-foreground))] opacity-65 block mb-1.5">
                Initial Deposit (SOL)
              </label>
              <input
                type="number" min={0.1} step={0.1} value={deposit}
                onChange={(e) => setDeposit(Math.max(0.1, parseFloat(e.target.value) || 100))}
                className="w-full bg-[hsla(0,0%,0%,0.40)] border border-[hsla(148,100%,66%,0.18)] text-[hsl(var(--foreground))] font-terminal text-sm px-3 py-2 focus:outline-none focus:border-[hsla(148,100%,66%,0.50)]"
              />
            </div>

            {mode === "single" && (
              <>
                <div>
                  <label className="font-terminal text-[9px] uppercase tracking-[0.15em] text-[hsl(var(--muted-foreground))] opacity-65 block mb-1.5">
                    Risk Profile
                  </label>
                  <select
                    value={profile}
                    onChange={(e) => setProfile(e.target.value)}
                    className="w-full bg-[hsla(0,0%,0%,0.40)] border border-[hsla(148,100%,66%,0.18)] text-[hsl(var(--foreground))] font-terminal text-sm px-3 py-2 focus:outline-none focus:border-[hsla(148,100%,66%,0.50)]"
                  >
                    <option value="conservative">Conservative</option>
                    <option value="balanced">Balanced</option>
                    <option value="aggressive">Aggressive</option>
                  </select>
                </div>

                <div>
                  <label className="font-terminal text-[9px] uppercase tracking-[0.15em] text-[hsl(var(--muted-foreground))] opacity-65 block mb-1.5">
                    Decision Interval (h)
                  </label>
                  <input
                    type="number" min={1} max={24} value={interval}
                    onChange={(e) => setInterval(Math.min(24, Math.max(1, parseInt(e.target.value) || 1)))}
                    className="w-full bg-[hsla(0,0%,0%,0.40)] border border-[hsla(148,100%,66%,0.18)] text-[hsl(var(--foreground))] font-terminal text-sm px-3 py-2 focus:outline-none focus:border-[hsla(148,100%,66%,0.50)]"
                  />
                </div>
              </>
            )}
          </div>

          <div className="mt-4 flex gap-3">
            <button
              onClick={mode === "single" ? handleRun : handleCompare}
              disabled={loading || comparing}
              className="flex items-center gap-2 font-terminal text-[10px] uppercase tracking-[0.16em] text-[hsl(var(--phosphor))] border border-[hsla(148,100%,66%,0.45)] bg-[hsla(148,100%,66%,0.08)] hover:bg-[hsla(148,100%,66%,0.15)] disabled:opacity-40 disabled:cursor-not-allowed px-5 py-2.5 transition-all"
            >
              {(loading || comparing) ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : mode === "single" ? <Play className="w-3.5 h-3.5" /> : <GitCompare className="w-3.5 h-3.5" />}
              {mode === "single" ? "Run Backtest" : "Compare Profiles"}
            </button>
            {(result || compare) && (
              <button
                onClick={() => { setResult(null); setCompare(null); setError(null); }}
                className="flex items-center gap-2 font-terminal text-[10px] uppercase tracking-[0.16em] text-[hsl(var(--muted-foreground))] border border-[hsla(148,100%,66%,0.14)] px-4 py-2.5 hover:text-[hsl(var(--phosphor))] transition-colors"
              >
                <RefreshCw className="w-3.5 h-3.5" />
                Clear
              </button>
            )}
          </div>
        </div>

        {/* ── Error ── */}
        {error && (
          <div className="flex items-center gap-2 border border-[hsla(0,72%,51%,0.30)] bg-[hsla(0,72%,51%,0.06)] px-4 py-3 mb-6 font-terminal text-[11px] text-[hsl(0,72%,51%)]">
            <AlertCircle className="w-4 h-4 shrink-0" />
            {error}
          </div>
        )}

        {/* ── Single Result ── */}
        {result && (
          <motion.div initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }}>
            <div className="font-terminal text-[9px] uppercase tracking-[0.2em] text-[hsl(var(--muted-foreground))] opacity-55 mb-3">
              results · {result.params.risk_profile} · {result.params.days}d
              · {new Date(result.period.start).toLocaleDateString()} → {new Date(result.period.end).toLocaleDateString()}
            </div>

            <div className="grid grid-cols-2 md:grid-cols-4 gap-3 mb-4">
              <MetricCard
                label="Total Return"
                value={`${result.metrics.total_return_pct >= 0 ? "+" : ""}${result.metrics.total_return_pct.toFixed(2)}%`}
                highlight={result.metrics.total_return_pct >= 0}
              />
              <MetricCard
                label="Annualized"
                value={`${result.metrics.annualized_return_pct >= 0 ? "+" : ""}${result.metrics.annualized_return_pct.toFixed(2)}%`}
                highlight={result.metrics.annualized_return_pct >= 0}
              />
              <MetricCard label="Sharpe Ratio" value={result.metrics.sharpe_ratio.toFixed(3)} />
              <MetricCard
                label="Max Drawdown"
                value={`-${result.metrics.max_drawdown_pct.toFixed(2)}%`}
                highlight={false}
              />
            </div>

            <div className="grid grid-cols-2 md:grid-cols-4 gap-3 mb-6">
              <MetricCard label="Win Rate"    value={`${result.metrics.win_rate_pct.toFixed(1)}%`} />
              <MetricCard label="VaR (95%)"   value={`-${result.metrics.var_95.toFixed(2)}%`} sub="1-day value at risk" />
              <MetricCard label="CVaR (95%)"  value={`-${result.metrics.cvar_95.toFixed(2)}%`} sub="expected shortfall" />
              <MetricCard
                label="Final Value"
                value={`${result.metrics.final_value_sol.toFixed(4)} SOL`}
                sub={`from ${result.metrics.initial_deposit_sol} SOL`}
              />
            </div>

            <div className="grid grid-cols-3 gap-3 mb-6">
              <MetricCard label="Num Trades"     value={String(result.metrics.num_trades)} />
              <MetricCard label="Avg Hold Time"  value={`${result.metrics.avg_trade_duration_hours.toFixed(1)}h`} />
              <MetricCard label="Total Fees"     value={`${result.metrics.total_fees_sol.toFixed(6)} SOL`} />
            </div>

            {result.equity_curve.length > 1 && (
              <MiniEquityChart data={result.equity_curve} />
            )}
          </motion.div>
        )}

        {/* ── Comparison Result ── */}
        {compare && (
          <motion.div initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }}>
            <div className="font-terminal text-[9px] uppercase tracking-[0.2em] text-[hsl(var(--muted-foreground))] opacity-55 mb-4">
              comparison · {compare.params.days}d · {compare.params.initial_deposit_sol} SOL initial
            </div>

            <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
              {(["conservative", "balanced", "aggressive"] as const).map((p) => {
                const m = compare.comparison[p];
                if (!m) return null;
                const color = RISK_COLORS[p];
                return (
                  <div
                    key={p}
                    className="border p-5"
                    style={{ borderColor: `${color}44`, background: `${color}08`, boxShadow: `0 0 24px ${color}08` }}
                  >
                    <div className="font-terminal text-[10px] uppercase tracking-[0.2em] mb-4 font-bold"
                      style={{ color, textShadow: `0 0 12px ${color}60` }}>
                      {p}
                    </div>
                    {[
                      { label: "Return",     value: `${m.total_return_pct >= 0 ? "+" : ""}${m.total_return_pct.toFixed(2)}%`,     positive: m.total_return_pct >= 0 },
                      { label: "Annualized", value: `${m.annualized_return_pct >= 0 ? "+" : ""}${m.annualized_return_pct.toFixed(2)}%`, positive: m.annualized_return_pct >= 0 },
                      { label: "Sharpe",     value: m.sharpe_ratio.toFixed(3),    positive: m.sharpe_ratio >= 1 },
                      { label: "Drawdown",   value: `-${m.max_drawdown_pct.toFixed(2)}%`, positive: false },
                      { label: "Win Rate",   value: `${m.win_rate_pct.toFixed(1)}%`,      positive: m.win_rate_pct >= 50 },
                      { label: "Final",      value: `${m.final_value_sol.toFixed(4)} SOL`, positive: m.final_value_sol >= compare.params.initial_deposit_sol },
                    ].map(({ label, value, positive }) => (
                      <div key={label} className="flex justify-between items-center py-1.5 border-b border-[hsla(255,255%,255%,0.05)] last:border-0">
                        <span className="font-terminal text-[9px] uppercase tracking-[0.14em] text-[hsl(var(--muted-foreground))] opacity-60">{label}</span>
                        <span className="font-terminal text-[11px] font-bold"
                          style={{ color: positive ? "hsl(148,76%,42%)" : "hsl(0,72%,51%)" }}>
                          {value}
                        </span>
                      </div>
                    ))}
                  </div>
                );
              })}
            </div>
          </motion.div>
        )}

      </main>
    </div>
  );
}
