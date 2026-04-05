"use client";

import { useState, useEffect, useCallback } from "react";
import { useWallet, useConnection } from "@solana/wallet-adapter-react";
import { useRouter } from "next/navigation";
import { LAMPORTS_PER_SOL } from "@/lib/constants";
import Navbar from "@/components/Navbar";
import AllocationPie from "@/components/AllocationPie";
import PerformanceChart from "@/components/PerformanceChart";
import DecisionTable from "@/components/DecisionTable";
import CreateVaultModal from "@/components/CreateVaultModal";
import DepositModal from "@/components/DepositModal";
import WithdrawModal from "@/components/WithdrawModal";
import VaultSettingsModal from "@/components/VaultSettingsModal";
import BenchmarkComparison from "@/components/BenchmarkComparison";
import { api, VaultState, Decision, Snapshot } from "@/lib/api";
import { formatSol, calcPnlPercent, bpsToPercent, explorerUrl, shortAddress, parseRiskProfile } from "@/lib/solana";
import {
  AlertTriangle, AlertCircle, Shield, RefreshCw, Plus,
  ArrowDownToLine, ArrowUpFromLine, ExternalLink, Activity,
  Loader2, Settings, TrendingUp, DollarSign, Brain, Info
} from "lucide-react";

export default function Dashboard() {
  const { publicKey, connected } = useWallet();
  const { connection } = useConnection();
  const router = useRouter();

  const [vault, setVault] = useState<VaultState | null>(null);
  const [decisions, setDecisions] = useState<Decision[]>([]);
  const [snapshots, setSnapshots] = useState<Snapshot[]>([]);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [noVault, setNoVault] = useState(false);
  const [showCreateModal, setShowCreateModal] = useState(false);
  const [showDepositModal, setShowDepositModal] = useState(false);
  const [showWithdrawModal, setShowWithdrawModal] = useState(false);
  const [showSettingsModal, setShowSettingsModal] = useState(false);
  const [activeTab, setActiveTab] = useState<"overview" | "decisions" | "analytics">("overview");
  const [walletBalance, setWalletBalance] = useState<number | null>(null);
  const [fetchError, setFetchError] = useState<string | null>(null);
  const [showUsd, setShowUsd] = useState(false);

  const fetchData = useCallback(async () => {
    if (!publicKey) return;
    try {
      const bal = await connection.getBalance(publicKey);
      setWalletBalance(bal);

      const vaultData = await api.getVault(publicKey.toBase58());
      setVault(vaultData);
      setNoVault(false);
      setFetchError(null);
      const [dec, snaps] = await Promise.all([
        api.getDecisions(vaultData.pubkey, 50),
        api.getSnapshots(vaultData.pubkey, 48),
      ]);
      setDecisions(dec);
      setSnapshots(snaps);
    } catch (e) {
      const msg = e instanceof Error ? e.message : String(e);
      if (msg.includes("404")) {
        setNoVault(true);
        setFetchError(null);
      } else {
        setFetchError(msg);
      }
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, [publicKey, connection]);

  useEffect(() => {
    if (!connected) { router.push("/"); return; }
    fetchData();
    const interval = setInterval(fetchData, 30_000);
    return () => clearInterval(interval);
  }, [connected, fetchData, router]);

  if (!connected) return null;

  if (loading) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-background">
        <div className="flex flex-col items-center gap-4">
          <Loader2 className="w-8 h-8 animate-spin text-[#9945ff]" />
          <p className="text-sm text-muted-foreground">Loading vault data...</p>
        </div>
      </div>
    );
  }

  const pnlLamports = vault ? vault.current_value - vault.deposited_amount : 0;
  const pnlPercent = vault ? calcPnlPercent(vault.current_value, vault.deposited_amount) : 0;
  const isProfit = pnlLamports >= 0;
  const solPrice = vault?.sol_price_usd || 0;

  const fmtValue = (lamports: number) => {
    if (showUsd && solPrice > 0) {
      return "$" + (lamports / LAMPORTS_PER_SOL * solPrice).toFixed(2);
    }
    return formatSol(lamports, 4) + " SOL";
  };

  // Latest AI reasoning
  const latestReasoning = decisions.length > 0 ? decisions[0]?.market_snapshot?.reasoning : null;

  return (
    <div className="min-h-screen bg-background">
      <Navbar />
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-6 sm:py-8">

        {/* Header */}
        <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between mb-6 gap-4">
          <div>
            <h1 className="text-2xl font-bold">My Vault</h1>
            <p className="text-sm text-muted-foreground mt-0.5">
              {publicKey ? shortAddress(publicKey.toBase58(), 6) : ""}
              {walletBalance !== null && (
                <span className="ml-2 text-[#14f195]">
                  ({(walletBalance / LAMPORTS_PER_SOL).toFixed(4)} SOL)
                </span>
              )}
            </p>
          </div>
          <div className="flex items-center gap-2 sm:gap-3 flex-wrap">
            {/* USD/SOL toggle */}
            {vault && solPrice > 0 && (
              <button onClick={() => setShowUsd(!showUsd)}
                className="flex items-center gap-1.5 px-3 py-2 rounded-lg border border-border hover:bg-accent transition-colors text-xs font-medium"
                title="Toggle USD/SOL display">
                <DollarSign className="w-3.5 h-3.5" />
                {showUsd ? "USD" : "SOL"}
              </button>
            )}
            <button onClick={() => { setRefreshing(true); fetchData(); }} disabled={refreshing}
              className="p-2 rounded-lg border border-border hover:bg-accent transition-colors">
              <RefreshCw className={"w-4 h-4" + (refreshing ? " animate-spin" : "")} />
            </button>
            {vault && (
              <>
                <button onClick={() => setShowWithdrawModal(true)}
                  className="flex items-center gap-2 px-3 sm:px-4 py-2 rounded-lg border border-red-500/30 text-red-400 hover:bg-red-500/10 transition-colors text-sm font-medium">
                  <ArrowUpFromLine className="w-4 h-4" />
                  <span className="hidden sm:inline">Withdraw</span>
                </button>
                <button onClick={() => setShowDepositModal(true)}
                  className="flex items-center gap-2 px-3 sm:px-4 py-2 rounded-lg border border-border hover:bg-accent transition-colors text-sm font-medium">
                  <ArrowDownToLine className="w-4 h-4" />
                  <span className="hidden sm:inline">Deposit</span>
                </button>
                <button onClick={() => setShowSettingsModal(true)}
                  className="p-2 rounded-lg border border-border hover:bg-accent transition-colors" title="Vault Settings">
                  <Settings className="w-4 h-4" />
                </button>
              </>
            )}
            {noVault && (
              <button onClick={() => setShowCreateModal(true)}
                className="flex items-center gap-2 px-4 py-2 rounded-lg font-medium text-sm bg-gradient-to-r from-[#9945ff] to-[#14f195] text-black hover:opacity-90 transition-opacity">
                <Plus className="w-4 h-4" /> Create Vault
              </button>
            )}
          </div>
        </div>

        {/* Telegram Bot Banner */}
        {vault && (
          <div className="mb-5 flex flex-col sm:flex-row items-start justify-between gap-3 bg-[#9945ff]/10 border border-[#9945ff]/30 rounded-xl p-4">
            <div className="flex items-start gap-3">
              <Activity className="w-5 h-5 text-[#9945ff] shrink-0 mt-0.5" />
              <div>
                <p className="font-medium text-[#9945ff] text-sm">Real-time AI Alerts via Telegram</p>
                <p className="text-xs text-muted-foreground mt-0.5">
                  Get notified when the agent rebalances, circuit breaker triggers, and daily summaries.
                </p>
              </div>
            </div>
            <div className="bg-background border border-border px-3 py-1.5 rounded-md text-xs font-mono text-muted-foreground cursor-auto select-all whitespace-nowrap">
              /link {vault.pubkey}
            </div>
          </div>
        )}

        {/* AI Reasoning Banner */}
        {vault && latestReasoning && (
          <div className="mb-5 flex items-start gap-3 bg-[#14f195]/5 border border-[#14f195]/20 rounded-xl p-4">
            <Brain className="w-5 h-5 text-[#14f195] shrink-0 mt-0.5" />
            <div>
              <p className="font-medium text-[#14f195] text-sm">Latest AI Reasoning</p>
              <p className="text-sm text-muted-foreground mt-1 leading-relaxed italic">
                "{latestReasoning}"
              </p>
            </div>
          </div>
        )}

        {fetchError && (
          <div className="mb-5 flex items-start gap-3 bg-red-500/10 border border-red-500/30 rounded-xl p-4">
            <AlertCircle className="w-5 h-5 text-red-400 shrink-0 mt-0.5" />
            <div>
              <p className="font-medium text-red-400 text-sm">Failed to load vault data</p>
              <p className="text-xs text-muted-foreground mt-0.5">{fetchError}</p>
            </div>
          </div>
        )}

        {noVault ? (
          /* ── Onboarding: No Vault ─── */
          <div className="border border-border rounded-2xl p-8 sm:p-16 text-center">
            <div className="w-16 h-16 rounded-2xl bg-[#9945ff]/10 border border-[#9945ff]/20 flex items-center justify-center mx-auto mb-5">
              <Activity className="w-8 h-8 text-[#9945ff]" />
            </div>
            <h2 className="text-xl font-semibold mb-2">Welcome to KaoVault</h2>
            <p className="text-muted-foreground text-sm max-w-md mx-auto mb-4">
              Create a vault to start. The AI agent will autonomously manage your SOL across
              staking, lending, and trading strategies to maximize yield.
            </p>
            <div className="bg-card border border-border rounded-xl p-4 max-w-md mx-auto mb-6 text-left">
              <p className="text-xs font-semibold mb-3 text-[#9945ff]">How it works:</p>
              <div className="space-y-2 text-xs text-muted-foreground">
                <div className="flex gap-2"><span className="text-[#14f195] font-bold">1.</span> You deposit SOL and choose a risk profile</div>
                <div className="flex gap-2"><span className="text-[#14f195] font-bold">2.</span> AI analyses markets every 15 minutes (Pyth oracle + ML model)</div>
                <div className="flex gap-2"><span className="text-[#14f195] font-bold">3.</span> Decisions are hashed and recorded on Solana before execution</div>
                <div className="flex gap-2"><span className="text-[#14f195] font-bold">4.</span> Funds are allocated across Marinade staking, marginfi lending, Jupiter trading</div>
                <div className="flex gap-2"><span className="text-[#14f195] font-bold">5.</span> Circuit breakers protect against excessive drawdowns</div>
              </div>
            </div>
            <div className="flex items-center justify-center gap-2 text-xs text-muted-foreground mb-6">
              <Info className="w-3.5 h-3.5" />
              <span>You maintain full custody. Withdraw anytime. 10% performance fee on profits only.</span>
            </div>
            <button onClick={() => setShowCreateModal(true)}
              className="inline-flex items-center gap-2 px-6 py-3 rounded-xl font-semibold text-sm bg-gradient-to-r from-[#9945ff] to-[#14f195] text-black hover:opacity-90 transition-opacity">
              <Plus className="w-4 h-4" /> Create Vault
            </button>
          </div>
        ) : vault ? (
          <>
            {/* Status Alerts */}
            {vault.is_circuit_broken && (
              <div className="mb-5 flex items-start gap-3 bg-red-500/10 border border-red-500/30 rounded-xl p-4">
                <AlertTriangle className="w-5 h-5 text-red-400 shrink-0 mt-0.5" />
                <div>
                  <p className="font-medium text-red-400 text-sm">Circuit Breaker Active</p>
                  <p className="text-xs text-muted-foreground mt-0.5">
                    Drawdown threshold reached. AI trading halted. Funds safe — withdraw anytime.
                  </p>
                </div>
              </div>
            )}

            {vault.safe_mode && !vault.is_circuit_broken && (
              <div className="mb-5 flex items-start gap-3 bg-yellow-400/10 border border-yellow-400/30 rounded-xl p-4">
                <Shield className="w-5 h-5 text-yellow-400 shrink-0 mt-0.5" />
                <div>
                  <p className="font-medium text-yellow-400 text-sm">Safe Mode Active</p>
                  <p className="text-xs text-muted-foreground mt-0.5">
                    High volatility detected. Funds moved to staking until conditions improve.
                  </p>
                </div>
              </div>
            )}

            {/* ── Stat Cards ─── */}
            <div className="grid grid-cols-2 lg:grid-cols-5 gap-3 sm:gap-4 mb-6">
              {/* Vault Value */}
              <div className="bg-card border border-border rounded-xl p-4">
                <p className="text-xs text-muted-foreground mb-1">Vault Value</p>
                <p className="text-lg sm:text-xl font-bold tabular-nums">{fmtValue(vault.current_value)}</p>
                <p className="text-xs text-muted-foreground mt-0.5">
                  Deposited: {fmtValue(vault.deposited_amount)}
                </p>
              </div>

              {/* P&L */}
              <div className="bg-card border border-border rounded-xl p-4">
                <p className="text-xs text-muted-foreground mb-1">P&L</p>
                <p className={"text-lg sm:text-xl font-bold tabular-nums " + (isProfit ? "text-[#14f195]" : "text-red-400")}>
                  {isProfit ? "+" : ""}{fmtValue(Math.abs(pnlLamports))}
                </p>
                <p className="text-xs text-muted-foreground mt-0.5">
                  {isProfit ? "+" : ""}{pnlPercent.toFixed(2)}%
                </p>
              </div>

              {/* APY */}
              <div className="bg-card border border-border rounded-xl p-4">
                <p className="text-xs text-muted-foreground mb-1">APY (7d / 30d)</p>
                <p className="text-lg sm:text-xl font-bold tabular-nums text-[#14f195]">
                  {vault.apy ? `${vault.apy.apy_7d.toFixed(1)}%` : "—"}
                </p>
                <p className="text-xs text-muted-foreground mt-0.5">
                  30d: {vault.apy ? `${vault.apy.apy_30d.toFixed(1)}%` : "—"}
                  {" · All: "}
                  {vault.apy ? `${vault.apy.apy_all_time.toFixed(1)}%` : "—"}
                </p>
              </div>

              {/* AI Decisions */}
              <div className="bg-card border border-border rounded-xl p-4">
                <p className="text-xs text-muted-foreground mb-1">AI Decisions</p>
                <p className="text-lg sm:text-xl font-bold tabular-nums">{vault.total_decisions}</p>
                <p className="text-xs text-muted-foreground mt-0.5">
                  {decisions.filter(d => d.on_chain_executed).length} executed on-chain
                </p>
              </div>

              {/* Risk Profile */}
              <div className="bg-card border border-border rounded-xl p-4 col-span-2 lg:col-span-1">
                <p className="text-xs text-muted-foreground mb-1">Risk Profile</p>
                <p className="text-lg sm:text-xl font-bold tabular-nums">
                  {parseRiskProfile(vault.risk_profile)}
                </p>
                <p className="text-xs text-muted-foreground mt-0.5">
                  {(vault.drawdown_threshold_bps / 100).toFixed(0)}% max drawdown · 10% fee
                </p>
              </div>
            </div>

            {/* ── Tab Navigation ─── */}
            <div className="flex gap-1 mb-6 border border-border rounded-xl p-1 w-fit overflow-x-auto">
              {(["overview", "decisions", "analytics"] as const).map((tab) => (
                <button key={tab} onClick={() => setActiveTab(tab)}
                  className={"px-3 sm:px-4 py-1.5 rounded-lg text-sm font-medium capitalize transition-colors whitespace-nowrap " +
                    (activeTab === tab ? "bg-accent text-foreground" : "text-muted-foreground hover:text-foreground")}>
                  {tab}
                </button>
              ))}
            </div>

            {/* ── Overview Tab ─── */}
            {activeTab === "overview" && (
              <div className="grid lg:grid-cols-2 gap-6">
                <div className="bg-card border border-border rounded-2xl p-5 sm:p-6">
                  <h3 className="font-semibold mb-1">Current Allocation</h3>
                  <p className="text-xs text-muted-foreground mb-4">Set by AI agent on last decision cycle</p>
                  <AllocationPie
                    staking={vault.staking_allocation_bps}
                    lending={vault.lending_allocation_bps}
                    trading={vault.trading_allocation_bps}
                    safeMode={vault.safe_mode}
                  />
                  <div className="grid grid-cols-3 gap-2 sm:gap-3 mt-2">
                    {[
                      { label: "Staking", bps: vault.staking_allocation_bps, color: "#14f195", desc: "Marinade" },
                      { label: "Lending", bps: vault.lending_allocation_bps, color: "#9945ff", desc: "marginfi" },
                      { label: "Trading", bps: vault.trading_allocation_bps, color: "#f97316", desc: "Jupiter" },
                    ].map(({ label, bps, color, desc }) => (
                      <div key={label} className="text-center bg-secondary/50 rounded-lg p-2 sm:p-3">
                        <div className="text-base sm:text-lg font-bold tabular-nums" style={{ color }}>{bpsToPercent(bps)}</div>
                        <div className="text-xs text-muted-foreground">{label}</div>
                        <div className="text-[10px] text-muted-foreground/60">{desc}</div>
                      </div>
                    ))}
                  </div>
                </div>

                <div className="bg-card border border-border rounded-2xl p-5 sm:p-6">
                  <div className="flex items-center justify-between mb-4">
                    <div>
                      <h3 className="font-semibold">Performance</h3>
                      <p className="text-xs text-muted-foreground">Last 48 snapshots</p>
                    </div>
                    {vault.pubkey && (
                      <a href={explorerUrl(vault.pubkey, "account")} target="_blank" rel="noopener noreferrer"
                        className="text-xs text-[#9945ff] hover:text-[#14f195] flex items-center gap-1 transition-colors">
                        Explorer <ExternalLink className="w-3 h-3" />
                      </a>
                    )}
                  </div>
                  <PerformanceChart snapshots={snapshots} />
                  <div className="mt-4 pt-4 border-t border-border grid grid-cols-2 gap-4 text-sm">
                    <div>
                      <p className="text-xs text-muted-foreground">Peak Value</p>
                      <p className="font-semibold tabular-nums">{fmtValue(vault.peak_value)}</p>
                    </div>
                    <div>
                      <p className="text-xs text-muted-foreground">Max Drawdown Limit</p>
                      <p className="font-semibold">{(vault.drawdown_threshold_bps / 100).toFixed(0)}%</p>
                    </div>
                  </div>
                </div>
              </div>
            )}

            {/* ── Decisions Tab ─── */}
            {activeTab === "decisions" && (
              <div className="bg-card border border-border rounded-2xl p-5 sm:p-6">
                <div className="flex items-center justify-between mb-6">
                  <div>
                    <h3 className="font-semibold">AI Decision Log</h3>
                    <p className="text-xs text-muted-foreground mt-0.5">
                      Every decision hash is recorded on-chain before execution
                    </p>
                  </div>
                  <span className="text-xs text-muted-foreground">{decisions.length} records</span>
                </div>
                <DecisionTable decisions={decisions} />
              </div>
            )}

            {/* ── Analytics Tab (NEW) ─── */}
            {activeTab === "analytics" && (
              <div className="space-y-6">
                {/* APY Comparison */}
                <div className="bg-card border border-border rounded-2xl p-5 sm:p-6">
                  <h3 className="font-semibold mb-4">Yield Analysis</h3>
                  <div className="grid grid-cols-2 sm:grid-cols-4 gap-4">
                    <div className="bg-secondary/30 rounded-xl p-4 text-center">
                      <TrendingUp className="w-5 h-5 text-[#14f195] mx-auto mb-2" />
                      <p className="text-2xl font-bold tabular-nums text-[#14f195]">
                        {vault.apy?.apy_7d?.toFixed(1) || "0.0"}%
                      </p>
                      <p className="text-xs text-muted-foreground mt-1">7-Day APY</p>
                    </div>
                    <div className="bg-secondary/30 rounded-xl p-4 text-center">
                      <TrendingUp className="w-5 h-5 text-[#9945ff] mx-auto mb-2" />
                      <p className="text-2xl font-bold tabular-nums text-[#9945ff]">
                        {vault.apy?.apy_30d?.toFixed(1) || "0.0"}%
                      </p>
                      <p className="text-xs text-muted-foreground mt-1">30-Day APY</p>
                    </div>
                    <div className="bg-secondary/30 rounded-xl p-4 text-center">
                      <TrendingUp className="w-5 h-5 text-[#f97316] mx-auto mb-2" />
                      <p className="text-2xl font-bold tabular-nums text-[#f97316]">
                        {vault.apy?.apy_all_time?.toFixed(1) || "0.0"}%
                      </p>
                      <p className="text-xs text-muted-foreground mt-1">All-Time APY</p>
                    </div>
                    <div className="bg-secondary/30 rounded-xl p-4 text-center">
                      <DollarSign className="w-5 h-5 text-muted-foreground mx-auto mb-2" />
                      <p className="text-2xl font-bold tabular-nums">
                        {vault.apy?.total_return_pct?.toFixed(2) || "0.00"}%
                      </p>
                      <p className="text-xs text-muted-foreground mt-1">Total Return</p>
                    </div>
                  </div>
                </div>

                {/* Strategy Performance */}
                <div className="grid sm:grid-cols-3 gap-4">
                  {[
                    { name: "Marinade Staking", bps: vault.staking_allocation_bps, color: "#14f195", icon: "🟢", desc: "Liquid staking via mSOL" },
                    { name: "marginfi Lending", bps: vault.lending_allocation_bps, color: "#9945ff", icon: "🟣", desc: "SOL supply lending" },
                    { name: "Jupiter Trading", bps: vault.trading_allocation_bps, color: "#f97316", icon: "🟠", desc: "AI-directed swaps" },
                  ].map(({ name, bps, color, icon, desc }) => (
                    <div key={name} className="bg-card border border-border rounded-2xl p-5">
                      <div className="flex items-center gap-2 mb-3">
                        <span>{icon}</span>
                        <h4 className="font-semibold text-sm">{name}</h4>
                      </div>
                      <p className="text-2xl font-bold tabular-nums" style={{ color }}>
                        {bpsToPercent(bps)}
                      </p>
                      <p className="text-xs text-muted-foreground mt-1">{desc}</p>
                      <div className="mt-3 h-2 bg-secondary rounded-full overflow-hidden">
                        <div className="h-full rounded-full" style={{ width: `${bps / 100}%`, background: color }} />
                      </div>
                    </div>
                  ))}
                </div>

                {/* Benchmark Comparison — Dynamic data from API */}
                <BenchmarkComparison vaultApy={vault.apy?.apy_30d ?? 0} />
              </div>
            )}
          </>
        ) : null}
      </div>

      {showCreateModal && (
        <CreateVaultModal onClose={() => setShowCreateModal(false)} onSuccess={() => { fetchData(); setShowCreateModal(false); }} />
      )}
      {showDepositModal && vault && (
        <DepositModal onClose={() => setShowDepositModal(false)} onSuccess={() => { fetchData(); setShowDepositModal(false); }} />
      )}
      {showWithdrawModal && vault && (
        <WithdrawModal currentValue={vault.current_value} onClose={() => setShowWithdrawModal(false)} onSuccess={() => { fetchData(); setShowWithdrawModal(false); }} />
      )}
      {showSettingsModal && vault && (
        <VaultSettingsModal
          currentProfile={vault.risk_profile}
          currentDrawdownBps={vault.drawdown_threshold_bps}
          isCircuitBroken={vault.is_circuit_broken}
          onClose={() => setShowSettingsModal(false)}
          onSuccess={() => { fetchData(); setShowSettingsModal(false); }}
        />
      )}
    </div>
  );
}
