"use client";

import Link from "next/link";
import { Zap, ArrowLeft } from "lucide-react";

export default function NotFound() {
  return (
    <div className="min-h-screen bg-background flex items-center justify-center">
      <div className="text-center px-6">
        <div className="w-16 h-16 rounded-2xl bg-gradient-to-br from-[#9945ff] to-[#14f195] flex items-center justify-center mx-auto mb-6">
          <Zap className="w-8 h-8 text-white" />
        </div>
        <h1 className="text-6xl font-bold mb-4 bg-gradient-to-r from-[#9945ff] to-[#14f195] bg-clip-text text-transparent">
          404
        </h1>
        <p className="text-xl text-muted-foreground mb-8">
          This page doesn&apos;t exist on-chain or off-chain.
        </p>
        <Link
          href="/"
          className="inline-flex items-center gap-2 px-6 py-3 rounded-xl font-semibold text-sm bg-gradient-to-r from-[#9945ff] to-[#14f195] text-black hover:opacity-90 transition-opacity"
        >
          <ArrowLeft className="w-4 h-4" />
          Back to KaoVault
        </Link>
      </div>
    </div>
  );
}
