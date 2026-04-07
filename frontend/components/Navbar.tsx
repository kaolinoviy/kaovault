"use client";

import { useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { WalletMultiButton } from "@solana/wallet-adapter-react-ui";
import { LayoutDashboard, Activity, Menu, X, Code, Vote, Shield, Trophy, FlaskConical } from "lucide-react";
import { SOLANA_CLUSTER } from "@/lib/constants";
import { motion, AnimatePresence } from "framer-motion";
import { Ticker } from "@/components/ui/Ticker";
import { LanguageSwitcher } from "@/components/ui/LanguageSwitcher";
import { useTranslation } from "@/components/providers/LanguageProvider";

export default function Navbar() {
  const pathname = usePathname();
  const [mobileOpen, setMobileOpen] = useState(false);
  const { t } = useTranslation();

  const links = [
    { href: "/dashboard",   label: t.nav.vault,        icon: LayoutDashboard },
    { href: "/activity",   label: t.nav.logs,         icon: Activity },
    { href: "/governance", label: "Governance",        icon: Vote },
    { href: "/insurance",  label: "Insurance",         icon: Shield },
    { href: "/leaderboard",label: "Leaderboard",       icon: Trophy },
    { href: "/backtest",   label: "Backtest",          icon: FlaskConical },
  ];

  return (
    <header className="sticky top-0 z-50">
      {/* ── Ticker strip ── */}
      <Ticker />

      {/* ── Main nav bar ── */}
      <nav className="border-b border-[hsla(148,100%,66%,0.14)] bg-[hsl(var(--bg-deep))]/98 backdrop-blur-xl relative">
        {/* Phosphor top accent line */}
        <div className="absolute top-0 left-0 right-0 h-px bg-gradient-to-r from-transparent via-[hsl(var(--phosphor))] to-transparent opacity-55" />

        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
          <div className="flex items-center justify-between h-14">

            {/* ── Brand ── */}
            <Link href="/" className="flex items-center gap-2.5 group shrink-0">
              <div
                className="w-8 h-8 border border-[hsla(148,100%,66%,0.55)] bg-[hsla(148,100%,66%,0.08)] flex items-center justify-center transition-all duration-300 group-hover:border-[hsla(148,100%,66%,0.90)] group-hover:bg-[hsla(148,100%,66%,0.14)]"
                style={{ boxShadow: "0 0 22px hsla(148,100%,66%,0.28)" }}
              >
                <span
                  className="font-terminal font-bold text-[hsl(var(--phosphor))] text-sm leading-none"
                  style={{ textShadow: "0 0 14px hsl(var(--phosphor)), 0 0 28px hsla(148,100%,66%,0.50)" }}
                >
                  k
                </span>
              </div>
              <div className="glitch-brand font-terminal text-[12px] font-bold tracking-[0.08em]">
                <span className="text-[hsl(var(--phosphor-dim))]">kao</span>
                <span
                  className="text-[hsl(var(--phosphor))] group-hover:text-[hsl(var(--phosphor-bright))] transition-colors"
                  style={{ textShadow: "0 0 16px hsla(148,100%,66%,0.80)" }}
                >
                  VAULT
                </span>
              </div>
            </Link>

            {/* Desktop nav links */}
            <div className="hidden md:flex items-center gap-0.5">
              {links.map(({ href, label, icon: Icon }) => {
                const active = pathname === href || pathname.startsWith(href + "/");
                return (
                  <Link key={href} href={href} className="relative group px-4 py-2">
                    <div className={`flex items-center gap-2 font-terminal text-[11px] uppercase tracking-[0.2em] transition-all duration-200 ${
                      active
                        ? "text-[hsl(var(--phosphor))] text-shadow-phosphor"
                        : "text-[hsl(var(--muted-foreground))] group-hover:text-[hsl(var(--phosphor-bright))]"
                    }`}>
                      <Icon className="w-3.5 h-3.5" />
                      <span>{label}</span>
                    </div>
                    {active && (
                      <motion.div
                        layoutId="nav-active"
                        className="absolute bottom-0 left-2 right-2 h-px"
                        style={{
                          background: "hsl(var(--phosphor))",
                          boxShadow: "0 0 12px hsl(var(--phosphor)), 0 0 24px hsla(148,100%,66%,0.45)",
                        }}
                      />
                    )}
                  </Link>
                );
              })}
            </div>


            {/* Right side */}
            <div className="flex items-center gap-2.5">
              <div className="hidden sm:block">
                <LanguageSwitcher />
              </div>

              <a
                href="https://github.com/kaolinoviy/kaovault"
                target="_blank"
                rel="noopener noreferrer"
                title={t.nav.src}
                className="hidden md:flex items-center gap-1.5 font-terminal text-[10px] uppercase tracking-widest text-[hsl(var(--muted-foreground))] hover:text-[hsl(var(--phosphor))] transition-colors px-2 py-1"
              >
                <Code className="w-3.5 h-3.5" />
                <span>{t.nav.src}</span>
              </a>

              <WalletMultiButton />

              <button
                onClick={() => setMobileOpen(!mobileOpen)}
                className="md:hidden text-[hsl(var(--muted-foreground))] hover:text-[hsl(var(--phosphor))] transition-colors p-1"
                aria-label="Toggle menu"
              >
                {mobileOpen ? <X className="w-5 h-5" /> : <Menu className="w-5 h-5" />}
              </button>
            </div>
          </div>
        </div>

        {/* Mobile menu */}
        <AnimatePresence>
          {mobileOpen && (
            <motion.div
              initial={{ opacity: 0, y: -8 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: -8 }}
              transition={{ duration: 0.18 }}
              className="md:hidden absolute top-full left-0 w-full bg-[hsl(var(--bg-deep))]/98 backdrop-blur-xl border-b border-[hsla(148,100%,66%,0.14)]"
            >
              <div className="max-w-7xl mx-auto px-4 py-3 flex flex-col gap-1">
                {links.map(({ href, label, icon: Icon }) => {
                  const active = pathname === href;
                  return (
                    <Link
                      key={href}
                      href={href}
                      onClick={() => setMobileOpen(false)}
                      className={`flex items-center gap-3 px-3 py-3 font-terminal text-[11px] uppercase tracking-[0.2em] transition-all ${
                        active
                          ? "text-[hsl(var(--phosphor))] border-l-2 border-[hsl(var(--phosphor))] pl-[10px] text-shadow-phosphor"
                          : "text-[hsl(var(--muted-foreground))] border-l-2 border-transparent pl-[10px] hover:text-[hsl(var(--phosphor-bright))]"
                      }`}
                    >
                      <Icon className="w-3.5 h-3.5" />
                      <span>{label}</span>
                    </Link>
                  );
                })}
              </div>
            </motion.div>
          )}
        </AnimatePresence>
      </nav>
    </header>
  );
}
