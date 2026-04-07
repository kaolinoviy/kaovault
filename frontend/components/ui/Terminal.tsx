"use client";

import { motion } from "framer-motion";

/* ─── TerminalPrompt ─────────────────────────────────────── */
interface TerminalPromptProps {
  children: React.ReactNode;
  className?: string;
  animated?: boolean;
  path?: string;
}

export function TerminalPrompt({
  children,
  className = "",
  animated = true,
  path = "~/kaovault",
}: TerminalPromptProps) {
  return (
    <div className={`font-terminal text-xs ${className}`}>
      <span className="text-[hsl(var(--phosphor-dim))]">{path} </span>
      <span className="text-[hsl(var(--phosphor-dim))] opacity-60">» </span>
      {animated ? (
        <motion.span
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          transition={{ duration: 0.4 }}
          className="text-[hsl(var(--foreground))]"
        >
          {children}
        </motion.span>
      ) : (
        <span className="text-[hsl(var(--foreground))]">{children}</span>
      )}
    </div>
  );
}

/* ─── GlitchText ─────────────────────────────────────────── */
interface GlitchTextProps {
  text: string;
  className?: string;
  as?: "h1" | "h2" | "h3" | "h4" | "span" | "p";
}

export function GlitchText({ text, className = "", as: Component = "span" }: GlitchTextProps) {
  return (
    <Component className={`glitch-hover ${className}`} data-text={text}>
      {text}
    </Component>
  );
}

/* ─── KaomojiStatus ──────────────────────────────────────── */
interface KaomojiStatusProps {
  mood: "happy" | "neutral" | "warning" | "danger" | "thinking" | "profit" | "loss";
  size?: "sm" | "md" | "lg";
  showLabel?: boolean;
  className?: string;
}

const KAOMOJI_MAP = {
  happy:    { emoji: "( ´• ω •`)", label: "Operational", phosphor: true,  redAlert: false },
  neutral:  { emoji: "( ⌐■_■ )",   label: "Monitoring",  phosphor: false, redAlert: false },
  warning:  { emoji: "(ಠ_ಠ)",       label: "Caution",     phosphor: false, redAlert: false },
  danger:   { emoji: "(╯°□°）╯",   label: "Alert",       phosphor: false, redAlert: true  },
  thinking: { emoji: "(｡•̀ᴗ-)",    label: "Analyzing",   phosphor: true,  redAlert: false },
  profit:   { emoji: "ヽ(＾Д＾)ﾉ", label: "Profitable",  phosphor: true,  redAlert: false },
  loss:     { emoji: "(；′⌒`)",     label: "Drawdown",    phosphor: false, redAlert: true  },
};

const SIZE_MAP = {
  sm: "text-xs gap-1.5 px-2 py-1",
  md: "text-sm gap-2 px-3 py-1.5",
  lg: "text-base gap-2.5 px-4 py-2",
};

export function KaomojiStatus({
  mood,
  size = "md",
  showLabel = true,
  className = "",
}: KaomojiStatusProps) {
  const { emoji, label, phosphor, redAlert } = KAOMOJI_MAP[mood];
  const textColor = redAlert
    ? "text-[hsl(var(--accent-red))]"
    : phosphor
    ? "text-[hsl(var(--phosphor))]"
    : "text-[hsl(var(--muted-foreground))]";
  const borderColor = redAlert
    ? "border-[hsla(4,75%,57%,0.3)]"
    : "border-[hsla(148,76%,42%,0.18)]";

  return (
    <motion.div
      initial={{ opacity: 0, scale: 0.95 }}
      animate={{ opacity: 1, scale: 1 }}
      className={`inline-flex items-center font-terminal border ${borderColor} bg-[hsl(var(--bg-surface))] ${SIZE_MAP[size]} ${textColor} ${className}`}
    >
      <span>{emoji}</span>
      {showLabel && (
        <span className="text-[hsl(var(--muted-foreground))] text-[0.65em] uppercase tracking-widest">
          {label}
        </span>
      )}
    </motion.div>
  );
}

/* ─── StatusBadge ────────────────────────────────────────── */
interface StatusBadgeProps {
  status: "online" | "offline" | "warning" | "error";
  text: string;
  className?: string;
}

export function StatusBadge({ status, text, className = "" }: StatusBadgeProps) {
  const styles = {
    online:  { dot: "bg-[hsl(var(--phosphor))]",           text: "text-[hsl(var(--phosphor))]",           border: "border-[hsla(148,76%,42%,0.25)]",  pulse: true  },
    offline: { dot: "bg-[hsl(var(--muted-foreground))]",   text: "text-[hsl(var(--muted-foreground))]",   border: "border-[hsl(var(--border))]",        pulse: false },
    warning: { dot: "bg-[hsl(var(--accent-yellow))]",       text: "text-[hsl(var(--accent-yellow))]",       border: "border-[hsla(45,90%,55%,0.25)]",     pulse: false },
    error:   { dot: "bg-[hsl(var(--accent-red))]",          text: "text-[hsl(var(--accent-red))]",          border: "border-[hsla(4,75%,57%,0.25)]",      pulse: false },
  };
  const s = styles[status];

  return (
    <span className={`inline-flex items-center gap-2 px-3 py-1 text-xs font-terminal border ${s.border} ${s.text} ${className}`}>
      <span className={`w-1.5 h-1.5 rounded-full ${s.dot} ${s.pulse ? "animate-pulse" : ""}`} />
      {text}
    </span>
  );
}

/* ─── TerminalCard ───────────────────────────────────────── */
interface TerminalCardProps {
  children: React.ReactNode;
  className?: string;
  title?: string;
  icon?: React.ReactNode;
  glow?: boolean;
}

export function TerminalCard({ children, className = "", title, icon, glow = false }: TerminalCardProps) {
  return (
    <div className={`terminal-card ${glow ? "glow-subtle" : ""} ${className}`}>
      {(title || icon) && (
        <div className="flex items-center gap-2 mb-4 pb-3 border-b border-[hsl(var(--border))]">
          {icon && <span className="text-[hsl(var(--phosphor))]">{icon}</span>}
          {title && (
            <h3 className="font-terminal text-[10px] uppercase tracking-[0.2em] text-[hsl(var(--phosphor-dim))]">
              {title}
            </h3>
          )}
        </div>
      )}
      {children}
    </div>
  );
}

/* ─── CommandButton ──────────────────────────────────────── */
interface CommandButtonProps {
  children: React.ReactNode;
  onClick?: () => void;
  variant?: "primary" | "secondary" | "danger";
  className?: string;
  disabled?: boolean;
}

export function CommandButton({
  children,
  onClick,
  variant = "secondary",
  className = "",
  disabled = false,
}: CommandButtonProps) {
  const cls = {
    primary:   "btn-primary",
    secondary: "btn-secondary",
    danger:    "btn-danger",
  }[variant];

  return (
    <button
      onClick={onClick}
      disabled={disabled}
      className={`inline-flex items-center gap-2 ${cls} ${disabled ? "opacity-40 cursor-not-allowed" : ""} ${className}`}
    >
      {children}
    </button>
  );
}

/* ─── CodeBlock ──────────────────────────────────────────── */
interface CodeBlockProps {
  code: string;
  language?: string;
  className?: string;
}

export function CodeBlock({ code, language = "bash", className = "" }: CodeBlockProps) {
  return (
    <div className={`panel p-4 font-terminal text-xs overflow-x-auto ${className}`}>
      <div className="flex items-center gap-2 mb-3 text-[hsl(var(--phosphor-dim))]">
        <span className="uppercase tracking-widest text-[9px]">{language}</span>
        <div className="flex-1 h-px bg-[hsl(var(--border))]" />
      </div>
      <pre className="text-[hsl(var(--phosphor))]">{code}</pre>
    </div>
  );
}
