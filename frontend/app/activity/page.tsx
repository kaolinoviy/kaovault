"use client";

import { useEffect, useState } from "react";
import { useWallet } from "@solana/wallet-adapter-react";
import { motion } from "framer-motion";
import Navbar from "@/components/Navbar";
import { api, GlobalStats, ActivityEvent, BenchmarkData } from "@/lib/api";
import { PROGRAM_ID, SOLANA_CLUSTER, getNetworkLabel } from "@/lib/constants";
import { explorerUrl, formatSol } from "@/lib/solana";
import {
  ExternalLink, Activity, Shield, CheckCircle2, Loader2, AlertCircle,
  Download, Filter, RefreshCw, ArrowUpRight, ArrowDownRight,
  TrendingUp, Brain, Zap, BarChart3, Terminal, Cpu, Globe, Database
} from "lucide-react";
import { TerminalPrompt, KaomojiStatus, TerminalCard, CommandButton } from "@/components/ui/Terminal";

const EVENT_CONFIG: Record<string, { icon: any; color: string; label: string; kaomoji: string }> = {
  rebalance: { icon: RefreshCw, color: "hsl(258,89%,66%)",  label: "REBALANCE",   kaomoji: "( ⌐■_■ )" },
  decision:  { icon: Brain,       color: "hsl(148,76%,42%)", label: "AI_DECISION", kaomoji: "(｡•̀ᴗ-)" },
  deposit:   { icon: ArrowDownRight, color: "hsl(148,76%,42%)", label: "DEPOSIT", kaomoji: "( ´• ω •`)" },
  withdraw:  { icon: ArrowUpRight,   color: "hsl(22,90%,55%)",  label: "WITHDRAW", kaomoji: "(ಠ_ಠ)" },
  compound:  { icon: TrendingUp,     color: "hsl(185,80%,52%)", label: "COMPOUND", kaomoji: "ヽ(＾Д＾)ﾉ" },
  fee:       { icon: BarChart3,      color: "hsl(45,90%,55%)",  label: "FEE",      kaomoji: "( ⌐■_■ )" },
};

export default function ActivityPage() {
  const { publicKey, connected } = useWallet();
  const [stats, setStats] = useState<GlobalStats | null>(null);
  const [events, setEvents] = useState<ActivityEvent[]>([]);
  const [benchmarks, setBenchmarks] = useState<BenchmarkData | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [filter, setFilter] = useState("all");
  const [activeTab, setActiveTab] = useState<"history" | "benchmarks" | "protocol">("history");

  useEffect(() => {
    const load = async () => {
      try {
        const s = await api.getStats();
        setStats(s);
        setError(null);
      } catch (e) {
        setError(e instanceof Error ? e.message : "Failed to fetch stats");
      } finally {
        setLoading(false);
      }
    };
    load();
    const iv = setInterval(load, 30_000);
    return () => clearInterval(iv);
  }, []);

  useEffect(() => {
    if (!publicKey) return;
    const loadActivity = async () => {
      try {
        const vaultData = await api.getVault(publicKey.toBase58());
        const result = await api.getActivity(vaultData.pubkey, 100, 0, filter);
        setEvents(result.events);
      } catch {
        // vault may not exist yet
      }
    };
    loadActivity();
  }, [publicKey, filter]);

  useEffect(() => {
    if (activeTab === "benchmarks" && !benchmarks) {
      api.getBenchmarks().then(setBenchmarks).catch(() => {});
    }
  }, [activeTab, benchmarks]);

  const handleExportCsv = async () => {
    if (!publicKey) return;
    try {
      const vaultData = await api.getVault(publicKey.toBase58());
      await api.exportActivityCsv(vaultData.pubkey);
    } catch (e) {
      alert("Export failed. Make sure you have an active vault.");
    }
  };

  return (
    <div className="min-h-screen bg-[hsl(var(--bg-deep))] font-terminal">
      <Navbar />
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8">
        {/* Header */}
        <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between mb-2 gap-4">
          <div>
            <div className="flex items-center gap-3 mb-2">
              <TerminalPrompt path="~/activity" className="text-xs">logs --stream</TerminalPrompt>
              <KaomojiStatus mood="neutral" size="sm" />
            </div>
            <h1 className="font-display text-2xl font-bold">Protocol Activity</h1>
          </div>
          {connected && (
            <CommandButton variant="secondary" onClick={handleExportCsv}>
              <Download className="w-4 h-4" />
              <span>Export CSV</span>
            </CommandButton>
          )}
        </div>
        <p className="text-sm text-[hsl(var(--muted-foreground))] mb-6 font-terminal">
          Real-time protocol analytics & activity stream
        </p>

        {/* Tabs */}
        <div className="flex gap-0 mb-6 border border-[hsla(148,100%,66%,0.16)] w-fit overflow-x-auto">
          {([
            { id: "history",    label: "logs",       icon: Terminal },
            { id: "benchmarks", label: "benchmarks", icon: BarChart3 },
            { id: "protocol",   label: "system",     icon: Cpu },
          ] as const).map(({ id, label, icon: Icon }) => (
            <button
              key={id}
              onClick={() => setActiveTab(id as any)}
              className={`flex items-center gap-1.5 px-4 py-2 text-[10px] font-terminal uppercase tracking-widest transition-all border-r border-[hsla(148,100%,66%,0.12)] last:border-r-0 ${
                activeTab === id
                  ? "bg-[hsla(148,100%,66%,0.09)] text-[hsl(var(--phosphor))] border-b-2 border-b-[hsl(var(--phosphor))]"
                  : "text-[hsl(var(--muted-foreground))] hover:text-[hsl(var(--phosphor-bright))] hover:bg-[hsla(148,100%,66%,0.05)]"
              }`}
              style={activeTab === id ? { textShadow: "0 0 10px hsla(148,100%,66%,0.70)" } : {}}
            >
              <Icon className="w-3 h-3" />
              {label}
            </button>
          ))}
        </div>

        {loading && (
          <div className="flex items-center justify-center py-16">
            <div className="flex flex-col items-center gap-3">
              <span className="font-terminal text-[10px] uppercase tracking-[0.22em] text-[hsl(var(--phosphor-dim))] animate-pulse">
                loading protocol data...
              </span>
              <span className="inline-block w-2 h-4 bg-[hsl(var(--phosphor))] animate-blink" />
            </div>
          </div>
        )}

        {error && !stats && (
          <motion.div 
            initial={{ opacity: 0, y: 10 }}
            animate={{ opacity: 1, y: 0 }}
            className="panel border-[hsla(4,75%,57%,0.3)] p-4 mb-8"
          >
            <div className="flex items-center gap-3">
              <AlertCircle className="w-4 h-4 text-[hsl(var(--accent-red))] shrink-0" />
              <div>
                <p className="font-terminal text-[hsl(var(--accent-red))] text-[10px] uppercase tracking-widest">[✗] Failed to load stats</p>
                <p className="text-xs text-[hsl(var(--muted-foreground))] mt-0.5 font-terminal">{error}</p>
              </div>
            </div>
          </motion.div>
        )}

        {/* Stats Cards */}
        {stats && (
          <div className="grid sm:grid-cols-3 gap-4 mb-8">
            {[
              { icon: Database, label: "Total Decisions", value: stats.total_decisions, color: "#9945ff" },
              { icon: CheckCircle2, label: "On-chain Executed", value: stats.on_chain_executed, color: "#00ff41" },
              { icon: Shield, label: "Safe Mode Triggered", value: stats.safe_mode_triggered, color: "#f97316" },
            ].map(({ icon: Icon, label, value, color }) => (
              <TerminalCard key={label} title={label.toLowerCase().replace(" ", "_")}>
                <div className="flex items-center gap-3">
                  <div className="w-9 h-9 flex items-center justify-center" style={{ background: color + "15", border: `1px solid ${color}30` }}>
                    <Icon className="w-4 h-4" style={{ color }} />
                  </div>
                  <div>
                    <p className="text-3xl font-bold tabular-nums font-terminal" style={{ color, textShadow: `0 0 18px ${color}90, 0 0 36px ${color}38` }}>{value}</p>
                    <p className="text-xs text-[hsl(var(--muted-foreground))]">{label}</p>
                  </div>
                </div>
              </TerminalCard>
            ))}
          </div>
        )}

        {/* Activity Feed Tab - Terminal Log Style */}
        {activeTab === "history" && (
          <div className="space-y-4">
            {/* Filter bar */}
            {connected && (
              <div className="flex items-center gap-2 mb-4 flex-wrap">
                <Filter className="w-3.5 h-3.5 text-[hsl(var(--phosphor-dim))]" />
                <span className="font-terminal text-[9px] text-[hsl(var(--phosphor-dim))] uppercase tracking-widest opacity-60">filter</span>
                {["all", "rebalance", "decision", "deposit", "withdraw"].map((f) => (
                  <button
                    key={f}
                    onClick={() => setFilter(f)}
                    className={`px-3 py-1 text-[10px] font-terminal uppercase tracking-widest transition-all ${
                      filter === f
                        ? "bg-[hsla(148,76%,42%,0.1)] text-[hsl(var(--phosphor))] border border-[hsla(148,76%,42%,0.3)]"
                        : "bg-[hsl(var(--bg-surface))] text-[hsl(var(--muted-foreground))] border border-[hsl(var(--border))] hover:text-[hsl(var(--phosphor-bright))]"
                    }`}
                  >
                    {f}
                  </button>
                ))}
              </div>
            )}

            {/* Events Timeline - Terminal Style */}
            {events.length > 0 ? (
              <div className="panel overflow-hidden">
                <div className="bg-[hsl(var(--bg-surface))] px-4 py-2 border-b border-[hsl(var(--border))] flex items-center gap-2">
                  <span className="status-dot" />
                  <span className="font-terminal text-[9px] uppercase tracking-[0.2em] text-[hsl(var(--phosphor-dim))]">$ tail -f /var/log/kaovault/activity.log</span>
                </div>
                <div className="divide-y divide-[hsl(var(--border))]">
                  {events.map((event, i) => {
                    const config = EVENT_CONFIG[event.type] || { icon: Activity, color: "#9945ff", label: event.type.toUpperCase(), kaomoji: "( ͡° ͜ʖ ͡°)" };
                    const Icon = config.icon;
                    const timestamp = event.timestamp ? new Date(event.timestamp) : null;
                    
                    return (
                      <motion.div 
                        key={i} 
                        initial={{ opacity: 0, x: -10 }}
                        animate={{ opacity: 1, x: 0 }}
                        transition={{ delay: i * 0.05 }}
                        className="flex items-start gap-4 p-4 hover:bg-[hsl(var(--bg-surface))]/50 transition-colors"
                      >
                        <div className="flex flex-col items-center gap-1">
                          <div
                            className="w-8 h-8 flex items-center justify-center shrink-0"
                            style={{ background: config.color + "20", border: `1px solid ${config.color}50`, boxShadow: `0 0 14px ${config.color}25` }}
                          >
                            <Icon className="w-4 h-4" style={{ color: config.color }} />
                          </div>
                          <span className="font-terminal text-[13px] opacity-60" style={{ textShadow: `0 0 8px ${config.color}60` }}>{config.kaomoji}</span>
                        </div>
                        <div className="flex-1 min-w-0">
                          <div className="flex items-center gap-2 mb-1">
                            <span className="text-xs font-terminal font-bold" style={{ color: config.color, textShadow: `0 0 10px ${config.color}70` }}>
                              [{config.label}]
                            </span>
                            {event.safe_mode && (
                              <span className="text-[9px] px-1.5 py-0.5 bg-[hsla(45,90%,55%,0.12)] text-[hsl(var(--accent-yellow))] font-terminal border border-[hsla(45,90%,55%,0.2)] uppercase tracking-widest">
                                safe_mode
                              </span>
                            )}
                            {event.on_chain_executed && (
                              <span className="text-[9px] px-1.5 py-0.5 bg-[hsla(148,100%,66%,0.12)] text-[hsl(var(--phosphor))] font-terminal border border-[hsla(148,100%,66%,0.35)] uppercase tracking-widest"
                                style={{ textShadow: "0 0 8px hsla(148,100%,66%,0.70)", boxShadow: "0 0 10px hsla(148,100%,66%,0.12)" }}>
                                [✓] on_chain
                              </span>
                            )}
                            {event.sequence !== undefined && (
                              <span className="text-[10px] text-[hsl(var(--phosphor-dim))] font-terminal opacity-60">#{event.sequence}</span>
                            )}
                          </div>

                          {/* Allocation display */}
                          {event.staking_bps !== undefined && (
                            <div className="flex gap-3 text-xs text-[hsl(var(--muted-foreground))] mb-1 font-terminal">
                              <span>stake: <b className="text-[hsl(var(--phosphor))]">{(event.staking_bps! / 100).toFixed(0)}%</b></span>
                              <span>lend: <b className="text-[hsl(var(--accent-purple))]">{(event.lending_bps! / 100).toFixed(0)}%</b></span>
                              <span>trade: <b className="text-[hsl(var(--accent-orange))]">{(event.trading_bps! / 100).toFixed(0)}%</b></span>
                              {event.confidence !== undefined && (
                                <span>conf: <b className="text-[hsl(var(--accent-cyan))]">{event.confidence}%</b></span>
                              )}
                            </div>
                          )}

                          {/* Amount */}
                          {event.amount_lamports !== undefined && (
                            <p className="text-xs text-[hsl(var(--muted-foreground))] font-terminal">
                              amount: <b className="text-[hsl(var(--foreground))]">{formatSol(event.amount_lamports)}</b> SOL
                            </p>
                          )}

                          {/* Reasoning */}
                          {event.reasoning && (
                            <p className="text-xs text-[hsl(var(--phosphor-dim))] mt-1 line-clamp-2 font-terminal opacity-60">
                              // {event.reasoning}
                            </p>
                          )}

                          {/* TX links */}
                          {(event.submit_tx || event.execute_tx) && (
                            <div className="flex gap-3 mt-1.5">
                              {event.submit_tx && (
                                <a
                                  href={explorerUrl(event.submit_tx, "tx")}
                                  target="_blank"
                                  rel="noopener noreferrer"
                                  className="text-[10px] text-[hsl(var(--accent-purple))] hover:text-[hsl(var(--phosphor))] flex items-center gap-1 font-terminal"
                                >
                                  Submit TX <ExternalLink className="w-3 h-3" />
                                </a>
                              )}
                              {event.execute_tx && (
                                <a
                                  href={explorerUrl(event.execute_tx, "tx")}
                                  target="_blank"
                                  rel="noopener noreferrer"
                                  className="text-[10px] text-[hsl(var(--phosphor))] hover:text-[hsl(var(--accent-purple))] flex items-center gap-1 font-terminal"
                                >
                                  Execute TX <ExternalLink className="w-3 h-3" />
                                </a>
                              )}
                            </div>
                          )}
                        </div>

                        <div className="text-xs text-[hsl(var(--phosphor-dim))] text-right shrink-0 font-terminal opacity-80">
                          {timestamp ? timestamp.toLocaleDateString() : "—"}
                          <br />
                          {timestamp ? timestamp.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }) : ""}
                          {event.sol_price_usd ? (
                            <div className="mt-1 text-[10px]">${event.sol_price_usd.toFixed(2)}</div>
                          ) : null}
                        </div>
                      </motion.div>
                    );
                  })}
                </div>
              </div>
            ) : connected ? (
              <div className="panel p-12 text-center">
                <span className="font-terminal text-[10px] uppercase tracking-[0.22em] text-[hsl(var(--phosphor-dim))] block mb-2">
                  $ cat /var/log/kaovault/activity.log
                </span>
                <p className="text-xs text-[hsl(var(--muted-foreground))] font-terminal"># No activity yet. Create a vault to begin.</p>
              </div>
            ) : (
              <div className="panel p-12 text-center">
                <span className="font-terminal text-[10px] uppercase tracking-[0.22em] text-[hsl(var(--phosphor-dim))] block mb-2">
                  $ connect_wallet --required
                </span>
                <p className="text-xs text-[hsl(var(--muted-foreground))] font-terminal"># Connect wallet to view activity stream</p>
              </div>
            )}
          </div>
        )}

        {/* Benchmarks Tab */}
        {activeTab === "benchmarks" && (
          <div className="space-y-4">
            {benchmarks ? (
              <>
                <TerminalCard title="live_yields" icon={<BarChart3 className="w-4 h-4" />}>
                  <div className="flex items-center justify-between mb-4">
                    <p className="font-terminal text-[9px] uppercase tracking-widest text-[hsl(var(--phosphor-dim))] opacity-70">$ yields --live --all</p>
                    <span className="text-[9px] text-[hsl(var(--phosphor-dim))] font-terminal opacity-60">
                      updated: {new Date(benchmarks.timestamp * 1000).toLocaleTimeString()}
                    </span>
                  </div>
                  <div className="grid gap-3">
                    {benchmarks.protocols.map((p, i) => (
                      <div key={i} className="flex items-center justify-between py-3 border-b border-[hsl(var(--border))] last:border-0">
                        <div>
                          <p className="text-sm font-medium font-terminal">{p.name}</p>
                          <p className="text-xs text-[hsl(var(--muted-foreground))]">{p.strategy}{p.token ? ` (${p.token})` : ""}</p>
                        </div>
                        <div className="text-right">
                          <p className="text-lg font-bold tabular-nums font-terminal" style={{ color: p.apy > 5 ? "hsl(148,76%,42%)" : "hsl(var(--foreground))" }}>
                            {p.apy.toFixed(2)}%
                          </p>
                          {p.utilization !== undefined && (
                            <p className="text-[10px] text-[hsl(var(--muted-foreground))] font-terminal">util: {p.utilization}%</p>
                          )}
                          {p.tvl_sol !== undefined && (
                            <p className="text-[10px] text-[hsl(var(--muted-foreground))] font-terminal">tvl: {(p.tvl_sol / 1e6).toFixed(1)}M SOL</p>
                          )}
                        </div>
                      </div>
                    ))}
                  </div>
                </TerminalCard>

                <div className="grid sm:grid-cols-2 gap-4">
                  <TerminalCard title="best_lending" icon={<TrendingUp className="w-4 h-4" />}>
                    <p className="text-xs text-[hsl(var(--muted-foreground))] mb-2">$ yields --best --lending</p>
                    <p className="text-2xl font-bold text-[hsl(var(--phosphor))] text-shadow-phosphor mt-1 font-terminal">{benchmarks.best_lending.apy.toFixed(2)}%</p>
                    <p className="text-xs text-[hsl(var(--muted-foreground))] mt-0.5 capitalize font-terminal">{benchmarks.best_lending.protocol}</p>
                  </TerminalCard>
                  <TerminalCard title="jupiter_volume" icon={<Zap className="w-4 h-4" />}>
                    <p className="text-xs text-[hsl(var(--muted-foreground))] mb-2">$ jupiter --volume 24h</p>
                    <p className="text-2xl font-bold mt-1 font-terminal text-[hsl(var(--accent-cyan))]" style={{ textShadow: "0 0 16px hsla(185,80%,52%,0.70)" }}>${(benchmarks.jupiter_24h_volume_usd / 1e9).toFixed(2)}B</p>
                    <p className="text-xs text-[hsl(var(--muted-foreground))] mt-0.5 font-terminal">
                      impact: {benchmarks.jupiter_price_impact_bps.toFixed(1)} bps
                    </p>
                  </TerminalCard>
                </div>
              </>
            ) : (
              <div className="flex items-center justify-center py-16">
                <div className="flex flex-col items-center gap-3">
                  <span className="font-terminal text-[10px] uppercase tracking-[0.22em] text-[hsl(var(--phosphor-dim))] animate-pulse">loading benchmarks...</span>
                  <span className="inline-block w-2 h-4 bg-[hsl(var(--phosphor))] animate-blink" />
                </div>
              </div>
            )}
          </div>
        )}

        {/* Protocol Info Tab */}
        {activeTab === "protocol" && (
          <TerminalCard title="system_info" icon={<Cpu className="w-4 h-4" />}>
            <p className="font-terminal text-[9px] uppercase tracking-[0.2em] text-[hsl(var(--phosphor-dim))] mb-4 opacity-70">$ kaovault --version --full</p>
            <div className="space-y-3 text-sm">
              <div className="flex items-center justify-between py-2 border-b border-[hsl(var(--border))]">
                <span className="text-[hsl(var(--muted-foreground))] font-terminal">program_id</span>
                <div className="flex items-center gap-2">
                  <code className="text-[hsl(var(--phosphor))] text-xs font-terminal">{PROGRAM_ID.slice(0, 20)}...</code>
                  <a href={explorerUrl(PROGRAM_ID, "account")} target="_blank" rel="noopener noreferrer"
                    className="text-[hsl(var(--accent-purple))] hover:text-[hsl(var(--phosphor))] transition-colors">
                    <ExternalLink className="w-3.5 h-3.5" />
                  </a>
                </div>
              </div>
              {[
                { label: "network",             value: getNetworkLabel(SOLANA_CLUSTER),      online: true  },
                { label: "framework",            value: "Anchor 0.32.1",                      online: false },
                { label: "ai_engine",            value: "MPT + scikit-learn HGB",             online: true  },
                { label: "llm_reasoning",        value: "Claude 3 Haiku",                     online: true  },
                { label: "decision_interval",    value: "15 minutes",                         online: false },
                { label: "safe_mode_threshold",  value: "conf < 60 || vol > 80",              online: false },
                { label: "protocols",            value: "Marinade · marginfi · Jupiter",      online: true  },
                { label: "performance_fee",      value: "10% on profit only",                 online: false },
                { label: "circuit_breaker",      value: "Dynamic AI threshold",               online: true  },
                { label: "notifications",        value: "Telegram + Webhooks",               online: true  },
              ].map(({ label, value, online }, i, arr) => (
                <div key={label} className={`flex justify-between items-center py-2 font-terminal text-xs ${i < arr.length - 1 ? "border-b border-[hsl(var(--border))]" : ""}`}>
                  <span className="text-[hsl(var(--muted-foreground))]">{label}</span>
                  <span className="flex items-center gap-2 text-right">
                    {online && (
                      <span className="w-1.5 h-1.5 rounded-full bg-[hsl(var(--phosphor))] animate-pulse shrink-0"
                        style={{ boxShadow: "0 0 6px hsl(var(--phosphor))" }} />
                    )}
                    <span className={online ? "text-[hsl(var(--phosphor))]" : ""}>{value}</span>
                  </span>
                </div>
              ))}
            </div>
          </TerminalCard>
        )}
      </div>
    </div>
  );
}
