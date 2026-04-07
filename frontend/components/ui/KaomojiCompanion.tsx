"use client";

import { motion, AnimatePresence } from "framer-motion";
import { useState, useEffect } from "react";
import { useTranslation } from "@/components/providers/LanguageProvider";

export type KaomojiMood =
  | "idle" | "happy" | "thinking" | "alert"
  | "glitch" | "monitoring" | "profit" | "loss";

export const KAOMOJI: Record<KaomojiMood, string> = {
  idle:       "( ´• ω •`)",
  happy:      "( ﾉ◕ヮ◕)ﾉ",
  thinking:   "(｡•̀ᴗ-)",
  alert:      "(ಠ_ಠ)",
  glitch:     "[ERR_SIG]",
  monitoring: "( ⌐■_■ )",
  profit:     "ヽ(＾Д＾)ﾉ",
  loss:       "(；′⌒`)",
};

const MOOD_SEQUENCE: KaomojiMood[] = [
  "idle", "monitoring", "thinking", "idle",
  "happy", "monitoring", "thinking", "idle",
];

export function KaomojiCompanion() {
  const { t } = useTranslation();
  const [mood, setMood] = useState<KaomojiMood>("idle");
  const [seqIndex, setSeqIndex] = useState(0);
  const [msgIndex, setMsgIndex] = useState(0);
  const [glitching, setGlitching] = useState(false);
  const [clock, setClock] = useState<string>("");

  /* Keep clock ticking */
  useEffect(() => {
    const tick = () => setClock(new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" }));
    tick();
    const iv = setInterval(tick, 1000);
    return () => clearInterval(iv);
  }, []);

  useEffect(() => {
    const interval = setInterval(() => {
      if (Math.random() > 0.93) {
        setGlitching(true);
        setMood("glitch");
        setMsgIndex(0);
        setTimeout(() => {
          setGlitching(false);
          setMood("idle");
        }, 500);
        return;
      }
      setSeqIndex((prev) => {
        const next = (prev + 1) % MOOD_SEQUENCE.length;
        const nextMood = MOOD_SEQUENCE[next];
        setMood(nextMood);
        setMsgIndex((mi) => (mi + 1) % 3);
        return next;
      });
    }, 5500);
    return () => clearInterval(interval);
  }, []);

  const isAlert  = mood === "alert" || mood === "loss" || glitching;
  const isProfit = mood === "profit";

  const borderStyle = isAlert
    ? { borderColor: "hsla(4,78%,60%,0.62)" }
    : isProfit
    ? { borderColor: "hsla(38,92%,56%,0.52)" }
    : { borderColor: "hsla(148,100%,66%,0.32)" };

  const shadowStyle = isAlert
    ? { boxShadow: "0 0 28px hsla(4,78%,60%,0.25)" }
    : isProfit
    ? { boxShadow: "0 0 28px hsla(38,92%,56%,0.25)" }
    : { boxShadow: "0 0 24px hsla(148,100%,66%,0.12)" };

  const textColor = isAlert
    ? "text-[hsl(var(--accent-red))]"
    : isProfit
    ? "text-[hsl(var(--amber))]"
    : "text-[hsl(var(--phosphor))]";

  const labelColor = isAlert
    ? "text-[hsl(var(--accent-red))]"
    : isProfit
    ? "text-[hsl(var(--amber-dim))]"
    : "text-[hsl(var(--phosphor-dim))]";

  const moodMsgs = t.companion.messages[mood] ?? ["..."];
  const currentMsg = moodMsgs[msgIndex % moodMsgs.length];

  return (
    <motion.div
      initial={{ opacity: 0, y: 16 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ delay: 2.2, duration: 0.5, ease: [0.23, 1, 0.32, 1] }}
      className="fixed bottom-6 left-6 z-50 pointer-events-none"
    >
      <div
        className="panel flex items-start gap-3.5 px-4 py-3.5 transition-all duration-500"
        style={{ ...borderStyle, ...shadowStyle, minWidth: 180 }}
      >
        {/* Top scan line */}
        <div
          className="absolute top-0 left-0 right-0 h-px transition-all duration-500"
          style={{
            background: isAlert
              ? "linear-gradient(90deg, transparent, hsla(4,78%,58%,0.55), transparent)"
              : isProfit
              ? "linear-gradient(90deg, transparent, hsla(38,96%,58%,0.55), transparent)"
              : "linear-gradient(90deg, transparent, hsla(148,100%,60%,0.35), transparent)",
          }}
        />

        {/* Dot indicator */}
        <div className="pt-1 shrink-0">
          {glitching ? (
            <span className="block w-2 h-2 rounded-full bg-[hsl(var(--accent-red))]"
              style={{ boxShadow: "0 0 8px hsl(var(--accent-red))" }} />
          ) : isProfit ? (
            <span className="status-dot-amber" />
          ) : (
            <span className="status-dot" />
          )}
        </div>

        <div className="flex flex-col min-w-0 gap-1">
          {/* Label + clock */}
          <span className="font-terminal text-[9px] tracking-[0.22em] uppercase opacity-50"
            style={{ color: isAlert ? "hsl(var(--accent-red))" : isProfit ? "hsl(var(--amber-dim))" : "hsl(var(--phosphor-dim))" }}>
            {t.companion.label} // {clock}
          </span>

          {/* Kaomoji — bigger */}
          <AnimatePresence mode="wait">
            <motion.div
              key={mood}
              initial={{ opacity: 0, y: 4 }}
              animate={
                glitching
                  ? { opacity: [1, 0, 1, 0, 1], x: [-5, 5, -3, 0] }
                  : { opacity: 1, y: 0 }
              }
              exit={{ opacity: 0, y: -4 }}
              transition={{ duration: 0.22 }}
              className={`font-terminal leading-none ${textColor}`}
              style={{
                fontSize: "1.3rem",
                textShadow: !isAlert && !isProfit
                  ? "0 0 16px hsla(148,100%,66%,1.0), 0 0 32px hsla(148,100%,66%,0.50)"
                  : isProfit
                  ? "0 0 16px hsla(38,96%,58%,0.95), 0 0 30px hsla(38,96%,58%,0.45)"
                  : "0 0 16px hsla(4,78%,58%,0.95), 0 0 28px hsla(4,78%,58%,0.40)",
              }}
            >
              {KAOMOJI[mood]}
            </motion.div>
          </AnimatePresence>

          {/* Status message */}
          <AnimatePresence mode="wait">
            <motion.span
              key={`${mood}-${msgIndex}`}
              initial={{ opacity: 0, x: -5 }}
              animate={{ opacity: 0.75, x: 0 }}
              exit={{ opacity: 0 }}
              transition={{ duration: 0.24, delay: 0.08 }}
              className={`font-terminal text-[10px] tracking-[0.14em] uppercase opacity-90 ${labelColor}`}
            >
              {currentMsg}
            </motion.span>
          </AnimatePresence>
        </div>
      </div>
    </motion.div>
  );
}
