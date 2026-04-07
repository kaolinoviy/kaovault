"use client";

import { useEffect, useState } from "react";
import { motion } from "framer-motion";
import Navbar from "@/components/Navbar";
import { api } from "@/lib/api";
import {
  Trophy,
  RefreshCw,
  Loader2,
  AlertCircle,
  TrendingUp,
  TrendingDown,
  BarChart2,
  Filter,
  ExternalLink,
} from "lucide-react";
import { SOLANA_CLUSTER } from "@/lib/constants";

interface LeaderboardEntry {
  rank: number;
  vault_pubkey: string;
  risk_profile: string;
  total_return_pct: number;
  sharpe_ratio: number;
  max_drawdown_pct: number;
  win_rate_pct: number;
  total_decisions: number;
  rank_score: number;
}

const RISK_FILTERS = ["all", "Conservative", "Balanced", "Aggressive"] as const;

const RISK_COLORS: Record<string, string> = {
  Conservative: "hsl(185,80%,52%)",
  Balanced:     "hsl(148,76%,42%)",
  Aggressive:   "hsl(22,90%,55%)",
};

const RANK_MEDALS: Record<number, { symbol: string; color: string }> = {
  1: { symbol: "#1", color: "hsl(45,90%,55%)" },
  2: { symbol: "#2", color: "hsl(210,20%,72%)" },
  3: { symbol: "#3", color: "hsl(22,55%,52%)" },
};

function pctColor(pct: number) {
  return pct >= 0 ? "hsl(148,76%,42%)" : "hsl(0,72%,51%)";
}

function pctGlow(pct: number) {
  return pct >= 0 ? "0 0 10px hsla(148,76%,42%,0.40)" : "0 0 10px hsla(0,72%,51%,0.40)";
}

function explorerVaultUrl(pubkey: string) {
  const cluster = SOLANA_CLUSTER === "mainnet-beta" ? "" : `?cluster=${SOLANA_CLUSTER}`;
  return `https://explorer.solana.com/address/${pubkey}${cluster}`;
}

export default function LeaderboardPage() {
  const [entries, setEntries] = useState<LeaderboardEntry[]>([]);
  const [total, setTotal] = useState(0);
  const [filter, setFilter] = useState<string>("all");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = async (riskProfile = filter) => {
    setLoading(true);
    try {
      const data = await api.getLeaderboard(riskProfile === "all" ? undefined : riskProfile);
      setEntries(data.vaults);
      setTotal(data.total);
      setError(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to load leaderboard");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => { load(filter); }, [filter]);

  const bestReturn    = entries.length > 0 ? Math.max(...entries.map((e) => e.total_return_pct)) : null;
  const bestSharpe    = entries.length > 0 ? Math.max(...entries.map((e) => e.sharpe_ratio)) : null;
  const avgDecisions  = entries.length > 0 ? Math.round(entries.reduce((s, e) => s + e.total_decisions, 0) / entries.length) : 0;

  return (
    <div className="min-h-screen bg-[hsl(var(--bg-deep))] text-[hsl(var(--foreground))]">
      <Navbar />
      <main className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-10">

        {/* ── Header ── */}
        <div className="mb-8 flex items-start justify-between flex-wrap gap-4">
          <div>
            <div className="flex items-center gap-2 mb-1">
              <span className="font-terminal text-[9px] uppercase tracking-[0.24em] text-[hsl(var(--phosphor-dim))] opacity-70">
                ──[RANKINGS]──
              </span>
              <span className="font-terminal text-[9px] text-[hsl(var(--muted-foreground))] opacity-35">(ﾉ≧∀≦)ﾉ</span>
            </div>
            <h1 className="font-terminal text-2xl font-bold text-[hsl(var(--phosphor))]"
              style={{ textShadow: "0 0 28px hsla(148,100%,66%,0.50)" }}>
              Leaderboard
            </h1>
            <p className="font-terminal text-[11px] text-[hsl(var(--muted-foreground))] opacity-60 mt-1">
              Top vaults by risk-adjusted return · updated every 30s
            </p>
          </div>
          <div className="flex items-center gap-2">
            <button onClick={() => load(filter)} className="p-2 text-[hsl(var(--muted-foreground))] hover:text-[hsl(var(--phosphor))] transition-colors">
              <RefreshCw className="w-4 h-4" />
            </button>
          </div>
        </div>

        {/* ── Summary Stats ── */}
        {!loading && entries.length > 0 && (
          <div className="grid grid-cols-3 gap-3 mb-8">
            {[
              { label: "Best Return",    value: bestReturn !== null ? `${bestReturn >= 0 ? "+" : ""}${bestReturn.toFixed(2)}%` : "—", positive: (bestReturn ?? 0) >= 0 },
              { label: "Best Sharpe",    value: bestSharpe !== null ? bestSharpe.toFixed(2) : "—", positive: true },
              { label: "Avg Decisions",  value: String(avgDecisions), positive: true },
            ].map(({ label, value, positive }) => (
              <div
                key={label}
                className="border border-[hsla(148,100%,66%,0.16)] bg-[hsla(148,100%,66%,0.02)] p-4"
                style={{ boxShadow: "0 0 20px hsla(148,100%,66%,0.03)" }}
              >
                <div className="font-terminal text-[9px] uppercase tracking-[0.2em] text-[hsl(var(--muted-foreground))] opacity-65 mb-2">{label}</div>
                <div className="font-terminal font-bold text-xl"
                  style={{ color: positive ? "hsl(var(--phosphor))" : "hsl(0,72%,51%)", textShadow: `0 0 16px ${positive ? "hsla(148,100%,66%,0.50)" : "hsla(0,72%,51%,0.40)"}` }}>
                  {value}
                </div>
              </div>
            ))}
          </div>
        )}

        {/* ── Risk Filter ── */}
        <div className="flex items-center gap-2 mb-6 flex-wrap">
          <div className="flex items-center gap-1.5 text-[hsl(var(--muted-foreground))] opacity-55">
            <Filter className="w-3.5 h-3.5" />
            <span className="font-terminal text-[9px] uppercase tracking-[0.18em]">Filter:</span>
          </div>
          {RISK_FILTERS.map((f) => (
            <button
              key={f}
              onClick={() => setFilter(f)}
              className="font-terminal text-[9px] uppercase tracking-[0.16em] px-3 py-1.5 border transition-all"
              style={
                filter === f
                  ? {
                      color: f === "all" ? "hsl(var(--phosphor))" : RISK_COLORS[f] || "hsl(var(--phosphor))",
                      borderColor: f === "all" ? "hsla(148,100%,66%,0.55)" : `${RISK_COLORS[f]}88`,
                      background: f === "all" ? "hsla(148,100%,66%,0.10)" : `${RISK_COLORS[f]}18`,
                    }
                  : {
                      color: "hsl(var(--muted-foreground))",
                      borderColor: "hsla(148,100%,66%,0.14)",
                      background: "transparent",
                    }
              }
            >
              {f}
            </button>
          ))}
          <span className="ml-auto font-terminal text-[9px] text-[hsl(var(--muted-foreground))] opacity-45">
            {total} vault{total !== 1 ? "s" : ""} ranked
          </span>
        </div>

        {/* ── Error ── */}
        {error && (
          <div className="flex items-center gap-2 border border-[hsla(0,72%,51%,0.30)] bg-[hsla(0,72%,51%,0.06)] px-4 py-3 mb-6 font-terminal text-[11px] text-[hsl(0,72%,51%)]">
            <AlertCircle className="w-4 h-4 shrink-0" />
            {error}
          </div>
        )}

        {/* ── Table ── */}
        {loading ? (
          <div className="flex items-center gap-3 font-terminal text-[11px] text-[hsl(var(--muted-foreground))] py-8">
            <Loader2 className="w-4 h-4 animate-spin" />
            <span>loading rankings...</span>
          </div>
        ) : entries.length === 0 ? (
          <div className="border border-[hsla(148,100%,66%,0.10)] p-10 text-center">
            <div className="font-terminal text-[hsl(var(--muted-foreground))] opacity-35 text-2xl mb-3">(・_・ヾ</div>
            <div className="font-terminal text-[11px] text-[hsl(var(--muted-foreground))] opacity-50">No ranked vaults yet.</div>
          </div>
        ) : (
          <>
            {/* Header row */}
            <div className="hidden md:grid grid-cols-[40px_1fr_100px_100px_100px_80px_80px_80px_40px] gap-3 px-4 py-2 mb-1">
              {["RNK", "VAULT", "RETURN", "SHARPE", "DRAWDOWN", "WIN_RATE", "DECISIONS", "SCORE", ""].map((h) => (
                <div key={h} className="font-terminal text-[8px] uppercase tracking-[0.18em] text-[hsl(var(--muted-foreground))] opacity-50">{h}</div>
              ))}
            </div>

            <div className="space-y-1.5">
              {entries.map((entry, idx) => {
                const medal = RANK_MEDALS[entry.rank];
                return (
                  <motion.div
                    key={entry.vault_pubkey}
                    initial={{ opacity: 0, x: -12 }}
                    animate={{ opacity: 1, x: 0 }}
                    transition={{ delay: idx * 0.03 }}
                    className="border border-[hsla(148,100%,66%,0.14)] bg-[hsla(148,100%,66%,0.02)] hover:border-[hsla(148,100%,66%,0.32)] hover:bg-[hsla(148,100%,66%,0.04)] transition-all group"
                  >
                    {/* Desktop row */}
                    <div className="hidden md:grid grid-cols-[40px_1fr_100px_100px_100px_80px_80px_80px_40px] gap-3 items-center px-4 py-3">
                      {/* Rank */}
                      <div
                        className="font-terminal text-sm font-bold text-center"
                        style={medal ? { color: medal.color, textShadow: `0 0 12px ${medal.color}` } : { color: "hsl(var(--muted-foreground))", opacity: 0.55 }}
                      >
                        {medal ? medal.symbol : `#${entry.rank}`}
                      </div>

                      {/* Vault pubkey */}
                      <div>
                        <div className="font-terminal text-[11px] text-[hsl(var(--foreground))]">
                          {entry.vault_pubkey.slice(0, 8)}…{entry.vault_pubkey.slice(-8)}
                        </div>
                        <div
                          className="font-terminal text-[8px] uppercase tracking-[0.12em] mt-0.5 px-1.5 py-0.5 inline-block border"
                          style={{
                            color: RISK_COLORS[entry.risk_profile] || "hsl(var(--phosphor-dim))",
                            borderColor: `${RISK_COLORS[entry.risk_profile] || "hsl(var(--phosphor-dim))"}55`,
                            background: `${RISK_COLORS[entry.risk_profile] || "hsl(var(--phosphor-dim))"}15`,
                          }}
                        >
                          {entry.risk_profile}
                        </div>
                      </div>

                      {/* Return */}
                      <div className="font-terminal text-sm font-bold"
                        style={{ color: pctColor(entry.total_return_pct), textShadow: pctGlow(entry.total_return_pct) }}>
                        {entry.total_return_pct >= 0 ? "+" : ""}{entry.total_return_pct.toFixed(2)}%
                      </div>

                      {/* Sharpe */}
                      <div className="font-terminal text-sm font-bold text-[hsl(var(--phosphor))]"
                        style={{ textShadow: "0 0 10px hsla(148,100%,66%,0.40)" }}>
                        {entry.sharpe_ratio.toFixed(2)}
                      </div>

                      {/* Max drawdown */}
                      <div className="font-terminal text-sm" style={{ color: "hsl(0,72%,51%)" }}>
                        -{entry.max_drawdown_pct.toFixed(2)}%
                      </div>

                      {/* Win rate */}
                      <div className="font-terminal text-sm text-[hsl(var(--muted-foreground))]">
                        {entry.win_rate_pct.toFixed(1)}%
                      </div>

                      {/* Decisions */}
                      <div className="font-terminal text-sm text-[hsl(var(--muted-foreground))]">
                        {entry.total_decisions}
                      </div>

                      {/* Score */}
                      <div className="font-terminal text-sm font-bold text-[hsl(var(--phosphor-dim))]">
                        {entry.rank_score.toFixed(1)}
                      </div>

                      {/* Explorer link */}
                      <a
                        href={explorerVaultUrl(entry.vault_pubkey)}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="opacity-0 group-hover:opacity-60 hover:!opacity-100 transition-opacity text-[hsl(var(--muted-foreground))] hover:text-[hsl(var(--phosphor))]"
                      >
                        <ExternalLink className="w-3.5 h-3.5" />
                      </a>
                    </div>

                    {/* Mobile row */}
                    <div className="md:hidden px-4 py-3">
                      <div className="flex items-start justify-between gap-2 mb-1.5">
                        <div className="flex items-center gap-2">
                          <span
                            className="font-terminal text-sm font-bold"
                            style={medal ? { color: medal.color } : { color: "hsl(var(--muted-foreground))", opacity: 0.55 }}
                          >
                            {medal ? medal.symbol : `#${entry.rank}`}
                          </span>
                          <span className="font-terminal text-[10px] text-[hsl(var(--foreground))]">
                            {entry.vault_pubkey.slice(0, 8)}…{entry.vault_pubkey.slice(-6)}
                          </span>
                        </div>
                        <div className="font-terminal text-sm font-bold"
                          style={{ color: pctColor(entry.total_return_pct), textShadow: pctGlow(entry.total_return_pct) }}>
                          {entry.total_return_pct >= 0 ? "+" : ""}{entry.total_return_pct.toFixed(2)}%
                        </div>
                      </div>
                      <div className="flex items-center gap-4 flex-wrap">
                        <span className="font-terminal text-[9px] text-[hsl(var(--muted-foreground))] opacity-60">
                          Sharpe: <span className="text-[hsl(var(--phosphor))]">{entry.sharpe_ratio.toFixed(2)}</span>
                        </span>
                        <span className="font-terminal text-[9px] text-[hsl(var(--muted-foreground))] opacity-60">
                          DD: <span style={{ color: "hsl(0,72%,51%)" }}>-{entry.max_drawdown_pct.toFixed(2)}%</span>
                        </span>
                        <span className="font-terminal text-[9px] text-[hsl(var(--muted-foreground))] opacity-60">
                          Win: {entry.win_rate_pct.toFixed(1)}%
                        </span>
                        <span
                          className="font-terminal text-[8px] uppercase tracking-[0.10em] px-1.5 py-0.5 border"
                          style={{
                            color: RISK_COLORS[entry.risk_profile] || "hsl(var(--phosphor-dim))",
                            borderColor: `${RISK_COLORS[entry.risk_profile] || "hsl(var(--phosphor-dim))"}55`,
                            background: `${RISK_COLORS[entry.risk_profile] || "hsl(var(--phosphor-dim))"}15`,
                          }}
                        >
                          {entry.risk_profile}
                        </span>
                      </div>
                    </div>
                  </motion.div>
                );
              })}
            </div>
          </>
        )}
      </main>
    </div>
  );
}
