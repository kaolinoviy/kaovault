import type { Metadata } from "next";
import { JetBrains_Mono, Space_Grotesk } from "next/font/google";
import "./globals.css";
import "@solana/wallet-adapter-react-ui/styles.css";
import SolanaProvider from "@/components/providers/SolanaProvider";
import { ToastProvider } from "@/components/ui/Toast";
import { KaomojiCompanion } from "@/components/ui/KaomojiCompanion";
import { LanguageProvider } from "@/components/providers/LanguageProvider";

const jetbrainsMono = JetBrains_Mono({
  subsets: ["latin"],
  variable: "--font-mono",
  display: "swap",
  weight: ["400", "500", "600", "700"],
});

const spaceGrotesk = Space_Grotesk({
  subsets: ["latin"],
  variable: "--font-display",
  display: "swap",
  weight: ["400", "500", "600", "700"],
});

export const metadata: Metadata = {
  title: "kaoVault — Autonomous Capital Allocation on Solana",
  description:
    "kaoVault is an AI-driven vault protocol on Solana. Capital is allocated autonomously across verified DeFi protocols using real-time ML inference. Every allocation decision is committed on-chain before execution.",
  openGraph: {
    title: "kaoVault",
    description: "Autonomous AI capital allocation. On-chain. Transparent.",
    type: "website",
  },
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="en" className={`dark ${jetbrainsMono.variable} ${spaceGrotesk.variable}`}>
      <body className={`${jetbrainsMono.className} antialiased`}>
        {/* ── background visual layers ── */}
        <div className="phosphor-grid" aria-hidden />
        <div className="dot-noise" aria-hidden />
        <div className="grain-noise" aria-hidden />
        <div className="center-bloom" aria-hidden />
        <div className="top-bloom" aria-hidden />
        <div className="vignette" aria-hidden />
        <div className="crt-overlay" aria-hidden />
        <div className="scanline-sweep" aria-hidden />

        <LanguageProvider>
          <SolanaProvider>
            <ToastProvider>
              {children}
              <KaomojiCompanion />
            </ToastProvider>
          </SolanaProvider>
        </LanguageProvider>
      </body>
    </html>
  );
}
