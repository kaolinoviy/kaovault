"use client";

import Link from "next/link";
import { useWallet } from "@solana/wallet-adapter-react";
import { WalletMultiButton } from "@solana/wallet-adapter-react-ui";
import { motion, AnimatePresence, useMotionValue, useSpring } from "framer-motion";
import {
  Shield, Zap, TrendingUp,
  Lock, ArrowRight, Eye, ExternalLink,
  Brain, GitBranch, Activity, BarChart3, ChevronDown,
} from "lucide-react";
import { PROGRAM_ID, SOLANA_CLUSTER, getNetworkLabel } from "@/lib/constants";
import { explorerUrl } from "@/lib/solana";
import { CyberWindow } from "@/components/ui/CyberWindow";
import Navbar from "@/components/Navbar";
import { HeroFloatingNodes } from "@/components/ui/HeroFloatingNodes";
import { useState, useEffect, useRef } from "react";
import { useTranslation } from "@/components/providers/LanguageProvider";

/* ─── Boot sequence ───────────────────────────────────────── */
type BootLine = { text: string; dim?: boolean; green?: boolean; amber?: boolean; delay: number };

const BOOT_LINES: BootLine[] = [
  { text: "kaoVault OS  //  build 2.1.0-stable",               dim: true,   delay: 0    },
  { text: "  init: solana rpc connection...",                               delay: 120  },
  { text: "  cluster: " + SOLANA_CLUSTER + "  ──  [CONNECTED]", green: true, delay: 240  },
  { text: "  loading inference engine [HGB + MPT ensemble]...",            delay: 380  },
  { text: "  engine ready. parameters: 847K  [OK]",             green: true, delay: 520  },
  { text: "  verifying on-chain program id...",                            delay: 640  },
  { text: "  [✓] Cv9V...wQp3  ──  verified",                   green: true, delay: 760  },
  { text: "  protocol adapters:",                                          delay: 860  },
  { text: "    ├── marinade finance .......... [ONLINE]",       green: true, delay: 960  },
  { text: "    ├── marginfi lending ........... [ONLINE]",      green: true, delay: 1050 },
  { text: "    ├── jupiter aggregator ......... [ONLINE]",      green: true, delay: 1140 },
  { text: "    └── pyth oracle .................. [LIVE]",      green: true, delay: 1230 },
  { text: "  reasoning layer: claude-3-haiku   [WARM]",         amber: true, delay: 1340 },
  { text: "  circuit breakers: ARMED",                          amber: true, delay: 1430 },
  { text: "  ( ´• ω •`)  all systems nominal.",                 green: true, delay: 1560 },
  { text: "  ready.",                                           green: true, delay: 1680 },
];

/* ─── Live agent logs ─────────────────────────────────────── */
const DEMO_LOGS: Array<{ prefix: string; text: string; green?: boolean; amber?: boolean; ts: string }> = [
  { prefix: "SYS", ts: "14:23:01", text: "next rebalance cycle in 14:23"                                    },
  { prefix: "FED", ts: "14:23:04", text: "pyth: SOL/USD feed refreshed — no anomaly"                        },
  { prefix: "AI ", ts: "14:23:08", text: "( ⌠▬_▬ )  inference pass #1,847 — evaluating"                    },
  { prefix: "DAT", ts: "14:23:12", text: "marinade 7.18%  /  marginfi 6.84%  /  jupiter ~6.20%"             },
  { prefix: "AI ", ts: "14:23:15", text: "(｡•̀ᴗ-)  confidence 83%  →  rebalance triggered",  amber: true   },
  { prefix: "CHN", ts: "14:23:18", text: "decision hash 0x4a2f...e91c  →  committed on-chain", green: true  },
  { prefix: "CHN", ts: "14:23:19", text: "tx 3xKp...mN7q  →  submitted to Solana",            green: true  },
  { prefix: "CHN", ts: "14:23:21", text: "( ＾◕ワ◕)＾  confirmed. slot 301,887,204",          green: true  },
  { prefix: "SYS", ts: "14:23:21", text: "cycle complete. yield compounded. next in 15:00"                  },
];

/* ─── Protocol health data ────────────────────────────────── */
const PROTOCOLS = [
  { name: "Marinade",  label: "STAKING",  apy: "~7.2%",  status: "online", kaomoji: "( ´• ω •`)" },
  { name: "marginfi",  label: "LENDING",  apy: "~6.8%",  status: "online", kaomoji: "( ⌠▬_▬ )"  },
  { name: "Jupiter",   label: "ROUTING",  apy: "~$280M", status: "online", kaomoji: "ヽ(＾Д＾)ﾉ" },
  { name: "Pyth",      label: "ORACLE",   apy: "LIVE",   status: "live",   kaomoji: "(｡•̀ᴗ-)"   },
  { name: "Solana",    label: "NETWORK",  apy: getNetworkLabel(SOLANA_CLUSTER), status: "online", kaomoji: "( ͡° ͜ʖ ͡°)" },
];

export default function Home() {
  const { connected } = useWallet();
  const { t } = useTranslation();
  const [booted, setBooted]            = useState(false);
  const [visibleLines, setVisibleLines] = useState(0);
  const [progress, setProgress]        = useState(0);
  const [logIndex, setLogIndex]        = useState(0);
  const [typedBadge, setTypedBadge]    = useState("");
  const logTimerRef = useRef<NodeJS.Timeout | null>(null);

  /* ── Terminal card tilt (global mouse) ── */
  const rawTiltX = useMotionValue(0);
  const rawTiltY = useMotionValue(0);
  const tiltX    = useSpring(rawTiltX, { stiffness: 180, damping: 28 });
  const tiltY    = useSpring(rawTiltY, { stiffness: 180, damping: 28 });

  useEffect(() => {
    const handleMove = (e: MouseEvent) => {
      const px = e.clientX / window.innerWidth;
      const py = e.clientY / window.innerHeight;
      rawTiltY.set((px - 0.5) * 14);
      rawTiltX.set(-(py - 0.5) * 9);
    };
    window.addEventListener("mousemove", handleMove);
    return () => window.removeEventListener("mousemove", handleMove);
  }, [rawTiltX, rawTiltY]);

  /* ── Boot sequence timer ── */
  useEffect(() => {
    const timers: NodeJS.Timeout[] = [];
    BOOT_LINES.forEach((line, i) => {
      timers.push(setTimeout(() => {
        setVisibleLines(i + 1);
        setProgress(Math.round(((i + 1) / BOOT_LINES.length) * 100));
      }, line.delay));
    });
    timers.push(setTimeout(() => setBooted(true), 2400));
    return () => timers.forEach(clearTimeout);
  }, []);

  /* ── Demo log cycling ── */
  useEffect(() => {
    if (!booted) return;
    logTimerRef.current = setInterval(() => {
      setLogIndex((p) => (p + 1) % DEMO_LOGS.length);
    }, 2400);
    return () => { if (logTimerRef.current) clearInterval(logTimerRef.current); };
  }, [booted]);

  /* ── Hero badge typewriter ── */
  useEffect(() => {
    if (!booted) return;
    const full = t.hero.badge;
    let i = 0;
    const iv = setInterval(() => {
      i++;
      setTypedBadge(full.slice(0, i));
      if (i >= full.length) clearInterval(iv);
    }, 36);
    return () => clearInterval(iv);
  }, [booted, t.hero.badge]);

  /* ─── Boot screen ─────────────────────────────────────────── */
  if (!booted) {
    return (
      <div className="min-h-screen bg-[hsl(var(--bg-deep))] flex flex-col items-start justify-center px-8 sm:px-24 animate-crt-on">
        <div className="w-full max-w-2xl">
          {/* Brand */}
          <div className="mb-10 flex items-center gap-4">
            <div className="w-10 h-10 border border-[hsla(148,100%,60%,0.5)] bg-[hsla(148,100%,60%,0.06)] flex items-center justify-center"
              style={{ boxShadow: "0 0 28px hsla(148,100%,60%,0.28)" }}>
              <span className="font-terminal font-bold text-[hsl(var(--phosphor))] text-base"
                style={{ textShadow: "0 0 14px hsl(var(--phosphor))" }}>k</span>
            </div>
            <div>
              <div className="font-terminal text-[11px] font-bold tracking-[0.08em]">
                <span className="text-[hsl(var(--phosphor-dim))]">kao</span>
                <span className="text-[hsl(var(--phosphor))]"
                  style={{ textShadow: "0 0 14px hsl(var(--phosphor))" }}>VAULT</span>
              </div>
              <div className="font-terminal text-[9px] tracking-[0.28em] uppercase text-[hsl(var(--phosphor-dim))] opacity-45 mt-0.5">
                autonomous vault protocol
              </div>
            </div>
          </div>

          {/* Terminal lines */}
          <div className="space-y-[4px] mb-8 min-h-[220px]">
            <AnimatePresence>
              {BOOT_LINES.slice(0, visibleLines).map((line, idx) => (
                <motion.div
                  key={idx}
                  initial={{ opacity: 0, x: -6 }}
                  animate={{ opacity: 1, x: 0 }}
                  transition={{ duration: 0.09 }}
                  className={`font-terminal text-[12px] leading-relaxed ${
                    line.green ? "text-[hsl(var(--phosphor))]" :
                    line.amber ? "text-[hsl(var(--amber))]" :
                    line.dim   ? "text-[hsl(var(--phosphor-dim))] opacity-30" :
                                 "text-[hsl(var(--muted-foreground))]"
                  }`}
                >
                  {line.text || "\u00A0"}
                </motion.div>
              ))}
            </AnimatePresence>
            {visibleLines < BOOT_LINES.length && (
              <span className="inline-block w-[8px] h-[14px] bg-[hsl(var(--phosphor))] animate-blink ml-1 align-middle"
                style={{ boxShadow: "0 0 8px hsl(var(--phosphor))" }} />
            )}
          </div>

          {/* Progress bar */}
          <div className="space-y-2.5">
            <div className="flex justify-between items-center font-terminal text-[10px] uppercase tracking-[0.22em]">
              <span className="text-[hsl(var(--phosphor-dim))] opacity-50">initializing</span>
              <span className="text-[hsl(var(--phosphor))] tabular"
                style={{ textShadow: "0 0 10px hsl(var(--phosphor))" }}>
                {progress}%
              </span>
            </div>
            <div className="h-[2px] w-full bg-[hsla(148,100%,60%,0.07)] relative overflow-hidden">
              <motion.div
                className="absolute inset-y-0 left-0 bg-[hsl(var(--phosphor))]"
                animate={{ width: `${progress}%` }}
                transition={{ duration: 0.12, ease: "linear" }}
                style={{ boxShadow: "0 0 12px hsl(var(--phosphor)), 0 0 24px hsla(148,100%,60%,0.45)" }}
              />
            </div>
          </div>
        </div>
      </div>
    );
  }

  /* ─── Main page ───────────────────────────────────────────── */
  return (
    <motion.div
      initial={{ opacity: 0 }}
      animate={{ opacity: 1 }}
      transition={{ duration: 0.45 }}
      className="min-h-screen flex flex-col relative"
    >
      <Navbar />

      <main className="flex-1 relative z-10">

        {/* ═══ HERO ════════════════════════════════════════════ */}
        <section className="relative min-h-[92vh] px-4 sm:px-6 lg:px-8 pt-10 pb-20 overflow-x-hidden flex items-center">

          {/* Background glow — CSS animation (no JS loop) */}
          <div className="pointer-events-none absolute inset-0 z-0">
            <div
              className="hero-bloom absolute w-[1000px] h-[750px] rounded-full"
              style={{
                top: "50%", left: "30%",
                background: "radial-gradient(ellipse, hsla(148,100%,66%,0.09) 0%, transparent 70%)",
              }}
            />
          </div>

          {/* Floating hexagonal nodes */}
          <HeroFloatingNodes />

          {/* Ghost headline watermark */}
          <div className="pointer-events-none select-none absolute inset-0 flex items-center justify-center z-0 overflow-hidden">
            <span className="font-terminal font-bold opacity-[0.042] leading-none"
              style={{ fontSize: "clamp(10rem, 30vw, 26rem)", color: "hsl(var(--phosphor))", letterSpacing: "-0.08em",
                textShadow: "0 0 120px hsla(148,100%,66%,0.15)" }}>
              KV
            </span>
          </div>

          <div className="relative z-10 w-full max-w-7xl mx-auto">
            <div className="grid lg:grid-cols-[1.1fr_0.9fr] gap-10 xl:gap-16 items-center">

              {/* ── Left column: Headline + CTA ── */}
              <div className="flex flex-col items-start">

                {/* Status badge */}
                <motion.div
                  initial={{ opacity: 0, y: -12 }}
                  animate={{ opacity: 1, y: 0 }}
                  transition={{ duration: 0.42, delay: 0.06 }}
                  className="inline-flex items-center gap-2.5 mb-8 border border-[hsla(148,100%,66%,0.32)] px-4 py-2.5 bg-[hsla(148,100%,66%,0.06)]"
                  style={{ boxShadow: "0 0 24px hsla(148,100%,66%,0.08)" }}
                >
                  <span className="status-dot" />
                  <span className="font-terminal text-[10px] uppercase tracking-[0.26em] text-[hsl(var(--phosphor-dim))]"
                    style={{ textShadow: "0 0 8px hsla(148,100%,66%,0.35)" }}>
                    {typedBadge || "\u00a0"}
                    {typedBadge.length < t.hero.badge.length && (
                      <span className="inline-block w-[5px] h-[10px] bg-[hsl(var(--phosphor))] animate-blink align-middle ml-0.5"
                        style={{ boxShadow: "0 0 5px hsl(var(--phosphor))" }} />
                    )}
                  </span>
                </motion.div>

                {/* Main headline */}
                <motion.h1
                  initial={{ opacity: 0, y: 28 }}
                  animate={{ opacity: 1, y: 0 }}
                  transition={{ duration: 0.6, delay: 0.14, ease: [0.23, 1, 0.32, 1] }}
                  className="font-display font-bold leading-[1.0] tracking-[-0.045em] mb-7 pb-3"
                >
                  <span className="text-[hsl(var(--foreground))]" style={{ fontSize: "clamp(2.8rem, 5.8vw, 6rem)", display: "block" }}>{t.hero.h1}</span>
                  <span className="text-[hsl(var(--foreground))]" style={{ fontSize: "clamp(2.8rem, 5.8vw, 6rem)", display: "block", opacity: 0.65 }}>{t.hero.h2}</span>
                  <span className="phosphor-gradient" style={{ fontSize: "clamp(3.2rem, 6.8vw, 7.5rem)", display: "block", letterSpacing: "-0.05em", paddingBottom: "0.14em" }}>
                    {t.hero.h3}
                  </span>
                </motion.h1>

                {/* Sub text */}
                <motion.p
                  initial={{ opacity: 0 }}
                  animate={{ opacity: 1 }}
                  transition={{ duration: 0.5, delay: 0.32 }}
                  className="font-terminal leading-[1.88] max-w-[520px] mb-9"
                  style={{ fontSize: "13px", color: "hsl(var(--muted-foreground))" }}
                >
                  {t.hero.sub}
                </motion.p>

                {/* CTAs */}
                <motion.div
                  initial={{ opacity: 0, y: 10 }}
                  animate={{ opacity: 1, y: 0 }}
                  transition={{ duration: 0.4, delay: 0.46 }}
                  className="flex flex-wrap items-center gap-4 mb-12"
                >
                  {connected ? (
                    <Link href="/dashboard">
                      <button className="btn-primary-lg flex items-center gap-2.5">
                        <span>{t.hero.ctaOpen}</span>
                        <ArrowRight className="w-4 h-4" />
                      </button>
                    </Link>
                  ) : (
                    <WalletMultiButton />
                  )}
                  <a
                    href={explorerUrl(PROGRAM_ID, "account")}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="link-phosphor flex items-center gap-2 font-terminal text-[11px] uppercase tracking-widest py-3"
                  >
                    <ExternalLink className="w-3.5 h-3.5" />
                    {t.hero.ctaVerify}
                  </a>
                </motion.div>

                {/* Key metrics strip */}
                <motion.div
                  initial={{ opacity: 0 }}
                  animate={{ opacity: 1 }}
                  transition={{ delay: 0.64 }}
                  className="grid grid-cols-2 sm:grid-cols-4 gap-0 border border-[hsla(148,100%,60%,0.12)] w-full"
                >
                  {[
                    { k: t.hero.metrics.cycle,   v: t.hero.metrics.cycleVal,   hi: false },
                    { k: t.hero.metrics.fee,     v: t.hero.metrics.feeVal,     hi: false },
                    { k: t.hero.metrics.custody, v: t.hero.metrics.custodyVal, hi: false },
                    { k: t.hero.metrics.engine,  v: t.hero.metrics.engineVal,  hi: true  },
                  ].map(({ k, v, hi }, i) => (
                    <div key={k} className={`flex flex-col gap-1.5 px-5 py-4 ${i < 3 ? "border-r border-[hsla(148,100%,66%,0.12)]" : ""}`}>
                      <span className="font-terminal text-[9px] uppercase tracking-[0.22em] text-[hsl(var(--phosphor-dim))] opacity-70">{k}</span>
                      <span className={`font-terminal text-sm font-medium tabular ${hi ? "text-[hsl(var(--phosphor))]" : "text-[hsl(var(--foreground))]"}`}
                        style={hi ? { textShadow: "0 0 12px hsl(var(--phosphor)), 0 0 24px hsla(148,100%,66%,0.35)" } : {}}>
                        {v}
                      </span>
                    </div>
                  ))}
                </motion.div>

              </div>

              {/* ── Right column: Live Terminal ── */}
              <motion.div
                initial={{ opacity: 0, x: 28 }}
                animate={{ opacity: 1, x: 0 }}
                transition={{ duration: 0.65, delay: 0.28, ease: [0.23, 1, 0.32, 1] }}
                className="panel el-scanline hidden lg:block"
                style={{ rotateX: tiltX, rotateY: tiltY, transformPerspective: 1200 }}
              >
                <span className="bracket-tl" /><span className="bracket-tr" />
                <span className="bracket-bl" /><span className="bracket-br" />

                {/* Chrome bar */}
                <div className="terminal-chrome">
                  <div className="terminal-chrome-dots">
                    <span style={{ background: "hsla(4,78%,58%,0.6)" }} />
                    <span style={{ background: "hsla(45,90%,55%,0.6)" }} />
                    <span style={{ background: "hsla(148,100%,60%,0.6)" }} />
                  </div>
                  <span className="flex-1 h-px bg-[hsla(148,100%,60%,0.07)]" />
                  <div className="flex items-center gap-2">
                    <span className="status-dot" />
                    <span className="font-terminal text-[10px] uppercase tracking-[0.24em] text-[hsl(var(--phosphor-dim))]">
                      {t.hero.terminal.title}
                    </span>
                  </div>
                  <span className="font-terminal text-[9px] text-[hsl(var(--phosphor))] animate-blink ml-3 opacity-70">▋</span>
                </div>

                <div className="divide-y divide-[hsla(148,100%,60%,0.08)]">
                  {/* Log feed */}
                  <div className="p-5 space-y-[6px] font-terminal text-[12px]">
                    {DEMO_LOGS.map((log, i) => {
                      const visible   = i <= logIndex;
                      const isCurrent = i === logIndex;
                      return (
                        <motion.div
                          key={i}
                          initial={{ opacity: 0, x: -8 }}
                          animate={{ opacity: visible ? (isCurrent ? 1 : 0.25) : 0, x: 0 }}
                          transition={{ duration: 0.18 }}
                          className="flex gap-3 items-baseline"
                        >
                          <span className="shrink-0 tabular text-[10px]" style={{ color: "hsla(148,55%,48%,0.65)" }}>
                            {log.ts}
                          </span>
                          <span className="shrink-0 text-[10px] tracking-widest" style={{ color: "hsla(148,55%,52%,0.85)" }}>
                            [{log.prefix}]
                          </span>
                          <span className={
                            log.green ? "text-[hsl(var(--phosphor))]" :
                            log.amber ? "text-[hsl(var(--amber))]" :
                            "text-[hsl(var(--muted-foreground))]"
                          }>
                            {log.text}
                          </span>
                        </motion.div>
                      );
                    })}
                    <div className="pt-1">
                      <span className="inline-block w-[7px] h-[14px] bg-[hsl(var(--phosphor))] animate-blink opacity-85"
                        style={{ boxShadow: "0 0 8px hsl(var(--phosphor))" }} />
                    </div>
                  </div>

                  {/* Allocation bars */}
                  <div className="p-5 flex flex-col gap-4">
                    <div className="font-terminal text-[9px] uppercase tracking-[0.22em] text-[hsl(var(--phosphor-dim))] opacity-55">
                      {t.hero.terminal.allocationTitle}
                    </div>
                    <div className="space-y-3">
                      {[
                        { label: "Staking",  pct: 55, color: "hsl(var(--phosphor))" },
                        { label: "Lending",  pct: 30, color: "hsl(var(--accent-purple))" },
                        { label: "Trading",  pct: 15, color: "hsl(var(--accent-orange))" },
                      ].map(({ label, pct, color }) => (
                        <div key={label} className="flex items-center gap-3">
                          <span className="font-terminal text-[10px] w-14 shrink-0" style={{ color: "hsl(var(--muted-foreground))" }}>{label}</span>
                          <div className="flex-1 h-[3px] bg-[hsla(148,100%,60%,0.07)] overflow-hidden">
                            <motion.div
                              className="h-full"
                              initial={{ width: 0 }}
                              animate={{ width: `${pct}%` }}
                              transition={{ duration: 1.1, delay: 0.8, ease: "easeOut" }}
                              style={{ background: color, boxShadow: `0 0 10px ${color}` }}
                            />
                          </div>
                          <span className="font-terminal text-[10px] w-9 text-right tabular" style={{ color }}>{pct}%</span>
                        </div>
                      ))}
                    </div>
                    <div className="border-t border-[hsla(148,100%,60%,0.08)] pt-3 flex items-center justify-between">
                      <span className="font-terminal text-[10px] uppercase tracking-[0.18em] text-[hsl(var(--phosphor-dim))] opacity-50">
                        {t.hero.terminal.cycleLabel}
                      </span>
                      <span className="font-terminal text-[10px] uppercase tracking-[0.18em] text-[hsl(var(--amber))] opacity-70">
                        {getNetworkLabel(SOLANA_CLUSTER)}
                      </span>
                    </div>
                  </div>
                </div>
              </motion.div>

            </div>
          </div>

          {/* Scroll indicator */}
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            transition={{ delay: 1.4 }}
            className="absolute bottom-8 left-1/2 -translate-x-1/2 flex flex-col items-center gap-1.5"
          >
            <span className="font-terminal text-[9px] uppercase tracking-[0.28em] text-[hsl(var(--phosphor-dim))] opacity-35">scroll</span>
            <motion.div
              animate={{ y: [0, 6, 0] }}
              transition={{ duration: 1.8, repeat: Infinity, ease: "easeInOut" }}
            >
              <ChevronDown className="w-4 h-4 text-[hsl(var(--phosphor-dim))] opacity-30" />
            </motion.div>
          </motion.div>
        </section>

        {/* ═══ PROTOCOL HEALTH STRIP ═══════════════════════════ */}
        <section className="border-y border-[hsla(148,100%,60%,0.09)] bg-[hsl(var(--bg-deep))]">
          <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
            <div className="signal-row">
              {PROTOCOLS.map((proto, i) => (
                <motion.div
                  key={proto.name}
                  initial={{ opacity: 0, y: 8 }}
                  whileInView={{ opacity: 1, y: 0 }}
                  viewport={{ once: true }}
                  transition={{ delay: i * 0.07, duration: 0.38 }}
                  className="signal-cell"
                >
                  <div className="flex items-center gap-1.5 mb-1.5">
                    <span className={proto.status === "live" ? "status-dot-amber" : "status-dot"}
                      style={{ width: 5, height: 5 }} />
                    <span className="font-terminal text-[9px] uppercase tracking-[0.22em] text-[hsl(var(--phosphor-dim))] opacity-55">
                      {proto.label}
                    </span>
                  </div>
                  <span className="font-display text-[15px] font-semibold text-[hsl(var(--foreground))]">{proto.name}</span>
                  <div className="flex items-center justify-between w-full mt-1.5">
                    <span className="font-terminal text-[12px] text-[hsl(var(--phosphor))]"
                      style={{ textShadow: "0 0 12px hsla(148,100%,66%,0.80), 0 0 24px hsla(148,100%,66%,0.35)" }}>
                      {proto.apy}
                    </span>
                    <span className="font-terminal text-[13px] text-[hsl(var(--phosphor-dim))] opacity-65 ml-2"
                      style={{ textShadow: "0 0 10px hsla(148,100%,66%,0.40)" }}>
                      {proto.kaomoji}
                    </span>
                  </div>
                </motion.div>
              ))}
            </div>
          </div>
        </section>

        {/* ═══ SIGNAL STATS ════════════════════════════════════ */}
        <section className="py-20 bg-[hsl(var(--bg-deep))] border-b border-[hsla(148,100%,60%,0.07)]">
          <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
            <div className="border border-[hsla(148,100%,60%,0.13)] bg-[hsla(148,100%,60%,0.018)] relative overflow-hidden">
              <div className="absolute top-0 left-0 right-0 h-px bg-gradient-to-r from-transparent via-[hsl(var(--phosphor))] to-transparent opacity-45" />
              <div className="absolute bottom-0 left-0 right-0 h-px bg-gradient-to-r from-transparent via-[hsla(148,100%,60%,0.20)] to-transparent" />
              <div className="grid grid-cols-1 sm:grid-cols-3 divide-y sm:divide-y-0 sm:divide-x divide-[hsla(148,100%,60%,0.08)]">
                {[
                  { number: "15",  unit: "min", label: "AI inference cycle",  kaomoji: "(｡•̀ᴗ-)"   },
                  { number: "3",   unit: "×",   label: "Protocols monitored", kaomoji: "( ⌐■_■ )"  },
                  { number: "100", unit: "%",   label: "Decisions on-chain",  kaomoji: "ヽ(＾Д＾)ﾉ" },
                ].map(({ number, unit, label, kaomoji }, i) => (
                  <motion.div
                    key={label}
                    initial={{ opacity: 0, y: 16 }}
                    whileInView={{ opacity: 1, y: 0 }}
                    viewport={{ once: true }}
                    transition={{ delay: i * 0.13, duration: 0.5, ease: [0.23, 1, 0.32, 1] }}
                    className="flex flex-col items-center text-center py-14 px-8 group"
                  >
                    <div className="flex items-end gap-2 mb-5">
                      <span className="display-number">{number}</span>
                      <span className="font-terminal text-3xl font-bold text-[hsl(var(--phosphor-dim))] mb-5"
                        style={{ opacity: 0.60, textShadow: "0 0 14px hsla(148,100%,66%,0.45)" }}>{unit}</span>
                    </div>
                    <div className="font-terminal text-[11px] uppercase tracking-[0.3em] text-[hsl(var(--muted-foreground))] mb-4 opacity-90">{label}</div>
                    <motion.span
                      className="font-terminal text-base text-[hsl(var(--phosphor-dim))] opacity-30 group-hover:opacity-70 transition-opacity duration-300"
                      style={{ textShadow: "0 0 12px hsla(148,100%,66%,0.50)" }}
                      animate={{ y: [0, -5, 0] }}
                      transition={{ duration: 4, repeat: Infinity, delay: i * 1.3 }}
                    >
                      {kaomoji}
                    </motion.span>
                  </motion.div>
                ))}
              </div>
            </div>
          </div>
        </section>

        {/* ═══ PIPELINE ════════════════════════════════════════ */}
        <section className="py-24 relative overflow-hidden">
          {/* Section BG accent */}
          <div className="pointer-events-none absolute right-0 top-1/2 -translate-y-1/2 w-[500px] h-[500px] opacity-[0.025]"
            style={{ background: "radial-gradient(circle, hsl(var(--phosphor)) 0%, transparent 70%)" }} />

          <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">

            {/* Section header */}
            <motion.div
              initial={{ opacity: 0, y: 12 }}
              whileInView={{ opacity: 1, y: 0 }}
              viewport={{ once: true }}
              className="mb-16"
            >
              <div className="flex items-center gap-4 mb-6">
                <div className="section-scan-divider flex-1 max-w-[64px]" />
                <span className="font-terminal text-[10px] uppercase tracking-[0.28em] text-[hsl(var(--phosphor))] opacity-65">
                  ( ´• ω •`)  {t.pipeline.sectionLabel}
                </span>
              </div>
              <h2 className="font-display font-bold tracking-[-0.03em] text-[hsl(var(--foreground))]"
                style={{ fontSize: "clamp(1.8rem, 4vw, 3.2rem)" }}>
                {t.pipeline.h2a}
                <br />
                <span style={{ color: "hsl(var(--phosphor-dim))" }}>{t.pipeline.h2b}</span>
              </h2>
            </motion.div>

            {/* Pipeline steps — horizontal with large numbers */}
            <div className="relative">
              {/* Animated connection line — desktop */}
              <div className="hidden lg:block absolute top-[3.5rem] left-[8%] right-[8%] h-px z-0"
                style={{ background: "linear-gradient(90deg, transparent, hsla(148,100%,60%,0.15) 20%, hsla(148,100%,60%,0.15) 80%, transparent)" }}>
                <motion.div
                  className="absolute inset-y-0 h-full"
                  style={{ background: "linear-gradient(90deg, transparent, hsl(var(--phosphor)), transparent)", width: "30%" }}
                  animate={{ left: ["-30%", "130%"] }}
                  transition={{ duration: 4, repeat: Infinity, ease: "linear", repeatDelay: 1 }}
                />
              </div>

              {/* Vertical connector — mobile only */}
              <div className="sm:hidden absolute left-1/2 -translate-x-1/2 top-[3rem] bottom-[3rem] w-px z-0"
                style={{ background: "linear-gradient(180deg, transparent, hsla(148,100%,60%,0.18) 20%, hsla(148,100%,60%,0.18) 80%, transparent)" }}>
                <motion.div
                  className="absolute left-0 right-0 w-full"
                  style={{ background: "linear-gradient(180deg, transparent, hsl(var(--phosphor)), transparent)", height: "30%" }}
                  animate={{ top: ["-30%", "130%"] }}
                  transition={{ duration: 3.5, repeat: Infinity, ease: "linear", repeatDelay: 0.8 }}
                />
              </div>

              <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-5">
                {[
                  { icon: Lock,   kaomoji: "( ´• ω •`)", isAmber: false },
                  { icon: Brain,  kaomoji: "(｡•̀ᴗ-)",    isAmber: true  },
                  { icon: Eye,    kaomoji: "( ⌐■_■ )",  isAmber: false },
                  { icon: Zap,    kaomoji: "ヽ(＾Д＾)ﾉ", isAmber: true  },
                ].map(({ icon: Icon, kaomoji, isAmber }, i) => {
                  const step = t.pipeline.steps[i];
                  const accent = isAmber ? "hsl(var(--amber))" : "hsl(var(--phosphor))";
                  const accentAlpha = isAmber ? "hsla(38,96%,58%,0.09)" : "hsla(148,100%,60%,0.09)";
                  const borderAlpha = isAmber ? "hsla(38,96%,58%,0.18)" : "hsla(148,100%,60%,0.18)";
                  return (
                    <motion.div
                      key={step.step}
                      initial={{ opacity: 0, y: 18 }}
                      whileInView={{ opacity: 1, y: 0 }}
                      viewport={{ once: true }}
                      transition={{ delay: i * 0.12, duration: 0.5, ease: [0.23, 1, 0.32, 1] }}
                      className="pipeline-node group"
                      style={{ borderColor: borderAlpha }}
                    >
                      {/* Hover top accent */}
                      <div className="absolute top-0 left-0 right-0 h-[2px] opacity-0 group-hover:opacity-100 transition-opacity duration-300"
                        style={{ background: accent, boxShadow: `0 0 14px ${accent}` }} />

                      {/* Large ghost step number */}
                      <div className="absolute right-3 bottom-2 font-terminal font-bold leading-none select-none pointer-events-none"
                        style={{ fontSize: "5.5rem", color: "transparent", WebkitTextStroke: `1px ${isAmber ? "hsla(38,96%,58%,0.06)" : "hsla(148,100%,60%,0.06)"}`, letterSpacing: "-0.08em" }}>
                        {step.step}
                      </div>

                      {/* Step header bar */}
                      <div className="step-header relative z-10">
                        <div className="w-9 h-9 border flex items-center justify-center transition-all duration-300 shrink-0"
                          style={{ borderColor: borderAlpha, background: accentAlpha }}>
                          <Icon className="w-4 h-4 transition-colors" style={{ color: accent }} />
                        </div>
                        <span className="font-terminal text-[10px] tracking-[0.22em] font-bold" style={{ color: accent, opacity: 0.80 }}>
                          ──[{step.step}]──
                        </span>
                        <motion.span
                          className="font-terminal text-[15px] ml-auto opacity-25 group-hover:opacity-75 transition-opacity"
                          style={{ color: accent, textShadow: `0 0 12px ${accent}` }}
                          animate={{ y: [0, -4, 0] }}
                          transition={{ duration: 3.5, repeat: Infinity, delay: i * 0.6 }}
                        >
                          {kaomoji}
                        </motion.span>
                      </div>

                      <h3 className="font-display text-lg font-semibold tracking-[-0.02em] text-[hsl(var(--foreground))] mb-3 relative z-10">
                        {step.label}
                      </h3>
                      <p className="font-terminal leading-[1.95] text-[hsl(var(--muted-foreground))] relative z-10"
                          style={{ fontSize: "13px" }}>
                        {step.desc}
                      </p>
                    </motion.div>
                  );
                })}
              </div>
            </div>

          </div>
        </section>

        {/* ═══ ARCHITECTURE + COMPARISON ══════════════════════ */}
        <section className="bg-[hsl(var(--bg-surface))] border-t border-[hsla(148,100%,60%,0.09)] py-24">
          <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">

            <motion.div
              initial={{ opacity: 0, y: 12 }}
              whileInView={{ opacity: 1, y: 0 }}
              viewport={{ once: true }}
              className="mb-14"
            >
              <div className="flex items-center gap-4 mb-6">
                <div className="section-scan-divider flex-1 max-w-[64px]" />
                <span className="font-terminal text-[10px] uppercase tracking-[0.28em] text-[hsl(var(--phosphor))] opacity-65">
                  ( ⌐■_■ )  {t.architecture.sectionLabel}
                </span>
              </div>
              <h2 className="font-display font-bold tracking-[-0.03em] text-[hsl(var(--foreground))]"
                style={{ fontSize: "clamp(1.8rem, 4vw, 3.2rem)" }}>
                {t.architecture.h2}
              </h2>
            </motion.div>

            <div className="grid md:grid-cols-2 gap-6">

              <CyberWindow title="system architecture" delay={0.1}>
                <div className="space-y-5">
                  {[
                    { icon: Brain,  kaomoji: "(｡•̀ᴗ-)" },
                    { icon: Shield, kaomoji: "(ಠ_ಠ)" },
                    { icon: Eye,    kaomoji: "( ⌐■_■ )" },
                    { icon: Brain,  kaomoji: "( ´• ω •`)" },
                  ].map(({ icon: Icon, kaomoji }, idx) => {
                    const item = t.architecture.items[idx];
                    return (
                      <div key={item.title} className="flex gap-4 items-start pb-5 border-b border-[hsla(148,100%,60%,0.07)] last:border-0 last:pb-0 group">
                        <div className="w-9 h-9 border border-[hsla(148,100%,60%,0.16)] bg-[hsla(148,100%,60%,0.03)] flex items-center justify-center shrink-0 group-hover:border-[hsla(148,100%,60%,0.40)] transition-all duration-300 group-hover:bg-[hsla(148,100%,60%,0.07)]">
                          <Icon className="w-4 h-4 text-[hsl(var(--phosphor-dim))] group-hover:text-[hsl(var(--phosphor))] transition-colors" />
                        </div>
                        <div className="min-w-0">
                          <h4 className="font-display text-[15px] font-semibold mb-2 flex items-center gap-2 text-[hsl(var(--foreground))] tracking-[-0.02em]">
                            {item.title}
                            <span className="font-terminal text-[11px] text-[hsl(var(--phosphor-dim))] opacity-35 shrink-0">{kaomoji}</span>
                          </h4>
                          <p className="font-terminal leading-[1.9] text-[hsl(var(--muted-foreground))]" style={{ fontSize: "13px" }}>{item.desc}</p>
                        </div>
                      </div>
                    );
                  })}
                </div>
              </CyberWindow>

              <CyberWindow title={t.architecture.compTitle} delay={0.18} amber>
                <div className="overflow-x-auto">
                  <table className="w-full font-terminal">
                    <thead>
                      <tr className="border-b border-[hsla(148,100%,60%,0.08)]">
                        <th className="text-left py-3 pr-4 font-normal text-[9px] uppercase tracking-[0.22em] text-[hsl(var(--phosphor-dim))] opacity-50">{t.architecture.tableHeaders[0]}</th>
                        <th className="text-left py-3 pr-4 font-normal text-[10px] uppercase tracking-[0.18em] text-[hsl(var(--phosphor))]">{t.architecture.tableHeaders[1]}</th>
                        <th className="text-left py-3 font-normal text-[9px] uppercase tracking-[0.22em] text-[hsl(var(--muted-foreground))] opacity-35">{t.architecture.tableHeaders[2]}</th>
                      </tr>
                    </thead>
                    <tbody>
                      {t.architecture.tableRows.map((row, i) => (
                        <tr
                          key={i}
                          className="border-b border-[hsla(148,100%,60%,0.06)] last:border-0 hover:bg-[hsla(148,100%,60%,0.025)] transition-colors"
                        >
                          <td className="py-3 pr-4 text-[12px] text-[hsl(var(--muted-foreground))] opacity-60">{row[0]}</td>
                          <td className="py-3 pr-4 text-[12px] text-[hsl(var(--phosphor))]" style={{ textShadow: "0 0 8px hsla(148,100%,60%,0.35)" }}>{row[1]}</td>
                          <td className="py-3 text-[11px] text-[hsl(var(--muted-foreground))] opacity-50 line-through">{row[2]}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </CyberWindow>

            </div>
          </div>
        </section>

        {/* ═══ PROPERTIES GRID ═════════════════════════════════ */}
        <section className="py-24">
          <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">

            <motion.div
              initial={{ opacity: 0, y: 12 }}
              whileInView={{ opacity: 1, y: 0 }}
              viewport={{ once: true }}
              className="mb-14"
            >
              <div className="flex items-center gap-4 mb-6">
                <div className="section-scan-divider flex-1 max-w-[64px]" />
                <span className="font-terminal text-[10px] uppercase tracking-[0.28em] text-[hsl(var(--phosphor))] opacity-65">
                  ヽ(＾Д＾)ﾉ  {t.properties.sectionLabel}
                </span>
              </div>
              <h2 className="font-display font-bold tracking-[-0.03em] text-[hsl(var(--foreground))]"
                style={{ fontSize: "clamp(1.8rem, 4vw, 3.2rem)" }}>
                {t.properties.h2}
              </h2>
            </motion.div>

            <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-5">
              {[
                { icon: Eye,        kaomoji: "( ⌐■_■ )",  wide: true,  tag: "ON-CHAIN"       },
                { icon: Lock,       kaomoji: "( ´• ω •`)", wide: false, tag: "NON-CUSTODIAL"  },
                { icon: TrendingUp, kaomoji: "ヽ(＾Д＾)ﾉ", wide: false, tag: "MULTI-PROTOCOL" },
                { icon: Shield,     kaomoji: "(ಠ_ಠ)",       wide: true,  tag: "RUST-ENFORCED" },
              ].map(({ icon: Icon, kaomoji, wide, tag }, i) => {
                const prop = t.properties.items[i];
                return (
                  <motion.div
                    key={prop.label}
                    initial={{ opacity: 0, y: 14 }}
                    whileInView={{ opacity: 1, y: 0 }}
                    viewport={{ once: true }}
                    transition={{ delay: i * 0.09, duration: 0.45 }}
                    className={`panel group relative overflow-hidden ${wide ? "sm:col-span-2 lg:col-span-2 p-8" : "p-7"}`}
                  >
                    <span className="bracket-tl" /><span className="bracket-tr" />
                    <span className="bracket-bl" /><span className="bracket-br" />

                    {wide ? (
                      <div className="flex gap-7 items-start">
                        <div className="shrink-0 flex flex-col items-center gap-3">
                          <div className="w-12 h-12 border border-[hsla(148,100%,66%,0.22)] bg-[hsla(148,100%,66%,0.05)] flex items-center justify-center transition-all duration-300 group-hover:border-[hsla(148,100%,66%,0.52)] group-hover:bg-[hsla(148,100%,66%,0.10)]">
                            <Icon className="w-5 h-5 text-[hsl(var(--phosphor-dim))] group-hover:text-[hsl(var(--phosphor))] transition-colors" />
                          </div>
                          <motion.div
                            className="font-terminal text-lg text-[hsl(var(--phosphor-dim))] opacity-35 group-hover:opacity-72 transition-opacity"
                            style={{ textShadow: "0 0 10px hsla(148,100%,66%,0.40)" }}
                            animate={{ y: [0, -4, 0] }}
                            transition={{ duration: 4.5, repeat: Infinity, delay: i * 0.8 }}
                          >
                            {kaomoji}
                          </motion.div>
                        </div>
                        <div className="min-w-0">
                          <div className="flex items-center gap-2.5 mb-3">
                            <h4 className="font-display text-[17px] font-semibold text-[hsl(var(--foreground))] tracking-[-0.02em]">
                              {prop.label}
                            </h4>
                            <span className="ascii-tag">[{tag}]</span>
                          </div>
                          <p className="font-terminal leading-[1.95] text-[hsl(var(--muted-foreground))]" style={{ fontSize: "13px" }}>
                            {prop.desc}
                          </p>
                        </div>
                      </div>
                    ) : (
                      <>
                        <div className="mb-5 flex items-start justify-between">
                          <div className="w-10 h-10 border border-[hsla(148,100%,66%,0.20)] bg-[hsla(148,100%,66%,0.04)] flex items-center justify-center transition-all duration-300 group-hover:border-[hsla(148,100%,66%,0.50)] group-hover:bg-[hsla(148,100%,66%,0.09)]">
                            <Icon className="w-4 h-4 text-[hsl(var(--phosphor-dim))] group-hover:text-[hsl(var(--phosphor))] transition-colors" />
                          </div>
                          <motion.span
                            className="font-terminal text-[15px] text-[hsl(var(--phosphor-dim))] opacity-30 group-hover:opacity-68 transition-opacity"
                            style={{ textShadow: "0 0 10px hsla(148,100%,66%,0.40)" }}
                            animate={{ y: [0, -3, 0] }}
                            transition={{ duration: 4, repeat: Infinity, delay: i * 0.9 }}
                          >
                            {kaomoji}
                          </motion.span>
                        </div>
                        <span className="ascii-tag mb-3 inline-flex">[{tag}]</span>
                        <h4 className="font-display text-[15px] font-semibold mb-3 text-[hsl(var(--foreground))] tracking-[-0.02em]">
                          {prop.label}
                        </h4>
                        <p className="font-terminal leading-[1.95] text-[hsl(var(--muted-foreground))]" style={{ fontSize: "13px" }}>
                          {prop.desc}
                        </p>
                      </>
                    )}
                  </motion.div>
                );
              })}
            </div>

          </div>
        </section>

        {/* ═══ CTA + OPEN SOURCE ═══════════════════════════════ */}
        <section className="border-t border-[hsla(148,100%,60%,0.09)] bg-[hsl(var(--bg-surface))] py-24">
          <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
            <div className="grid md:grid-cols-2 gap-8 items-start">

              {/* CTA block */}
              <motion.div
                initial={{ opacity: 0, y: 14 }}
                whileInView={{ opacity: 1, y: 0 }}
                viewport={{ once: true }}
                className="panel p-10"
              >
                <span className="bracket-tl" /><span className="bracket-tr" />
                <span className="bracket-bl" /><span className="bracket-br" />

                <div className="flex items-center gap-2.5 mb-7">
                  <span className="status-dot-lg" />
                  <span className="font-terminal text-[10px] uppercase tracking-[0.26em] text-[hsl(var(--phosphor-dim))]">
                    {t.cta.statusLabel}
                  </span>
                </div>

                <h3 className="font-display font-bold tracking-[-0.03em] text-[hsl(var(--foreground))] mb-4"
                  style={{ fontSize: "clamp(1.5rem, 3vw, 2.4rem)" }}>
                  {t.cta.h3a}
                  <br />
                  <span style={{ color: "hsl(var(--phosphor-dim))", fontWeight: 400, fontSize: "0.85em" }}>{t.cta.h3b}</span>
                </h3>

                <p className="font-terminal leading-[2.0] text-[hsl(var(--muted-foreground))] mb-9 max-w-sm"
                  style={{ fontSize: "13px" }}>
                  {t.cta.sub}
                </p>

                <div className="flex flex-wrap items-center gap-4">
                  {connected ? (
                    <Link href="/dashboard">
                      <button className="btn-primary-lg flex items-center gap-2.5">
                        <span>{t.cta.ctaOpen}</span>
                        <ArrowRight className="w-4 h-4" />
                      </button>
                    </Link>
                  ) : (
                    <WalletMultiButton />
                  )}
                  <Link href="/activity" className="link-phosphor font-terminal text-[11px] uppercase tracking-widest flex items-center gap-2 py-2">
                    <Activity className="w-3.5 h-3.5" />
                    {t.cta.ctaLogs}
                  </Link>
                </div>
              </motion.div>

              {/* Open source + transparency */}
              <motion.div
                initial={{ opacity: 0, y: 14 }}
                whileInView={{ opacity: 1, y: 0 }}
                viewport={{ once: true, margin: "-40px" }}
                transition={{ delay: 0.12 }}
                className="space-y-4"
              >
                <div className="panel p-7 group">
                  <div className="flex items-start gap-4">
                    <div className="w-10 h-10 border border-[hsla(148,100%,60%,0.16)] bg-[hsla(148,100%,60%,0.03)] flex items-center justify-center shrink-0 group-hover:border-[hsla(148,100%,60%,0.38)] transition-all">
                      <GitBranch className="w-4.5 h-4.5 text-[hsl(var(--phosphor-dim))] group-hover:text-[hsl(var(--phosphor))] transition-colors" />
                    </div>
                    <div>
                      <h4 className="font-display text-[15px] font-semibold mb-2 text-[hsl(var(--foreground))]">
                        {t.cta.openSource}
                      </h4>
                      <p className="font-terminal leading-relaxed text-[hsl(var(--muted-foreground))] mb-4" style={{ fontSize: "13px" }}>
                        {t.cta.openSourceDesc}
                        <span className="text-[hsl(var(--phosphor-dim))] ml-2 opacity-45">( ͡° ͜ʖ ͡°)</span>
                      </p>
                      <div className="flex gap-3">
                        <a href="https://github.com/kaolinoviy/kaovault" target="_blank" rel="noopener noreferrer"
                          className="btn-secondary flex items-center gap-1.5 text-[10px] px-3.5 py-2">
                          <GitBranch className="w-3 h-3" />
                          {t.cta.github}
                        </a>
                        <a href={explorerUrl(PROGRAM_ID, "account")} target="_blank" rel="noopener noreferrer"
                          className="btn-primary flex items-center gap-1.5 text-[10px] px-3.5 py-2">
                          <span><ExternalLink className="w-3 h-3" /></span>
                          <span>{t.cta.explorer}</span>
                        </a>
                      </div>
                    </div>
                  </div>
                </div>

                <div className="panel p-7">
                  <div className="flex items-start gap-4">
                    <div className="w-10 h-10 border border-[hsla(258,89%,66%,0.18)] bg-[hsla(258,89%,66%,0.035)] flex items-center justify-center shrink-0">
                      <BarChart3 className="w-4.5 h-4.5 text-[hsl(var(--accent-purple))]" />
                    </div>
                    <div>
                      <h4 className="font-display text-[15px] font-semibold mb-2 text-[hsl(var(--foreground))]">
                        {t.cta.transparency}
                      </h4>
                      <p className="font-terminal leading-relaxed text-[hsl(var(--muted-foreground))]" style={{ fontSize: "13px" }}>
                        {t.cta.transparencyDesc}
                      </p>
                    </div>
                  </div>
                </div>
              </motion.div>

            </div>
          </div>
        </section>

      </main>

      {/* ═══ FOOTER ══════════════════════════════════════════════ */}
      <footer className="border-t border-[hsla(148,100%,60%,0.09)] bg-[hsl(var(--bg-deep))] relative z-10">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">

          {/* Terminal stdout block */}
          <div className="py-8 border-b border-[hsla(148,100%,60%,0.07)]">
            <div className="panel overflow-hidden">
              <div className="terminal-chrome">
                <div className="terminal-chrome-dots">
                  <span style={{ background: "hsla(4,78%,58%,0.5)" }} />
                  <span style={{ background: "hsla(45,90%,55%,0.5)" }} />
                  <span style={{ background: "hsla(148,100%,60%,0.55)" }} />
                </div>
                <span className="flex-1 h-px bg-[hsla(148,100%,60%,0.07)]" />
                <div className="flex items-center gap-2">
                  <span className="status-dot" />
                  <span className="font-terminal text-[9px] uppercase tracking-[0.24em] text-[hsl(var(--phosphor-dim))]">kaovault.status</span>
                </div>
              </div>
              <div className="p-5 grid sm:grid-cols-2 gap-x-12 gap-y-0.5 font-terminal text-[11px]">
                {([
                  { tag: "[SYS]", text: `program: ${PROGRAM_ID.slice(0, 8)}...${PROGRAM_ID.slice(-6)}`, green: true  },
                  { tag: "[NET]", text: `cluster: ${getNetworkLabel(SOLANA_CLUSTER).toLowerCase()}`,     green: false },
                  { tag: "[AI ]", text: "engine: online // build 2.1.0",                                green: true  },
                  { tag: "[FEE]", text: "model: 10% on profit only",                                    green: false },
                ] as const).map(({ tag, text, green }) => (
                  <div key={tag} className="flex gap-3 items-baseline py-1">
                    <span className="shrink-0 text-[10px] tracking-widest opacity-55" style={{ color: "hsl(var(--phosphor-dim))" }}>{tag}</span>
                    <span className={green ? "text-[hsl(var(--phosphor))]" : "text-[hsl(var(--muted-foreground))]"}>{text}</span>
                  </div>
                ))}
              </div>
            </div>
          </div>

          {/* Top row */}
          <div className="flex flex-col md:flex-row justify-between gap-12 py-14 border-b border-[hsla(148,100%,60%,0.07)]">

            {/* Brand */}
            <div className="max-w-xs">
              <div className="flex items-center gap-3 mb-5">
                <div className="w-8 h-8 border border-[hsla(148,100%,60%,0.4)] bg-[hsla(148,100%,60%,0.06)] flex items-center justify-center"
                  style={{ boxShadow: "0 0 18px hsla(148,100%,60%,0.22)" }}>
                  <span className="font-terminal font-bold text-[hsl(var(--phosphor))] text-sm"
                    style={{ textShadow: "0 0 10px hsl(var(--phosphor))" }}>k</span>
                </div>
                <div className="font-terminal text-[14px] font-bold tracking-[0.06em]">
                  <span className="text-[hsl(var(--phosphor-dim))]">kao</span>
                  <span className="text-[hsl(var(--phosphor))]"
                    style={{ textShadow: "0 0 12px hsla(148,100%,60%,0.6)" }}>VAULT</span>
                </div>
              </div>
              <p className="font-terminal text-[11px] text-[hsl(var(--muted-foreground))] leading-[1.9] tracking-[0.04em]">
                {t.footer.tagline}
              </p>
              <div className="mt-4 font-terminal text-[9px] text-[hsl(var(--phosphor-dim))] tracking-[0.24em] uppercase opacity-35">
                {getNetworkLabel(SOLANA_CLUSTER)} · build 2.1.0
              </div>
            </div>

            {/* Links */}
            <div className="grid grid-cols-2 sm:grid-cols-3 gap-x-14 gap-y-8">
              {[
                {
                  heading: t.footer.protocol,
                  links: [
                    { label: t.nav.vault, href: "/dashboard" },
                    { label: t.nav.logs,  href: "/activity" },
                    { label: t.footer.contract, href: explorerUrl(PROGRAM_ID, "account"), external: true },
                  ],
                },
                {
                  heading: t.footer.developers,
                  links: [
                    { label: t.cta.github,   href: "https://github.com/kaolinoviy/kaovault", external: true },
                    { label: t.cta.explorer, href: explorerUrl(PROGRAM_ID, "account"), external: true },
                  ],
                },
                {
                  heading: t.footer.legal,
                  links: [
                    { label: t.footer.terms,   href: "#" },
                    { label: t.footer.privacy, href: "#" },
                  ],
                },
              ].map((col) => (
                <div key={col.heading}>
                  <div className="font-terminal text-[9px] uppercase tracking-[0.28em] text-[hsl(var(--phosphor-dim))] opacity-45 mb-4">
                    {col.heading}
                  </div>
                  <div className="flex flex-col gap-2.5">
                    {col.links.map((link) =>
                      link.external ? (
                        <a key={link.label} href={link.href} target="_blank" rel="noopener noreferrer"
                          className="link-phosphor font-terminal text-[11px] uppercase tracking-[0.16em]">
                          {link.label}
                        </a>
                      ) : (
                        <Link key={link.label} href={link.href}
                          className="link-phosphor font-terminal text-[11px] uppercase tracking-[0.16em]">
                          {link.label}
                        </Link>
                      )
                    )}
                  </div>
                </div>
              ))}
            </div>
          </div>

          {/* Bottom row */}
          <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-3 py-6">
            <span className="font-terminal text-[10px] text-[hsl(var(--phosphor-dim))] tracking-[0.2em] uppercase opacity-55">
              © {new Date().getFullYear()} kaoVault · {t.footer.copyright}
            </span>
            <div className="flex items-center gap-5">
              <span className="font-terminal text-[10px] text-[hsl(var(--muted-foreground))] opacity-60 tracking-widest uppercase">
                {t.footer.badges}
              </span>
              <span className="text-[hsl(var(--amber))] opacity-35 font-terminal text-sm">
                ( ͡° ͜ʖ ͡°)
              </span>
            </div>
          </div>

        </div>
      </footer>
    </motion.div>
  );
}
