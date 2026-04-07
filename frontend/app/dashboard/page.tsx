"use client";

import { useState, useEffect, useCallback } from "react";
import { useWallet, useConnection } from "@solana/wallet-adapter-react";
import { useRouter } from "next/navigation";
import { motion } from "framer-motion";
import { LAMPORTS_PER_SOL } from "@/lib/constants";
import Navbar from "@/components/Navbar";
import AllocationPie from "@/components/AllocationPie";
import PerformanceChart from "@/components/PerformanceChart";
import DecisionTable from "@/components/DecisionTable";
import CreateVaultModal from "@/components/CreateVaultModal";
import DepositModal from "@/components/DepositModal";
import WithdrawModal from "@/components/WithdrawModal";
import VaultSettingsModal from "@/components/VaultSettingsModal";
import { FiatRampModal } from "@/components/FiatRampModal";
import BenchmarkComparison from "@/components/BenchmarkComparison";
import RWADashboard from "@/components/RWADashboard";
import { api, VaultState, Decision, Snapshot } from "@/lib/api";
import { formatSol, calcPnlPercent, bpsToPercent, explorerUrl, shortAddress, parseRiskProfile } from "@/lib/solana";
import {
  AlertTriangle, AlertCircle, Shield, RefreshCw, Plus,
  ArrowDownToLine, ArrowUpFromLine, ExternalLink, Activity,
  Loader2, Settings, TrendingUp, DollarSign, Brain, Info, ChevronDown,
  Terminal, Cpu, Wallet, BarChart3, Globe
} from "lucide-react";
import { TerminalPrompt, KaomojiStatus, TerminalCard, CommandButton } from "@/components/ui/Terminal";

export default function Dashboard() {
  const { publicKey, connected } = useWallet();
  const { connection } = useConnection();
  const router = useRouter();

  const [vaults, setVaults] = useState<VaultState[]>([]);
  const [selectedVaultIndex, setSelectedVaultIndex] = useState<number>(0);
  const [decisions, setDecisions] = useState<Decision[]>([]);
  const [snapshots, setSnapshots] = useState<Snapshot[]>([]);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [noVault, setNoVault] = useState(false);
  const [showCreateModal, setShowCreateModal] = useState(false);
  const [showDepositModal, setShowDepositModal] = useState(false);
  const [showWithdrawModal, setShowWithdrawModal] = useState(false);
  const [showSettingsModal, setShowSettingsModal] = useState(false);
  const [activeTab, setActiveTab] = useState<"overview" | "decisions" | "analytics" | "rwa">("overview");
  const [walletBalance, setWalletBalance] = useState<number | null>(null);
  const [fetchError, setFetchError] = useState<string | null>(null);
  const [showUsd, setShowUsd] = useState(false);

  const fetchData = useCallback(async () => {
    if (!publicKey) return;
    try {
      const bal = await connection.getBalance(publicKey);
      setWalletBalance(bal);

      const vaultsData = await api.getVaults(publicKey.toBase58());
      setVaults(vaultsData.vaults);
      setNoVault(vaultsData.vaults.length === 0);
      setFetchError(null);
      
      if (vaultsData.vaults.length > 0) {
        const vaultIndex = Math.min(selectedVaultIndex, vaultsData.vaults.length - 1);
        const vault = vaultsData.vaults[vaultIndex];
        const [dec, snaps] = await Promise.all([
          api.getDecisions(vault.pubkey, 50),
          api.getSnapshots(vault.pubkey, 48),
        ]);
        setDecisions(dec);
        setSnapshots(snaps);
      }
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
  }, [publicKey, connection, selectedVaultIndex]);

  useEffect(() => {
    if (!connected) { router.push("/"); return; }
    fetchData();
    const interval = setInterval(fetchData, 30_000);
    return () => clearInterval(interval);
  }, [connected, fetchData, router]);

  if (!connected) return null;

  if (loading) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-[hsl(var(--bg-deep))] font-terminal">
        <div className="flex flex-col items-start gap-3 w-64">
          <div className="flex items-center gap-3 mb-2">
            <div className="w-7 h-7 border border-[hsla(148,80%,52%,0.35)] bg-[hsla(148,80%,52%,0.06)] flex items-center justify-center">
              <span className="font-display font-bold text-[hsl(var(--phosphor))] text-xs">K</span>
            </div>
            <span className="font-terminal text-[10px] uppercase tracking-[0.26em] text-[hsl(var(--phosphor-dim))] opacity-60">
              kv_agent
            </span>
          </div>
          {[
            "connecting to rpc...",
            "fetching vault state...",
            "loading decision history...",
          ].map((line, i) => (
            <motion.div
              key={line}
              initial={{ opacity: 0, x: -6 }}
              animate={{ opacity: 1, x: 0 }}
              transition={{ delay: i * 0.22, duration: 0.18 }}
              className="flex items-center gap-2"
            >
              <span className="font-terminal text-[9px] text-[hsl(var(--phosphor-dim))] opacity-40">[{String(i+1).padStart(2,'0')}]</span>
              <span className="font-terminal text-[11px] text-[hsl(var(--muted-foreground))]">{line}</span>
            </motion.div>
          ))}
          <div className="w-full mt-2 h-[2px] bg-[hsla(148,80%,52%,0.07)] overflow-hidden">
            <motion.div
              className="h-full bg-[hsl(var(--phosphor))]"
              initial={{ width: "0%" }}
              animate={{ width: "100%" }}
              transition={{ duration: 1.6, ease: "easeInOut", repeat: Infinity, repeatType: "reverse" }}
              style={{ boxShadow: "0 0 10px hsl(var(--phosphor))" }}
            />
          </div>
          <span className="inline-block w-[6px] h-[13px] bg-[hsl(var(--phosphor))] animate-blink opacity-80 mt-1"
            style={{ boxShadow: "0 0 5px hsl(var(--phosphor))" }} />
        </div>
      </div>
    );
  }

  const selectedVault = vaults[selectedVaultIndex] || null;
  const pnlLamports = selectedVault ? selectedVault.current_value - selectedVault.deposited_amount : 0;
  const pnlPercent = selectedVault ? calcPnlPercent(selectedVault.current_value, selectedVault.deposited_amount) : 0;
  const isProfit = pnlLamports >= 0;
  const solPrice = selectedVault?.sol_price_usd || 0;

  const fmtValue = (lamports: number) => {
    if (showUsd && solPrice > 0) {
      return "$" + (lamports / LAMPORTS_PER_SOL * solPrice).toFixed(2);
    }
    return formatSol(lamports, 4) + " SOL";
  };

  const latestReasoning = decisions.length > 0 ? decisions[0]?.market_snapshot?.reasoning : null;

  // determine ai mood for kaomoji
  const getAiMood = () => {
    if (selectedVault?.is_circuit_broken) return "danger";
    if (selectedVault?.safe_mode) return "warning";
    if (isProfit && pnlPercent > 5) return "profit";
    if (!isProfit && pnlPercent < -5) return "loss";
    return "neutral";
  };

  return (
    <div className="min-h-screen bg-[hsl(var(--bg-deep))] font-terminal">
      <Navbar />
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-6 sm:py-8">

        {/* Header */}
        <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between mb-7 gap-4">
          <div>
            <div className="flex items-center gap-3 mb-2.5">
              <div className="flex items-center gap-2 border border-[hsla(148,100%,66%,0.28)] px-2.5 py-1.5 bg-[hsla(148,100%,66%,0.05)]"
                style={{ boxShadow: "0 0 16px hsla(148,100%,66%,0.07)" }}>
                <span className="status-dot" />
                <TerminalPrompt path="~/vault" className="text-[10px]">status --live</TerminalPrompt>
              </div>
              <KaomojiStatus mood={getAiMood() as any} size="sm" />
            </div>
            <div className="flex items-center gap-3">
              <h1 className="font-terminal text-xl font-bold tracking-[0.02em]">
                <span className="text-[hsl(var(--phosphor-dim))] opacity-50 font-normal">~/</span>
                <span className="text-[hsl(var(--phosphor))]" style={{ textShadow: "0 0 14px hsla(148,100%,66%,0.55)" }}>vault</span>
              </h1>
              {vaults.length > 1 && (
                <div className="relative">
                  <select
                    value={selectedVaultIndex}
                    onChange={(e) => setSelectedVaultIndex(Number(e.target.value))}
                    className="appearance-none bg-[hsl(var(--bg-card))] border border-[hsl(var(--border))] px-3 py-1.5 pr-8 text-sm font-terminal cursor-pointer hover:border-[hsla(148,76%,42%,0.4)] transition-colors focus:outline-none focus:border-[hsl(var(--phosphor))]"
                  >
                    {vaults.map((v, idx) => (
                      <option key={v.pubkey} value={idx}>
                        Vault_{v.vault_index + 1} [{parseRiskProfile(v.risk_profile)}]
                      </option>
                    ))}
                  </select>
                  <ChevronDown className="absolute right-2 top-1/2 -translate-y-1/2 w-4 h-4 pointer-events-none text-[hsl(var(--muted-foreground))]" />
                </div>
              )}
            </div>
            <p className="text-xs text-[hsl(var(--muted-foreground))] mt-1 font-terminal">
              {publicKey ? shortAddress(publicKey.toBase58(), 6) : ""}
              {walletBalance !== null && (
                <span className="ml-2 text-[hsl(var(--phosphor))]">
                  [{(walletBalance / LAMPORTS_PER_SOL).toFixed(4)} SOL]
                </span>
              )}
            </p>
          </div>
          <div className="flex items-center gap-2 sm:gap-3 flex-wrap">
            {selectedVault && solPrice > 0 && (
              <button onClick={() => setShowUsd(!showUsd)}
                className="flex items-center gap-1.5 px-3 py-2 border border-[hsl(var(--border))] hover:border-[hsla(148,76%,42%,0.4)] hover:bg-[hsl(var(--bg-surface))] transition-all text-xs font-terminal"
                title="Toggle USD/SOL display">
                <DollarSign className="w-3.5 h-3.5 text-[hsl(var(--phosphor))]" />
                {showUsd ? "USD" : "SOL"}
              </button>
            )}
            <button onClick={() => { setRefreshing(true); fetchData(); }} disabled={refreshing}
              className="p-2 border border-[hsl(var(--border))] hover:border-[hsla(148,76%,42%,0.4)] hover:bg-[hsl(var(--bg-surface))] transition-all">
              <RefreshCw className={"w-4 h-4 text-[hsl(var(--phosphor))]" + (refreshing ? " animate-spin" : "")} />
            </button>
            {selectedVault && (
              <>
                <CommandButton variant="danger" onClick={() => setShowWithdrawModal(true)}>
                  <ArrowUpFromLine className="w-4 h-4" />
                  <span className="hidden sm:inline">Withdraw</span>
                </CommandButton>
                <CommandButton variant="secondary" onClick={() => setShowDepositModal(true)}>
                  <ArrowDownToLine className="w-4 h-4" />
                  <span className="hidden sm:inline">Deposit</span>
                </CommandButton>
                <button onClick={() => setShowSettingsModal(true)}
                  className="p-2 border border-[hsl(var(--border))] hover:border-[hsla(148,76%,42%,0.4)] hover:bg-[hsl(var(--bg-surface))] transition-all" 
                  title="Vault Settings">
                  <Settings className="w-4 h-4 text-[hsl(var(--phosphor-dim))]" />
                </button>
              </>
            )}
            {noVault && (
              <>
                <FiatRampModal />
                <CommandButton variant="primary" onClick={() => setShowCreateModal(true)}>
                  <Plus className="w-3.5 h-3.5" /> Create Vault
                </CommandButton>
              </>
            )}
          </div>
        </div>

        {/* Telegram Bot Banner */}
        {selectedVault && (
          <motion.div
            initial={{ opacity: 0, y: 10 }}
            animate={{ opacity: 1, y: 0 }}
            className="mb-5 border border-[hsla(258,89%,66%,0.22)] bg-[hsla(258,89%,66%,0.03)] relative overflow-hidden"
          >
            <div className="absolute top-0 left-0 right-0 h-px bg-gradient-to-r from-transparent via-[hsl(var(--accent-purple))] to-transparent opacity-55" />
            <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-3 px-4 py-3">
              <div className="flex items-start gap-3">
                <div className="w-8 h-8 border border-[hsla(258,89%,66%,0.30)] bg-[hsla(258,89%,66%,0.06)] flex items-center justify-center shrink-0 mt-0.5">
                  <Activity className="w-3.5 h-3.5 text-[hsl(var(--accent-purple))]" />
                </div>
                <div>
                  <div className="flex items-center gap-2 mb-0.5">
                    <span className="font-terminal text-[9px] uppercase tracking-[0.22em] text-[hsl(var(--accent-purple))] opacity-80">[NOTIFY] telegram_alerts</span>
                    <span className="w-1.5 h-1.5 rounded-full bg-[hsl(var(--accent-purple))] animate-pulse shrink-0"
                      style={{ boxShadow: "0 0 6px hsl(var(--accent-purple))" }} />
                  </div>
                  <p className="text-[11px] text-[hsl(var(--muted-foreground))] font-terminal leading-[1.7]">
                    Rebalancing events, circuit breaker triggers, and daily summaries.
                  </p>
                </div>
              </div>
              <div className="flex items-center gap-2 shrink-0">
                <span className="font-terminal text-[9px] text-[hsl(var(--phosphor-dim))] opacity-45 uppercase tracking-widest hidden sm:block">cmd</span>
                <code className="bg-[hsl(var(--bg-surface))] border border-[hsla(258,89%,66%,0.22)] px-3 py-1.5 text-[11px] font-terminal text-[hsl(var(--accent-purple))] cursor-auto select-all whitespace-nowrap">
                  /link {shortAddress(selectedVault.pubkey, 4)}...
                </code>
              </div>
            </div>
          </motion.div>
        )}

        {/* AI Reasoning Banner */}
        {selectedVault && latestReasoning && (
          <motion.div 
            initial={{ opacity: 0, y: 10 }}
            animate={{ opacity: 1, y: 0 }}
            className="mb-5 panel p-4 border-l-2 border-l-[hsl(var(--phosphor))]"
          >
            <div className="flex items-start gap-3">
              <Brain className="w-4 h-4 text-[hsl(var(--phosphor))] shrink-0 mt-0.5" />
              <div>
                <p className="font-terminal text-[hsl(var(--phosphor-dim))] text-[10px] uppercase tracking-widest mb-1">
                  Latest AI Reasoning
                </p>
                <p className="text-sm text-[hsl(var(--muted-foreground))] mt-1 leading-relaxed italic font-terminal">
                  &quot;{latestReasoning}&quot;
                </p>
              </div>
            </div>
          </motion.div>
        )}

        {fetchError && (
          <motion.div 
            initial={{ opacity: 0, y: 10 }}
            animate={{ opacity: 1, y: 0 }}
            className="mb-5 panel border-[hsla(4,75%,57%,0.4)] p-4"
          >
            <div className="flex items-start gap-3">
              <AlertCircle className="w-4 h-4 text-[hsl(var(--accent-red))] shrink-0 mt-0.5" />
              <div>
                <p className="font-terminal text-[hsl(var(--accent-red))] text-xs uppercase tracking-widest">[✗] Failed to load vault data</p>
                <p className="text-xs text-[hsl(var(--muted-foreground))] mt-0.5">
                  {fetchError}
                </p>
              </div>
            </div>
          </motion.div>
        )}

        {noVault ? (
          /* Onboarding: No Vault */
          <motion.div
            initial={{ opacity: 0, y: 14 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.45 }}
            className="panel relative"
          >
            <span className="bracket-tl" /><span className="bracket-tr" />
            <span className="bracket-bl" /><span className="bracket-br" />

            {/* Chrome header */}
            <div className="terminal-chrome">
              <div className="terminal-chrome-dots">
                <span style={{ background: "hsla(4,78%,60%,0.5)" }} />
                <span style={{ background: "hsla(45,90%,55%,0.5)" }} />
                <span style={{ background: "hsla(148,80%,52%,0.5)" }} />
              </div>
              <span className="flex-1 h-px bg-[hsla(148,80%,52%,0.08)]" />
              <div className="flex items-center gap-2">
                <span className="status-dot" />
                <span className="font-terminal text-[9px] uppercase tracking-[0.24em] text-[hsl(var(--phosphor-dim))]">vault // no instance found</span>
              </div>
            </div>

            <div className="p-8 sm:p-14">
              <div className="max-w-lg mx-auto">

                {/* Icon + headline */}
                <div className="flex items-start gap-5 mb-8">
                  <div className="w-14 h-14 border border-[hsla(148,80%,52%,0.25)] bg-[hsla(148,80%,52%,0.05)] flex items-center justify-center shrink-0">
                    <motion.span
                      className="font-terminal text-2xl text-[hsl(var(--phosphor-dim))] opacity-60"
                      animate={{ opacity: [0.4, 0.9, 0.4] }}
                      transition={{ duration: 3, repeat: Infinity }}
                    >
                      ( ´• ω •`)
                    </motion.span>
                  </div>
                  <div>
                    <div className="section-label mb-2">vault not initialized</div>
                    <h2 className="font-display text-xl font-bold tracking-[-0.025em] text-[hsl(var(--foreground))]">
                      Initialize Your Vault
                    </h2>
                    <p className="font-terminal text-[11px] text-[hsl(var(--muted-foreground))] leading-[1.85] mt-2">
                      Deploy an on-chain vault to begin AI-managed allocation
                      across Marinade, marginfi, and Jupiter.
                    </p>
                  </div>
                </div>

                {/* Steps */}
                <div className="border border-[hsl(var(--border))] mb-8">
                  <div className="border-b border-[hsl(var(--border))] px-4 py-2.5">
                    <span className="font-terminal text-[9px] uppercase tracking-[0.22em] text-[hsl(var(--phosphor-dim))] opacity-60">
                      $ ./kaovault --help
                    </span>
                  </div>
                  <div className="p-4 space-y-2.5">
                    {[
                      ["01", "Deposit SOL and set your risk profile",            "text-[hsl(var(--phosphor))]"],
                      ["02", "AI analyzes markets every 15 min via Pyth + ML",   "text-[hsl(var(--phosphor))]"],
                      ["03", "Decisions hashed on Solana before execution",      "text-[hsl(var(--phosphor))]"],
                      ["04", "Capital allocated across Marinade/marginfi/Jupiter","text-[hsl(var(--phosphor))]"],
                      ["05", "Circuit breakers protect against drawdowns",        "text-[hsl(var(--amber))]"],
                    ].map(([n, text, c]) => (
                      <div key={n} className="flex items-baseline gap-3">
                        <span className={`font-terminal text-[9px] tracking-[0.18em] opacity-60 shrink-0 ${c}`}>[{n}]</span>
                        <span className="font-terminal text-[11px] text-[hsl(var(--muted-foreground))]">{text}</span>
                      </div>
                    ))}
                  </div>
                </div>

                <div className="flex flex-wrap items-center gap-4">
                  <FiatRampModal />
                  <CommandButton variant="primary" onClick={() => setShowCreateModal(true)}>
                    <Plus className="w-3.5 h-3.5" /> Initialize Vault
                  </CommandButton>
                </div>
              </div>
            </div>
          </motion.div>
        ) : selectedVault ? (
          <>
            {/* Status Alerts */}
            {selectedVault.is_circuit_broken && (
              <motion.div 
                initial={{ opacity: 0, y: 10 }}
                animate={{ opacity: 1, y: 0 }}
                className="mb-5 panel border-[hsla(4,75%,57%,0.4)] p-4"
              >
                <div className="flex items-start gap-3">
                  <AlertTriangle className="w-4 h-4 text-[hsl(var(--accent-red))] shrink-0 mt-0.5" />
                  <div>
                    <p className="font-terminal text-[hsl(var(--accent-red))] text-xs uppercase tracking-widest">[!!!] Circuit Breaker Active</p>
                    <p className="text-xs text-[hsl(var(--muted-foreground))] mt-0.5">
                      Drawdown threshold reached. AI trading halted. Funds safe — withdraw anytime. (╯°□°）╯︵ ┻━┻
                    </p>
                  </div>
                </div>
              </motion.div>
            )}

            {selectedVault.safe_mode && !selectedVault.is_circuit_broken && (
              <motion.div 
                initial={{ opacity: 0, y: 10 }}
                animate={{ opacity: 1, y: 0 }}
                className="mb-5 panel border-[hsla(45,90%,55%,0.3)] p-4"
              >
                <div className="flex items-start gap-3">
                  <Shield className="w-4 h-4 text-[hsl(var(--accent-yellow))] shrink-0 mt-0.5" />
                  <div>
                    <p className="font-terminal text-[hsl(var(--accent-yellow))] text-xs uppercase tracking-widest">[!] Safe Mode Active</p>
                    <p className="text-xs text-[hsl(var(--muted-foreground))] mt-0.5">
                      High volatility detected. Funds moved to staking until conditions improve. (ಠ_ಠ)
                    </p>
                  </div>
                </div>
              </motion.div>
            )}

            {/* Stat Cards */}
            <div className="mb-2.5 flex items-center gap-3">
              <span className="font-terminal text-[9px] uppercase tracking-[0.26em] text-[hsl(var(--phosphor))]" style={{ textShadow: "0 0 8px hsla(148,100%,66%,0.50)" }}>[ metrics ]</span>
              <span className="flex-1 h-px" style={{ background: "linear-gradient(90deg, hsla(148,100%,66%,0.22), transparent)" }} />
            </div>
            <div className="grid grid-cols-2 lg:grid-cols-5 gap-3 sm:gap-4 mb-6">
              {/* Vault Value */}
              <div className="panel p-4 group">
                <span className="bracket-tl" /><span className="bracket-tr" />
                <span className="bracket-bl" /><span className="bracket-br" />
                <div className="flex items-center gap-2 mb-3">
                  <Wallet className="w-3.5 h-3.5 text-[hsl(var(--phosphor-dim))]" />
                  <span className="font-terminal text-[8px] uppercase tracking-[0.22em] text-[hsl(var(--phosphor-dim))] opacity-55">vault value</span>
                </div>
                <p className="text-lg sm:text-xl font-bold tabular-nums text-[hsl(var(--phosphor))] leading-none mb-1"
                  style={{ textShadow: "0 0 14px hsla(148,100%,66%,0.65), 0 0 28px hsla(148,100%,66%,0.25)" }}>
                  {fmtValue(selectedVault.current_value)}
                </p>
                <p className="font-terminal text-[9px] text-[hsl(var(--muted-foreground))] opacity-75">
                  deposited: {fmtValue(selectedVault.deposited_amount)}
                </p>
              </div>

              {/* P&L */}
              <div className="panel p-4 group">
                <span className="bracket-tl" /><span className="bracket-tr" />
                <span className="bracket-bl" /><span className="bracket-br" />
                <div className="flex items-center gap-2 mb-3">
                  <TrendingUp className="w-3.5 h-3.5 text-[hsl(var(--phosphor-dim))]" />
                  <span className="font-terminal text-[8px] uppercase tracking-[0.22em] text-[hsl(var(--phosphor-dim))] opacity-55">p&amp;l</span>
                </div>
                <p className={`text-lg sm:text-xl font-bold tabular-nums leading-none mb-1 ${
                  isProfit ? "text-[hsl(var(--phosphor))]" : "text-[hsl(var(--accent-red))]"
                }`}>
                  {isProfit ? "+" : ""}{fmtValue(Math.abs(pnlLamports))}
                </p>
                <p className={`font-terminal text-[9px] ${
                  isProfit ? "text-[hsl(var(--phosphor-dim))] opacity-70" : "text-[hsl(var(--accent-red))] opacity-70"
                }`}>
                  {isProfit ? "+" : ""}{pnlPercent.toFixed(2)}%
                </p>
              </div>

              {/* APY */}
              <div className="panel p-4 group">
                <span className="bracket-tl" /><span className="bracket-tr" />
                <span className="bracket-bl" /><span className="bracket-br" />
                <div className="flex items-center gap-2 mb-3">
                  <BarChart3 className="w-3.5 h-3.5 text-[hsl(var(--phosphor-dim))]" />
                  <span className="font-terminal text-[8px] uppercase tracking-[0.22em] text-[hsl(var(--phosphor-dim))] opacity-55">apy</span>
                </div>
                <p className="text-lg sm:text-xl font-bold tabular-nums text-[hsl(var(--phosphor))] leading-none mb-1"
                  style={{ textShadow: "0 0 14px hsla(148,100%,66%,0.65), 0 0 28px hsla(148,100%,66%,0.25)" }}>
                  {selectedVault.apy ? `${selectedVault.apy.apy_7d.toFixed(1)}%` : "—"}
                </p>
                <p className="font-terminal text-[9px] text-[hsl(var(--muted-foreground))] opacity-75">
                  30d: {selectedVault.apy ? `${selectedVault.apy.apy_30d.toFixed(1)}%` : "—"}
                </p>
              </div>

              {/* Decisions */}
              <div className="panel p-4 group">
                <span className="bracket-tl" /><span className="bracket-tr" />
                <span className="bracket-bl" /><span className="bracket-br" />
                <div className="flex items-center gap-2 mb-3">
                  <Cpu className="w-3.5 h-3.5 text-[hsl(var(--phosphor-dim))]" />
                  <span className="font-terminal text-[8px] uppercase tracking-[0.22em] text-[hsl(var(--phosphor-dim))] opacity-55">decisions</span>
                </div>
                <p className="text-lg sm:text-xl font-bold tabular-nums text-[hsl(var(--foreground))] leading-none mb-1">
                  {selectedVault.total_decisions}
                </p>
                <p className="font-terminal text-[9px] text-[hsl(var(--muted-foreground))] opacity-60">
                  {decisions.filter(d => d.on_chain_executed).length} on-chain
                </p>
              </div>

              {/* Risk Profile */}
              <div className="panel p-4 group col-span-2 lg:col-span-1">
                <span className="bracket-tl" /><span className="bracket-tr" />
                <span className="bracket-bl" /><span className="bracket-br" />
                <div className="flex items-center gap-2 mb-3">
                  <Shield className="w-3.5 h-3.5 text-[hsl(var(--phosphor-dim))]" />
                  <span className="font-terminal text-[8px] uppercase tracking-[0.22em] text-[hsl(var(--phosphor-dim))] opacity-55">risk profile</span>
                </div>
                <p className="text-lg sm:text-xl font-bold tabular-nums text-[hsl(var(--foreground))] leading-none mb-1">
                  {parseRiskProfile(selectedVault.risk_profile)}
                </p>
                <p className="font-terminal text-[9px] text-[hsl(var(--muted-foreground))] opacity-60">
                  {(selectedVault.drawdown_threshold_bps / 100).toFixed(0)}% max drawdown
                </p>
              </div>
            </div>

            {/* Tab Navigation */}
            <div className="flex gap-0 mb-6 border border-[hsla(148,100%,60%,0.14)] w-fit overflow-x-auto bg-[hsl(var(--bg-deep))]">
              {([
                { id: "overview",  label: "overview",  icon: Terminal  },
                { id: "decisions", label: "decisions", icon: Cpu       },
                { id: "analytics",label: "analytics", icon: BarChart3  },
                { id: "rwa",       label: "rwa",       icon: Globe      },
              ] as const).map(({ id, label, icon: Icon }) => (
                <button key={id} onClick={() => setActiveTab(id as any)}
                  className={`relative flex items-center gap-1.5 px-5 py-2.5 text-[10px] font-terminal uppercase tracking-[0.18em] transition-all whitespace-nowrap border-r border-[hsl(var(--border))] last:border-r-0 ${
                    activeTab === id
                      ? "bg-[hsla(148,80%,52%,0.07)] text-[hsl(var(--phosphor))]"
                      : "text-[hsl(var(--muted-foreground))] hover:text-[hsl(var(--phosphor-bright))] hover:bg-[hsla(148,80%,52%,0.04)]"
                  }`}
                >
                  <Icon className="w-3 h-3" />
                  {label}
                  {activeTab === id && (
                    <span className="absolute bottom-0 left-0 right-0 h-[2px] bg-[hsl(var(--phosphor))]"
                      style={{ boxShadow: "0 0 8px hsl(var(--phosphor))" }} />
                  )}
                </button>
              ))}
            </div>

            {/* Overview Tab */}
            {activeTab === "overview" && (
              <div className="grid lg:grid-cols-2 gap-5">
                <TerminalCard title="allocation" icon={<BarChart3 className="w-4 h-4" />}>
                  <p className="text-xs text-[hsl(var(--muted-foreground))] mb-4 font-terminal">$ ai get-allocation --latest</p>
                  <AllocationPie
                    staking={selectedVault.staking_allocation_bps}
                    lending={selectedVault.lending_allocation_bps}
                    trading={selectedVault.trading_allocation_bps}
                    safeMode={selectedVault.safe_mode}
                  />
                  <div className="grid grid-cols-3 gap-2 sm:gap-3 mt-4">
                    {[
                      { label: "Staking", bps: selectedVault.staking_allocation_bps, color: "#00ff41", desc: "Marinade" },
                      { label: "Lending", bps: selectedVault.lending_allocation_bps, color: "#9945ff", desc: "marginfi" },
                      { label: "Trading", bps: selectedVault.trading_allocation_bps, color: "#f97316", desc: "Jupiter" },
                    ].map(({ label, bps, color, desc }) => (
                      <div key={label} className="text-center bg-[hsl(var(--bg-surface))] border border-[hsl(var(--border))] p-2 sm:p-3">
                        <div className="text-base sm:text-lg font-bold tabular-nums font-terminal" style={{ color }}>{bpsToPercent(bps)}</div>
                        <div className="text-xs text-[hsl(var(--muted-foreground))]">{label}</div>
                        <div className="text-[10px] text-[hsl(var(--phosphor-dim))] opacity-60">{desc}</div>
                      </div>
                    ))}
                  </div>
                </TerminalCard>

                <TerminalCard title="performance" icon={<TrendingUp className="w-4 h-4" />}>
                  <div className="flex items-center justify-between mb-4">
                    <p className="text-xs text-[hsl(var(--muted-foreground))]">$ vault get-history</p>
                    {selectedVault.pubkey && (
                      <a href={explorerUrl(selectedVault.pubkey, "account")} target="_blank" rel="noopener noreferrer"
                        className="text-xs text-[hsl(var(--accent-purple))] hover:text-[hsl(var(--phosphor))] flex items-center gap-1 transition-colors font-terminal">
                        Explorer <ExternalLink className="w-3 h-3" />
                      </a>
                    )}
                  </div>
                  <PerformanceChart snapshots={snapshots} />
                  <div className="mt-4 pt-4 border-t border-[hsl(var(--border))] grid grid-cols-2 gap-4 text-sm">
                    <div>
                      <p className="text-xs text-[hsl(var(--muted-foreground))]">Peak Value</p>
                      <p className="font-semibold tabular-nums font-terminal">{fmtValue(selectedVault.peak_value)}</p>
                    </div>
                    <div>
                      <p className="text-xs text-[hsl(var(--muted-foreground))]">Max Drawdown</p>
                      <p className="font-semibold font-terminal">{(selectedVault.drawdown_threshold_bps / 100).toFixed(0)}%</p>
                    </div>
                  </div>
                </TerminalCard>
              </div>
            )}

            {/* Decisions Tab */}
            {activeTab === "decisions" && (
              <TerminalCard title="decision_log" icon={<Cpu className="w-4 h-4" />}>
                <div className="flex items-center justify-between mb-6">
                  <div>
                    <p className="text-xs text-[hsl(var(--muted-foreground))]">$ ai get-decisions --all</p>
                    <p className="text-xs text-[hsl(var(--phosphor-dim))] mt-0.5 font-terminal opacity-70">
                      Every decision hash recorded on-chain before execution
                    </p>
                  </div>
                  <span className="text-xs text-[hsl(var(--muted-foreground))] font-terminal">{decisions.length} records</span>
                </div>
                <DecisionTable decisions={decisions} />
              </TerminalCard>
            )}

            {/* Analytics Tab */}
            {activeTab === "analytics" && (
              <div className="space-y-5">
                <TerminalCard title="yield_analysis" icon={<BarChart3 className="w-4 h-4" />}>
                  <p className="text-xs text-[hsl(var(--muted-foreground))] mb-4 font-terminal">$ analytics yield --full</p>
                  <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
                    {[
                      { label: "7-Day APY", value: selectedVault.apy?.apy_7d?.toFixed(1) || "0.0", color: "text-[hsl(var(--phosphor))]" },
                      { label: "30-Day APY", value: selectedVault.apy?.apy_30d?.toFixed(1) || "0.0", color: "text-[hsl(var(--accent-purple))]" },
                      { label: "All-Time APY", value: selectedVault.apy?.apy_all_time?.toFixed(1) || "0.0", color: "text-[hsl(var(--accent-orange))]" },
                      { label: "Total Return", value: selectedVault.apy?.total_return_pct?.toFixed(2) || "0.00", color: "" },
                    ].map(({ label, value, color }) => (
                      <div key={label} className="bg-[hsl(var(--bg-surface))] border border-[hsl(var(--border))] p-4 text-center">
                        <p className="text-xs text-[hsl(var(--muted-foreground))] mb-1">{label}</p>
                        <p className={`text-2xl font-bold tabular-nums font-terminal ${color}`}>{value}%</p>
                      </div>
                    ))}
                  </div>
                </TerminalCard>

                <div className="grid sm:grid-cols-3 gap-3">
                  {[
                    { name: "Marinade Staking", bps: selectedVault.staking_allocation_bps, color: "#00ff41", desc: "Liquid staking via mSOL" },
                    { name: "marginfi Lending", bps: selectedVault.lending_allocation_bps, color: "#9945ff", desc: "Best-rate SOL lending" },
                    { name: "Jupiter Trading", bps: selectedVault.trading_allocation_bps, color: "#f97316", desc: "AI-directed swaps" },
                  ].map(({ name, bps, color, desc }) => (
                    <TerminalCard key={name} title={name.toLowerCase().replace(" ", "_")}>
                      <div className="flex items-center gap-2 mb-3">
                        <span className="text-xs text-[hsl(var(--muted-foreground))]">{desc}</span>
                      </div>
                      <p className="text-2xl font-bold tabular-nums font-terminal" style={{ color }}>
                        {bpsToPercent(bps)}
                      </p>
                      <div className="mt-3 h-1 bg-[hsl(var(--bg-surface))] overflow-hidden">
                        <div className="h-full transition-all" style={{ width: `${bps / 100}%`, background: color }} />
                      </div>
                    </TerminalCard>
                  ))}
                </div>

                <BenchmarkComparison vaultApy={selectedVault.apy?.apy_30d ?? 0} />
              </div>
            )}

            {/* RWA Tab */}
            {activeTab === "rwa" && (
              <div className="animate-fade-up">
                <RWADashboard />
              </div>
            )}
          </>
        ) : null}
      </div>

      {showCreateModal && (
        <CreateVaultModal onClose={() => setShowCreateModal(false)} onSuccess={() => { fetchData(); setShowCreateModal(false); }} />
      )}
      {showDepositModal && selectedVault && (
        <DepositModal 
          vaultPubkey={selectedVault.pubkey}
          onClose={() => setShowDepositModal(false)} 
          onSuccess={() => { fetchData(); setShowDepositModal(false); }} 
        />
      )}
      {showWithdrawModal && selectedVault && (
        <WithdrawModal 
          vaultPubkey={selectedVault.pubkey}
          currentValue={selectedVault.current_value} 
          onClose={() => setShowWithdrawModal(false)} 
          onSuccess={() => { fetchData(); setShowWithdrawModal(false); }} 
        />
      )}
      {showSettingsModal && selectedVault && (
        <VaultSettingsModal
          vaultPubkey={selectedVault.pubkey}
          currentProfile={selectedVault.risk_profile}
          currentDrawdownBps={selectedVault.drawdown_threshold_bps}
          isCircuitBroken={selectedVault.is_circuit_broken}
          autoCompound={selectedVault.auto_compound}
          onClose={() => setShowSettingsModal(false)}
          onSuccess={() => { fetchData(); setShowSettingsModal(false); }}
        />
      )}
    </div>
  );
}
