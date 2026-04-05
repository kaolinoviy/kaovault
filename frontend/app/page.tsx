"use client";

import Link from "next/link";
import { useWallet } from "@solana/wallet-adapter-react";
import { WalletMultiButton } from "@solana/wallet-adapter-react-ui";
import {
  Shield, Brain, Zap, Lock, TrendingUp, Eye, ArrowRight,
  Building2, Wallet, BarChart3, Globe, Clock, CheckCircle2,
  Sparkles, DollarSign
} from "lucide-react";
import { PROGRAM_ID, SOLANA_CLUSTER, getNetworkLabel } from "@/lib/constants";
import { explorerUrl } from "@/lib/solana";

const features = [
  { icon: Eye, title: "On-chain Decision Receipts", desc: "Every AI decision is hashed and recorded on Solana before execution. Fully auditable.", color: "#14f195" },
  { icon: Shield, title: "Confidence-Gated Execution", desc: "If confidence drops or volatility spikes, funds automatically move to safe staking.", color: "#9945ff" },
  { icon: Lock, title: "On-chain Circuit Breakers", desc: "Hardcoded in Rust: if drawdown exceeds your threshold, the AI is blocked.", color: "#f97316" },
  { icon: Brain, title: "MPT Portfolio Optimisation", desc: "Modern Portfolio Theory plus ML signals across staking, lending, and trading.", color: "#14f195" },
  { icon: TrendingUp, title: "Multi-strategy Allocation", desc: "Marinade staking, marginfi lending, Jupiter trading managed as a unified portfolio.", color: "#9945ff" },
  { icon: Zap, title: "Auto-compound & Fee Structure", desc: "Yield is auto-compounded. 10% performance fee only on realized profit.", color: "#f97316" },
];

const useCases = [
  {
    icon: Wallet,
    title: "Personal Yield Optimizer",
    desc: "Automate your SOL yield strategy. The AI balances risk and return based on your preference — conservative staking to aggressive trading.",
    stat: "24/7 autonomous",
    color: "#14f195",
  },
  {
    icon: Building2,
    title: "Treasury Management",
    desc: "For DAOs and projects holding SOL reserves. AI maximizes treasury yield while maintaining drawdown limits for governance compliance.",
    stat: "Export reports to CSV",
    color: "#9945ff",
  },
  {
    icon: BarChart3,
    title: "Institutional-Grade Analytics",
    desc: "Trailing 7d/30d APY, USD denomination, Pyth oracle-verified pricing, and complete on-chain audit trail for compliance.",
    stat: "Full transparency",
    color: "#f97316",
  },
];

export default function Home() {
  const { connected } = useWallet();
  return (
    <div className="min-h-screen bg-background">
      <nav className="border-b border-border sticky top-0 bg-background/80 backdrop-blur-xl z-50">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 h-16 flex items-center justify-between">
          <div className="flex items-center gap-2">
            <div className="w-8 h-8 rounded-lg bg-gradient-to-br from-[#9945ff] to-[#14f195] flex items-center justify-center">
              <Zap className="w-4 h-4 text-white" />
            </div>
            <span className="font-bold text-lg">KaoVault</span>
            <span className="text-xs text-muted-foreground bg-accent px-2 py-0.5 rounded-full hidden sm:inline">{SOLANA_CLUSTER}</span>
          </div>
          <div className="flex items-center gap-2 sm:gap-4">
            <Link href="/activity" className="text-sm text-muted-foreground hover:text-foreground transition-colors font-medium hidden sm:block">
              Activity
            </Link>
            <WalletMultiButton />
          </div>
        </div>
      </nav>

      {/* Hero */}
      <section className="max-w-7xl mx-auto px-4 sm:px-6 pt-16 sm:pt-24 pb-16 sm:pb-20 text-center">
        <div className="inline-flex items-center gap-2 text-xs bg-[#14f195]/10 text-[#14f195] border border-[#14f195]/20 rounded-full px-4 py-1.5 mb-8">
          <span className="w-1.5 h-1.5 rounded-full bg-[#14f195] animate-pulse" />
          Live on {getNetworkLabel(SOLANA_CLUSTER)}
        </div>
        <h1 className="text-4xl sm:text-5xl lg:text-6xl font-bold tracking-tight mb-6 max-w-3xl mx-auto leading-[1.1]">
          Autonomous AI manages your{" "}
          <span className="bg-gradient-to-r from-[#9945ff] to-[#14f195] bg-clip-text text-transparent">DeFi portfolio</span>
        </h1>
        <p className="text-lg sm:text-xl text-muted-foreground max-w-2xl mx-auto mb-10">
          Deposit SOL. The AI agent analyses markets every 15 minutes, optimises allocation across DeFi protocols, and executes on-chain — transparently.
        </p>
        <div className="flex flex-col sm:flex-row items-center justify-center gap-3 sm:gap-4">
          {connected ? (
            <Link href="/dashboard" className="inline-flex items-center gap-2 px-8 py-3.5 rounded-xl font-semibold bg-gradient-to-r from-[#9945ff] to-[#14f195] text-black hover:opacity-90 transition-opacity">
              Open Dashboard <ArrowRight className="w-4 h-4" />
            </Link>
          ) : (
            <WalletMultiButton />
          )}
          <a href={explorerUrl(PROGRAM_ID, "account")} target="_blank" rel="noopener noreferrer" className="inline-flex items-center gap-2 px-8 py-3.5 rounded-xl font-semibold border border-border hover:bg-accent transition-colors text-sm">
            <Eye className="w-4 h-4" /> View on Explorer
          </a>
        </div>
      </section>

      {/* Pipeline */}
      <section className="border-y border-border bg-card/30 py-8 sm:py-10 overflow-x-auto">
        <div className="max-w-5xl mx-auto px-4 sm:px-6">
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-4 text-center text-sm min-w-[400px]">
            {[
              {label:"Pyth Oracle",sub:"Real-time prices"},
              {label:"AI Engine",sub:"MPT + ML + LLM"},
              {label:"Decision Hash",sub:"Recorded on Solana"},
              {label:"DeFi Execution",sub:"Jupiter · Marinade · marginfi"}
            ].map(({label,sub},i) => (
              <div key={i} className="relative">
                <div className="font-semibold">{label}</div>
                <div className="text-xs text-muted-foreground mt-0.5">{sub}</div>
                {i < 3 && <div className="absolute right-0 top-1/2 -translate-y-1/2 -translate-x-1/2 text-[#9945ff] hidden sm:block">→</div>}
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* Features */}
      <section className="max-w-7xl mx-auto px-4 sm:px-6 py-16 sm:py-24">
        <h2 className="text-3xl font-bold text-center mb-4">How It Works</h2>
        <p className="text-muted-foreground text-center mb-10 sm:mb-14 max-w-xl mx-auto">
          Not another AI-gives-recommendations product. The agent controls the vault directly with every action verifiable on-chain.
        </p>
        <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-4 sm:gap-6">
          {features.map(({ icon: Icon, title, desc, color }) => (
            <div key={title} className="bg-card border border-border rounded-2xl p-5 sm:p-6 hover:border-[#9945ff]/50 transition-all hover:-translate-y-0.5 duration-200">
              <div className="w-10 h-10 rounded-xl flex items-center justify-center mb-4" style={{background: color + "20"}}>
                <Icon className="w-5 h-5" style={{color}} />
              </div>
              <h3 className="font-semibold mb-2">{title}</h3>
              <p className="text-sm text-muted-foreground leading-relaxed">{desc}</p>
            </div>
          ))}
        </div>
      </section>

      {/* Real-World Use Cases (TZ п.7: Реальные сценарии) */}
      <section className="bg-card/30 border-y border-border py-16 sm:py-24">
        <div className="max-w-7xl mx-auto px-4 sm:px-6">
          <div className="text-center mb-10 sm:mb-14">
            <div className="inline-flex items-center gap-2 text-xs bg-[#9945ff]/10 text-[#9945ff] border border-[#9945ff]/20 rounded-full px-4 py-1.5 mb-4">
              <Globe className="w-3 h-3" />
              Real-World Applications
            </div>
            <h2 className="text-3xl font-bold mb-4">Built for Real Finance</h2>
            <p className="text-muted-foreground max-w-xl mx-auto">
              From personal portfolios to business treasury — AI-powered yield optimization
              applicable to real-world financial use cases.
            </p>
          </div>
          <div className="grid lg:grid-cols-3 gap-4 sm:gap-6">
            {useCases.map(({ icon: Icon, title, desc, stat, color }) => (
              <div key={title}
                className="bg-background border border-border rounded-2xl p-6 sm:p-8 hover:border-[#9945ff]/40 transition-all group">
                <div className="w-12 h-12 rounded-xl flex items-center justify-center mb-5 transition-transform group-hover:scale-110 duration-200"
                  style={{background: color + "15"}}>
                  <Icon className="w-6 h-6" style={{color}} />
                </div>
                <h3 className="text-lg font-semibold mb-3">{title}</h3>
                <p className="text-sm text-muted-foreground leading-relaxed mb-4">{desc}</p>
                <div className="flex items-center gap-2 text-xs font-medium" style={{color}}>
                  <CheckCircle2 className="w-3.5 h-3.5" />
                  {stat}
                </div>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* Comparison with traditional finance (TZ п.7: Применимость в экономике) */}
      <section className="max-w-7xl mx-auto px-4 sm:px-6 py-16 sm:py-24">
        <h2 className="text-3xl font-bold text-center mb-4">
          <span className="bg-gradient-to-r from-[#9945ff] to-[#14f195] bg-clip-text text-transparent">Better</span>
          {" "}than traditional alternatives
        </h2>
        <p className="text-muted-foreground text-center mb-10 max-w-xl mx-auto">
          AI-powered DeFi yield optimization vs manual portfolio management
        </p>
        <div className="max-w-2xl mx-auto">
          <div className="grid grid-cols-3 gap-4 text-sm border-b border-border pb-3 mb-4">
            <span className="text-muted-foreground font-medium">Feature</span>
            <span className="text-center font-semibold text-[#14f195]">KaoVault</span>
            <span className="text-center font-semibold text-muted-foreground">Manual DeFi</span>
          </div>
          {[
            { feature: "24/7 market monitoring", ours: true, theirs: false },
            { feature: "Automated rebalancing", ours: true, theirs: false },
            { feature: "On-chain audit trail", ours: true, theirs: false },
            { feature: "Circuit breaker protection", ours: true, theirs: false },
            { feature: "Multi-protocol yield", ours: true, theirs: "Manual" },
            { feature: "AI-explained decisions", ours: true, theirs: false },
            { feature: "Performance fee only", ours: "10% on profit", theirs: "Your time" },
          ].map(({ feature, ours, theirs }) => (
            <div key={feature} className="grid grid-cols-3 gap-4 text-sm py-2.5 border-b border-border/50">
              <span className="text-muted-foreground">{feature}</span>
              <span className="text-center">
                {typeof ours === "boolean" ? (
                  ours ? <CheckCircle2 className="w-4 h-4 text-[#14f195] mx-auto" /> : "—"
                ) : <span className="text-[#14f195] text-xs">{ours}</span>}
              </span>
              <span className="text-center">
                {typeof theirs === "boolean" ? (
                  theirs ? <CheckCircle2 className="w-4 h-4 text-[#14f195] mx-auto" /> : <span className="text-muted-foreground/50">—</span>
                ) : <span className="text-muted-foreground text-xs">{theirs}</span>}
              </span>
            </div>
          ))}
        </div>
      </section>

      {/* CTA */}
      <section className="max-w-7xl mx-auto px-4 sm:px-6 pb-16 sm:pb-24">
        <div className="bg-gradient-to-br from-[#9945ff]/20 to-[#14f195]/10 border border-[#9945ff]/30 rounded-3xl p-8 sm:p-12 text-center">
          <Sparkles className="w-8 h-8 text-[#9945ff] mx-auto mb-4" />
          <h2 className="text-2xl sm:text-3xl font-bold mb-4">Start Earning with AI</h2>
          <p className="text-muted-foreground mb-8 max-w-md mx-auto">
            Connect your wallet, deposit SOL, and let the AI optimize your yield autonomously.
          </p>
          {connected ? (
            <Link href="/dashboard" className="inline-flex items-center gap-2 px-8 py-3.5 rounded-xl font-semibold bg-gradient-to-r from-[#9945ff] to-[#14f195] text-black hover:opacity-90 transition-opacity">
              Go to Dashboard <ArrowRight className="w-4 h-4" />
            </Link>
          ) : (
            <WalletMultiButton />
          )}
        </div>
      </section>

      <footer className="border-t border-border py-8 text-center text-xs text-muted-foreground px-4">
        <div className="max-w-7xl mx-auto flex flex-col sm:flex-row items-center justify-between gap-2">
          <span>KaoVault · Built on {getNetworkLabel(SOLANA_CLUSTER)}</span>
          <span>Not financial advice · Use at your own risk · 10% performance fee on profits only</span>
        </div>
      </footer>
    </div>
  );
}
