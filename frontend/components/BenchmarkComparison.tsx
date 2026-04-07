"use client";

import { useState, useEffect } from "react";
import { api, BenchmarkData } from "@/lib/api";
import { Loader2, TrendingUp } from "lucide-react";

interface Props {
  vaultApy: number;
}

export default function BenchmarkComparison({ vaultApy }: Props) {
  const [benchmarks, setBenchmarks] = useState<BenchmarkData | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    api.getBenchmarks()
      .then(setBenchmarks)
      .catch(() => {})
      .finally(() => setLoading(false));
  }, []);

  // build comparison rows: kaovault + dynamic defi yields + static references
  const rows: { name: string; apy: number; color: string; highlight: boolean }[] = [
    { name: "KaoVault (your vault)", apy: vaultApy, color: "#14f195", highlight: true },
  ];

  if (benchmarks) {
    // add top protocol yields
    for (const p of benchmarks.protocols) {
      if (p.strategy.toLowerCase().includes("staking") || p.strategy.toLowerCase().includes("sol lending")) {
        rows.push({
          name: `${p.name} — ${p.strategy}`,
          apy: p.apy,
          color: "#9945ff",
          highlight: false,
        });
      }
    }
  } else {
    // fallback while loading
    rows.push({ name: "Marinade mSOL staking", apy: 0, color: "#9945ff", highlight: false });
  }

  rows.push(
    { name: "US T-Bill (risk-free)", apy: 4.5, color: "#666", highlight: false },
    { name: "Bank savings (avg)", apy: 0.5, color: "#444", highlight: false },
  );

  return (
    <div className="bg-card border border-border rounded-2xl p-5 sm:p-6">
      <div className="flex items-center justify-between mb-4">
        <h3 className="font-semibold">Benchmark Comparison</h3>
        {loading && <Loader2 className="w-4 h-4 animate-spin text-muted-foreground" />}
        {benchmarks && (
          <span className="text-[10px] text-muted-foreground">
            Live data · {new Date(benchmarks.timestamp * 1000).toLocaleTimeString()}
          </span>
        )}
      </div>
      <div className="space-y-3">
        {rows.map(({ name, apy, color, highlight }) => (
          <div key={name} className={"flex items-center justify-between py-2 " + (highlight ? "bg-[#14f195]/5 rounded-lg px-3 -mx-1" : "")}>
            <span className={"text-sm " + (highlight ? "font-semibold" : "text-muted-foreground")}>{name}</span>
            <div className="flex items-center gap-3">
              <div className="w-24 h-2 bg-secondary rounded-full overflow-hidden">
                <div className="h-full rounded-full transition-all duration-500" style={{ width: `${Math.min(100, Math.max(0, apy * 3))}%`, background: color }} />
              </div>
              <span className="text-sm font-semibold tabular-nums w-16 text-right" style={{ color }}>
                {apy.toFixed(1)}%
              </span>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
