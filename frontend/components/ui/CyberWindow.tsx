"use client";

import { motion } from "framer-motion";
import { ReactNode } from "react";

interface CyberWindowProps {
  children: ReactNode;
  title?: string;
  className?: string;
  delay?: number;
  statusDot?: boolean;
  amber?: boolean;
  "data-text"?: string;
}

export function CyberWindow({
  children,
  title,
  className = "",
  delay = 0,
  statusDot = true,
  amber = false,
  "data-text": _dataText,
}: CyberWindowProps) {
  return (
    <motion.div
      initial={{ opacity: 0, y: 18 }}
      whileInView={{ opacity: 1, y: 0 }}
      viewport={{ once: true, margin: "-40px" }}
      transition={{ duration: 0.52, delay, ease: [0.23, 1, 0.32, 1] }}
      className={`panel relative group ${className}`}
    >
      {/* Bracket corner decorations */}
      <span className="bracket-tl" />
      <span className="bracket-tr" />
      <span className="bracket-bl" />
      <span className="bracket-br" />

      {/* Terminal chrome bar */}
      <div className="terminal-chrome">
        {/* Traffic-light decorative dots */}
        <div className="terminal-chrome-dots">
          <span style={{ background: "hsla(4,78%,60%,0.5)" }} />
          <span style={{ background: "hsla(45,90%,55%,0.5)" }} />
          <span style={{ background: "hsla(148,100%,60%,0.55)" }} />
        </div>

        {/* Thin separator */}
        <span className="flex-1 h-px bg-[hsla(148,100%,60%,0.08)]" />

        {title && (
          <div className="flex items-center gap-2">
            {statusDot && (
              <span className={amber ? "status-dot-amber shrink-0" : "status-dot shrink-0"} />
            )}
            <h3
              className={`font-terminal text-[9px] uppercase tracking-[0.24em] glitch-hover select-none ${
                amber
                  ? "text-[hsl(var(--amber-dim))]"
                  : "text-[hsl(var(--phosphor-dim))]"
              }`}
              data-text={title}
            >
              {title}
            </h3>
          </div>
        )}
      </div>

      <div className="relative z-10 p-5">
        {children}
      </div>

      {/* Top-edge phosphor bloom on hover */}
      <div className="absolute top-0 left-[10%] right-[10%] h-px opacity-0 group-hover:opacity-30 transition-opacity duration-500 pointer-events-none"
        style={{
          background: amber
            ? "hsl(var(--amber))"
            : "hsl(var(--phosphor))",
          boxShadow: amber
            ? "0 0 8px hsla(38,92%,56%,0.6)"
            : "0 0 10px hsla(148,100%,60%,0.65)",
        }}
      />
    </motion.div>
  );
}
