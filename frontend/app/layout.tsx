import type { Metadata } from "next";
import { Inter } from "next/font/google";
import "./globals.css";
import "@solana/wallet-adapter-react-ui/styles.css";
import SolanaProvider from "@/components/providers/SolanaProvider";
import { ToastProvider } from "@/components/ui/Toast";

const inter = Inter({ subsets: ["latin"] });

export const metadata: Metadata = {
  title: "KaoVault — Autonomous AI Asset Management",
  description:
    "AI-powered autonomous DeFi vault on Solana. Every decision is verifiable on-chain.",
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="en" className="dark">
      <body className={inter.className}>
        <SolanaProvider>
          <ToastProvider>{children}</ToastProvider>
        </SolanaProvider>
      </body>
    </html>
  );
}
