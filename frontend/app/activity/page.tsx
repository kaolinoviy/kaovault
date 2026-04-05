"use client";

import { useEffect, useState } from "react";
import { useWallet } from "@solana/wallet-adapter-react";
import Navbar from "@/components/Navbar";
import { api, GlobalStats, ActivityEvent, BenchmarkData } from "@/lib/api";
import { PROGRAM_ID, SOLANA_CLUSTER, LAMPORTS_PER_SOL, getNetworkLabel } from "@/lib/constants";
import { explorerUrl, formatSol } from "@/lib/solana";
import {
  ExternalLink, Activity, Shield, CheckCircle2, Loader2, AlertCircle,
  Download, Filter, RefreshCw, ArrowUpRight, ArrowDownRight,
  TrendingUp, Brain, Zap, BarChart3
} from "lucide-react";

const EVENT_ICONS: Record<string, any> = {
  rebalance: RefreshCw,
  decision: Brain,
  deposit: ArrowDownRight,
  withdraw: ArrowUpRight,
  compound: TrendingUp,
  fee: BarChart3,
};

const EVENT_COLORS: Record<string, string> = {
  rebalance: "#9945ff",
  decision: "#6366f1",
  deposit: "#14f195",
  withdraw: "#f97316",
  compound: "#22d3ee",
  fee: "#eab308",
};

const EVENT_LABELS: Record<string, string> = {
  rebalance: "Rebalance",
  decision: "AI Decision",
  deposit: "Deposit",
  withdraw: "Withdrawal",
  compound: "Auto-Compound",
  fee: "Fee Collected",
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
        // Vault may not exist yet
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
    <div className="min-h-screen bg-background">
      <Navbar />
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8">
        <div className="flex items-center justify-between mb-2">
          <h1 className="text-2xl font-bold">Protocol Activity</h1>
          {connected && (
            <button
              onClick={handleExportCsv}
              className="flex items-center gap-2 px-4 py-2 bg-[#9945ff]/20 text-[#9945ff] rounded-xl hover:bg-[#9945ff]/30 transition-all text-sm font-medium"
            >
              <Download className="w-4 h-4" />
              Export CSV
            </button>
          )}
        </div>
        <p className="text-sm text-muted-foreground mb-6">Real-time protocol analytics & activity feed</p>

        {/* Tabs */}
        <div className="flex gap-1 bg-card border border-border rounded-xl p-1 mb-6 w-fit">
          {(["history", "benchmarks", "protocol"] as const).map((tab) => (
            <button
              key={tab}
              onClick={() => setActiveTab(tab)}
              className={`px-4 py-2 rounded-lg text-sm font-medium transition-all capitalize ${
                activeTab === tab
                  ? "bg-[#9945ff] text-white shadow-lg shadow-[#9945ff]/25"
                  : "text-muted-foreground hover:text-foreground hover:bg-muted/50"
              }`}
            >
              {tab === "history" ? "Activity Feed" : tab === "benchmarks" ? "Live Benchmarks" : "Protocol Info"}
            </button>
          ))}
        </div>

        {loading && (
          <div className="flex items-center justify-center py-16">
            <Loader2 className="w-8 h-8 animate-spin text-muted-foreground" />
          </div>
        )}

        {error && !stats && (
          <div className="flex items-center gap-3 bg-red-500/10 border border-red-500/30 rounded-xl p-4 mb-8">
            <AlertCircle className="w-5 h-5 text-red-400 shrink-0" />
            <div>
              <p className="font-medium text-red-400 text-sm">Failed to load stats</p>
              <p className="text-xs text-muted-foreground mt-0.5">{error}</p>
            </div>
          </div>
        )}

        {/* Stats Cards */}
        {stats && (
          <div className="grid sm:grid-cols-3 gap-4 mb-8">
            {[
              { icon: Activity, label: "Total Decisions", value: stats.total_decisions, color: "#9945ff" },
              { icon: CheckCircle2, label: "On-chain Executed", value: stats.on_chain_executed, color: "#14f195" },
              { icon: Shield, label: "Safe Mode Triggered", value: stats.safe_mode_triggered, color: "#f97316" },
            ].map(({ icon: Icon, label, value, color }) => (
              <div key={label} className="bg-card border border-border rounded-2xl p-6 hover:border-[#9945ff]/30 transition-all">
                <div className="w-10 h-10 rounded-xl flex items-center justify-center mb-4" style={{ background: color + "20" }}>
                  <Icon className="w-5 h-5" style={{ color }} />
                </div>
                <p className="text-3xl font-bold tabular-nums">{value}</p>
                <p className="text-sm text-muted-foreground mt-1">{label}</p>
              </div>
            ))}
          </div>
        )}

        {/* Activity Feed Tab */}
        {activeTab === "history" && (
          <div className="space-y-4">
            {/* Filter bar */}
            {connected && (
              <div className="flex items-center gap-2 mb-4">
                <Filter className="w-4 h-4 text-muted-foreground" />
                {["all", "rebalance", "decision", "deposit", "withdraw"].map((f) => (
                  <button
                    key={f}
                    onClick={() => setFilter(f)}
                    className={`px-3 py-1.5 text-xs rounded-lg font-medium transition-all capitalize ${
                      filter === f
                        ? "bg-[#9945ff]/20 text-[#9945ff] border border-[#9945ff]/30"
                        : "bg-muted/30 text-muted-foreground hover:text-foreground"
                    }`}
                  >
                    {f}
                  </button>
                ))}
              </div>
            )}

            {/* Events Timeline */}
            {events.length > 0 ? (
              <div className="bg-card border border-border rounded-2xl overflow-hidden">
                <div className="divide-y divide-border">
                  {events.map((event, i) => {
                    const Icon = EVENT_ICONS[event.type] || Activity;
                    const color = EVENT_COLORS[event.type] || "#9945ff";
                    const label = EVENT_LABELS[event.type] || event.type;

                    return (
                      <div key={i} className="flex items-start gap-4 p-4 hover:bg-muted/20 transition-colors">
                        <div
                          className="w-9 h-9 rounded-xl flex items-center justify-center shrink-0 mt-0.5"
                          style={{ background: color + "15" }}
                        >
                          <Icon className="w-4 h-4" style={{ color }} />
                        </div>
                        <div className="flex-1 min-w-0">
                          <div className="flex items-center gap-2 mb-1">
                            <span className="text-sm font-semibold">{label}</span>
                            {event.safe_mode && (
                              <span className="text-[10px] px-1.5 py-0.5 rounded bg-orange-500/20 text-orange-400">Safe Mode</span>
                            )}
                            {event.on_chain_executed && (
                              <span className="text-[10px] px-1.5 py-0.5 rounded bg-green-500/20 text-green-400">On-chain ✓</span>
                            )}
                            {event.sequence !== undefined && (
                              <span className="text-[10px] text-muted-foreground">#{event.sequence}</span>
                            )}
                          </div>

                          {/* Allocation display for rebalance/decision */}
                          {event.staking_bps !== undefined && (
                            <div className="flex gap-3 text-xs text-muted-foreground mb-1">
                              <span>Stake: <b className="text-foreground">{(event.staking_bps! / 100).toFixed(0)}%</b></span>
                              <span>Lend: <b className="text-foreground">{(event.lending_bps! / 100).toFixed(0)}%</b></span>
                              <span>Trade: <b className="text-foreground">{(event.trading_bps! / 100).toFixed(0)}%</b></span>
                              {event.confidence !== undefined && (
                                <span>Conf: <b className="text-foreground">{event.confidence}%</b></span>
                              )}
                            </div>
                          )}

                          {/* Amount for deposit/withdraw */}
                          {event.amount_lamports !== undefined && (
                            <p className="text-xs text-muted-foreground">
                              Amount: <b className="text-foreground">{formatSol(event.amount_lamports)}</b> SOL
                            </p>
                          )}

                          {/* Reasoning snippet */}
                          {event.reasoning && (
                            <p className="text-xs text-muted-foreground mt-1 line-clamp-2 italic">
                              &ldquo;{event.reasoning}&rdquo;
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
                                  className="text-[10px] text-[#9945ff] hover:text-[#14f195] flex items-center gap-1"
                                >
                                  Submit TX <ExternalLink className="w-3 h-3" />
                                </a>
                              )}
                              {event.execute_tx && (
                                <a
                                  href={explorerUrl(event.execute_tx, "tx")}
                                  target="_blank"
                                  rel="noopener noreferrer"
                                  className="text-[10px] text-[#14f195] hover:text-[#9945ff] flex items-center gap-1"
                                >
                                  Execute TX <ExternalLink className="w-3 h-3" />
                                </a>
                              )}
                            </div>
                          )}
                        </div>

                        <div className="text-xs text-muted-foreground text-right shrink-0">
                          {event.timestamp ? new Date(event.timestamp).toLocaleDateString() : "—"}
                          <br />
                          {event.timestamp ? new Date(event.timestamp).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }) : ""}
                          {event.sol_price_usd ? (
                            <div className="mt-1 text-[10px]">${event.sol_price_usd.toFixed(2)}</div>
                          ) : null}
                        </div>
                      </div>
                    );
                  })}
                </div>
              </div>
            ) : connected ? (
              <div className="bg-card border border-border rounded-2xl p-12 text-center">
                <Activity className="w-10 h-10 mx-auto mb-3 text-muted-foreground/50" />
                <p className="text-muted-foreground">No activity yet</p>
                <p className="text-xs text-muted-foreground/60 mt-1">Activity will appear after your vault processes its first decision</p>
              </div>
            ) : (
              <div className="bg-card border border-border rounded-2xl p-12 text-center">
                <Activity className="w-10 h-10 mx-auto mb-3 text-muted-foreground/50" />
                <p className="text-muted-foreground">Connect your wallet to see your activity</p>
              </div>
            )}
          </div>
        )}

        {/* Benchmarks Tab — Dynamic data from YieldFetcher API */}
        {activeTab === "benchmarks" && (
          <div className="space-y-4">
            {benchmarks ? (
              <>
                <div className="bg-card border border-border rounded-2xl p-6">
                  <div className="flex items-center justify-between mb-4">
                    <h2 className="font-semibold">Live DeFi Yields</h2>
                    <span className="text-xs text-muted-foreground">
                      Updated: {new Date(benchmarks.timestamp * 1000).toLocaleTimeString()}
                    </span>
                  </div>
                  <div className="grid gap-3">
                    {benchmarks.protocols.map((p, i) => (
                      <div key={i} className="flex items-center justify-between py-3 border-b border-border last:border-0">
                        <div>
                          <p className="text-sm font-medium">{p.name}</p>
                          <p className="text-xs text-muted-foreground">{p.strategy}{p.token ? ` (${p.token})` : ""}</p>
                        </div>
                        <div className="text-right">
                          <p className="text-lg font-bold tabular-nums" style={{ color: p.apy > 5 ? "#14f195" : "#e2e8f0" }}>
                            {p.apy.toFixed(2)}%
                          </p>
                          {p.utilization !== undefined && (
                            <p className="text-[10px] text-muted-foreground">Util: {p.utilization}%</p>
                          )}
                          {p.tvl_sol !== undefined && (
                            <p className="text-[10px] text-muted-foreground">TVL: {(p.tvl_sol / 1e6).toFixed(1)}M SOL</p>
                          )}
                        </div>
                      </div>
                    ))}
                  </div>
                </div>

                <div className="grid sm:grid-cols-2 gap-4">
                  <div className="bg-card border border-border rounded-2xl p-6">
                    <div className="w-10 h-10 rounded-xl flex items-center justify-center mb-3 bg-green-500/10">
                      <TrendingUp className="w-5 h-5 text-green-400" />
                    </div>
                    <p className="text-xs text-muted-foreground">Best Lending Rate</p>
                    <p className="text-2xl font-bold text-[#14f195] mt-1">{benchmarks.best_lending.apy.toFixed(2)}%</p>
                    <p className="text-xs text-muted-foreground mt-0.5 capitalize">{benchmarks.best_lending.protocol}</p>
                  </div>
                  <div className="bg-card border border-border rounded-2xl p-6">
                    <div className="w-10 h-10 rounded-xl flex items-center justify-center mb-3 bg-purple-500/10">
                      <Zap className="w-5 h-5 text-purple-400" />
                    </div>
                    <p className="text-xs text-muted-foreground">Jupiter 24h Volume</p>
                    <p className="text-2xl font-bold mt-1">${(benchmarks.jupiter_24h_volume_usd / 1e9).toFixed(2)}B</p>
                    <p className="text-xs text-muted-foreground mt-0.5">
                      Price impact: {benchmarks.jupiter_price_impact_bps.toFixed(1)} bps
                    </p>
                  </div>
                </div>
              </>
            ) : (
              <div className="flex items-center justify-center py-16">
                <Loader2 className="w-8 h-8 animate-spin text-muted-foreground" />
              </div>
            )}
          </div>
        )}

        {/* Protocol Info Tab */}
        {activeTab === "protocol" && (
          <div className="bg-card border border-border rounded-2xl p-6">
            <h2 className="font-semibold mb-4">Program Details</h2>
            <div className="space-y-3 text-sm">
              <div className="flex items-center justify-between py-2 border-b border-border">
                <span className="text-muted-foreground">Program ID</span>
                <div className="flex items-center gap-2">
                  <code className="text-[#14f195] text-xs font-mono">{PROGRAM_ID.slice(0, 20)}...</code>
                  <a href={explorerUrl(PROGRAM_ID, "account")} target="_blank" rel="noopener noreferrer"
                    className="text-[#9945ff] hover:text-[#14f195] transition-colors">
                    <ExternalLink className="w-3.5 h-3.5" />
                  </a>
                </div>
              </div>
              {[
                { label: "Network", value: getNetworkLabel(SOLANA_CLUSTER) },
                { label: "Framework", value: "Anchor 0.32.1" },
                { label: "AI Engine", value: "MPT + scikit-learn HistGradientBoosting" },
                { label: "LLM Reasoning", value: "Claude 3 Haiku" },
                { label: "Decision Interval", value: "Every 15 minutes" },
                { label: "Safe Mode Threshold", value: "Confidence < 60 or Volatility > 80" },
                { label: "Protocols Integrated", value: "Marinade, marginfi, Kamino, Jupiter" },
                { label: "Performance Fee", value: "10% (configurable, max 30%)" },
                { label: "Circuit Breaker", value: "Dynamic threshold from AI" },
                { label: "Notifications", value: "Telegram bot + Webhooks" },
              ].map(({ label, value }, i, arr) => (
                <div key={label} className={"flex justify-between py-2" + (i < arr.length - 1 ? " border-b border-border" : "")}>
                  <span className="text-muted-foreground">{label}</span>
                  <span className="text-right">{value}</span>
                </div>
              ))}
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
