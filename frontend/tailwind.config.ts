import type { Config } from "tailwindcss";

const config: Config = {
  darkMode: ["class"],
  content: [
    "./pages/**/*.{ts,tsx}",
    "./components/**/*.{ts,tsx}",
    "./app/**/*.{ts,tsx}",
  ],
  theme: {
    extend: {
      colors: {
        border: "hsl(var(--border))",
        input: "hsl(var(--input))",
        ring: "hsl(var(--ring))",
        background: "hsl(var(--background))",
        foreground: "hsl(var(--foreground))",
        primary: {
          DEFAULT: "hsl(var(--primary))",
          foreground: "hsl(var(--primary-foreground))",
        },
        secondary: {
          DEFAULT: "hsl(var(--secondary))",
          foreground: "hsl(var(--secondary-foreground))",
        },
        muted: {
          DEFAULT: "hsl(var(--muted))",
          foreground: "hsl(var(--muted-foreground))",
        },
        accent: {
          DEFAULT: "hsl(var(--accent))",
          foreground: "hsl(var(--accent-foreground))",
        },
        card: {
          DEFAULT: "hsl(var(--card))",
          foreground: "hsl(var(--card-foreground))",
        },
        phosphor: {
          DEFAULT: "hsl(var(--phosphor))",
          bright:  "hsl(var(--phosphor-bright))",
          dim:     "hsl(var(--phosphor-dim))",
          faint:   "hsl(var(--phosphor-faint))",
        },
        amber: {
          DEFAULT: "hsl(var(--amber))",
          dim:     "hsl(var(--amber-dim))",
          faint:   "hsl(var(--amber-faint))",
        },
        terminal: {
          green: "hsl(var(--phosphor))",
          dim:   "hsl(var(--phosphor-dim))",
          dark:  "hsl(var(--bg-deep))",
        },
      },
      borderRadius: {
        lg: "0px",
        md: "0px",
        sm: "0px",
      },
      fontFamily: {
        terminal: ["JetBrains Mono", "Fira Code", "Courier New", "monospace"],
        display:  ["Space Grotesk", "system-ui", "sans-serif"],
      },
      animation: {
        "pulse-slow":        "pulse 3s ease-in-out infinite",
        "blink":             "blink 1.1s step-end infinite",
        "blink-slow":        "blink 2s step-end infinite",
        "fade-up":           "fade-up 0.5s ease-out forwards",
        "fade-up-delay":     "fade-up 0.5s ease-out 0.2s forwards",
        "flicker-in":        "flicker-in 0.6s ease-out forwards",
        "scanline":          "scanline 12s linear infinite",
        "crt-on":            "crt-on 1s cubic-bezier(0.23, 1, 0.32, 1) forwards",
        "pulse-glow":        "pulse-glow 2.4s ease-in-out infinite",
        "pulse-glow-amber":  "pulse-glow-amber 2.8s ease-in-out infinite",
        "ticker-scroll":     "ticker-scroll 40s linear infinite",
        "ticker-scroll-fast":"ticker-scroll 24s linear infinite",
        "data-flow":         "data-flow 2.4s ease-in-out infinite",
        "data-flow-slow":    "data-flow 4s ease-in-out infinite",
        "float-y":           "float-y 4s ease-in-out infinite",
        "float-y-slow":      "float-y 6.5s ease-in-out infinite",
        "hex-pulse":         "hex-pulse 10s ease-in-out infinite",
        "el-scan":           "el-scan 5s linear infinite",
        "border-march":      "border-march 3s linear infinite",
        "slide-in-left":     "slide-in-left 0.4s ease-out forwards",
        "slide-in-right":    "slide-in-right 0.4s ease-out forwards",
        "scale-in":          "scale-in 0.35s ease-out forwards",
        "matrix-drop":       "matrix-drop 3s linear infinite",
        "status-blink":      "status-blink 2.8s ease-in-out infinite",
        "shimmer":           "shimmer 2.5s linear infinite",
        "reveal-up":         "reveal-up 0.6s cubic-bezier(0.23, 1, 0.32, 1) forwards",
        "counter-up":        "counter-up 0.4s ease-out forwards",
        "phosphor-surge":    "phosphor-surge 9s ease-in-out infinite",
        "char-appear":       "char-appear 0.22s ease-out forwards",
        "border-glow-pulse": "border-glow-pulse 3.5s ease-in-out infinite",
        /* legacy */
        "crt-turn-on":       "crt-on 1s cubic-bezier(0.23, 1, 0.32, 1) forwards",
        "scanline-sweep":    "scanline-sweep 18s linear infinite",
      },
      keyframes: {
        "blink": {
          "0%, 49%":   { opacity: "1" },
          "50%, 100%": { opacity: "0" },
        },
        "fade-up": {
          "from": { opacity: "0", transform: "translateY(14px)" },
          "to":   { opacity: "1", transform: "translateY(0)" },
        },
        "flicker-in": {
          "0%":   { opacity: "0" },
          "8%":   { opacity: "0.85" },
          "10%":  { opacity: "0" },
          "18%":  { opacity: "1" },
          "20%":  { opacity: "0.55" },
          "28%":  { opacity: "1" },
          "100%": { opacity: "1" },
        },
        "scanline": {
          "0%":   { transform: "translateY(-100vh)" },
          "100%": { transform: "translateY(100vh)" },
        },
        "scanline-sweep": {
          "0%":   { transform: "translateY(-100vh)", opacity: "0" },
          "5%":   { opacity: "1" },
          "95%":  { opacity: "1" },
          "100%": { transform: "translateY(110vh)", opacity: "0" },
        },
        "crt-on": {
          "0%":   { transform: "scaleY(0.002) scaleX(1.08)", filter: "brightness(10) saturate(2)" },
          "20%":  { transform: "scaleY(0.004) scaleX(1.04)", filter: "brightness(4)" },
          "55%":  { transform: "scaleY(1.03)  scaleX(1)",    filter: "brightness(1.6)" },
          "75%":  { transform: "scaleY(0.985) scaleX(1)",    filter: "brightness(1.15)" },
          "88%":  { transform: "scaleY(1.008) scaleX(1)",    filter: "brightness(1.05)" },
          "100%": { transform: "scaleY(1)     scaleX(1)",    filter: "brightness(1)" },
        },
        "pulse-glow": {
          "0%, 100%": { opacity: "1" },
          "50%":      { opacity: "0.4" },
        },
        "pulse-glow-amber": {
          "0%, 100%": { opacity: "1" },
          "50%":      { opacity: "0.4" },
        },
        "ticker-scroll": {
          "0%":   { transform: "translateX(0)" },
          "100%": { transform: "translateX(-50%)" },
        },
        "data-flow": {
          "0%":   { opacity: "0", transform: "scaleX(0)", transformOrigin: "left" },
          "40%":  { opacity: "1", transform: "scaleX(1)", transformOrigin: "left" },
          "60%":  { opacity: "1", transform: "scaleX(1)", transformOrigin: "right" },
          "100%": { opacity: "0", transform: "scaleX(0)", transformOrigin: "right" },
        },
        "float-y": {
          "0%, 100%": { transform: "translateY(0)" },
          "50%":      { transform: "translateY(-6px)" },
        },
        "hex-pulse": {
          "0%, 100%": { opacity: "0.5" },
          "50%":      { opacity: "1" },
        },
      },
    },
  },
  plugins: [],
};

export default config;
