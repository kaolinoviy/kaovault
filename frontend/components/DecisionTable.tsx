"use client";

import { Decision } from "@/lib/api";
import { explorerUrl, bpsToPercent } from "@/lib/solana";
import { format } from "date-fns";
import { CheckCircle2, XCircle, ExternalLink, Shield } from "lucide-react";

interface Props {
  decisions: Decision[];
}

function ConfidenceBar({ value }: { value: number }) {
  const color = value >= 70 ? "#14f195" : value >= 50 ? "#f97316" : "#ef4444";
  return (
    <div className="flex items-center gap-2">
      <div className="w-16 h-1.5 bg-secondary rounded-full overflow-hidden">
        <div
          className="h-full rounded-full transition-all"
          style={{ width: value + "%", background: color }}
        />
      </div>
      <span className="text-xs tabular-nums" style={{ color }}>{value}</span>
    </div>
  );
}

function TxLink({ sig }: { sig: string }) {
  return (
    <a
      href={explorerUrl(sig)}
      target="_blank"
      rel="noopener noreferrer"
      className="text-[#9945ff] hover:text-[#14f195] transition-colors"
    >
      <ExternalLink className="w-3 h-3" />
    </a>
  );
}

export default function DecisionTable({ decisions }: Props) {
  if (!decisions.length) {
    return (
      <div className="text-center py-12 text-muted-foreground text-sm">
        No decisions recorded yet. The AI agent will start making decisions once you deposit SOL.
      </div>
    );
  }

  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm">
        <thead>
          <tr className="border-b border-border">
            {["#", "Hash", "Allocation", "Confidence", "SOL Price", "Status", "On-chain", "Time"].map((h) => (
              <th key={h} className="text-left pb-3 pr-4 text-xs font-medium text-muted-foreground">
                {h}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {decisions.map((d) => (<>
            <tr key={d.id} className="border-b border-border/50 hover:bg-accent/30 transition-colors">
              <td className="py-3 pr-4 tabular-nums text-muted-foreground">{d.sequence}</td>
              <td className="py-3 pr-4">
                <code className="text-xs text-[#14f195] font-mono">
                  {d.decision_hash.slice(0, 12)}...
                </code>
              </td>
              <td className="py-3 pr-4">
                <div className="flex items-center gap-1 text-xs">
                  <span className="text-[#14f195]">{bpsToPercent(d.staking_bps)}S</span>
                  <span className="text-muted-foreground">/</span>
                  <span className="text-[#9945ff]">{bpsToPercent(d.lending_bps)}L</span>
                  <span className="text-muted-foreground">/</span>
                  <span className="text-[#f97316]">{bpsToPercent(d.trading_bps)}T</span>
                </div>
              </td>
              <td className="py-3 pr-4">
                <ConfidenceBar value={d.confidence_score} />
              </td>
              <td className="py-3 pr-4 tabular-nums text-muted-foreground">
                ${d.sol_price_usd.toFixed(2)}
              </td>
              <td className="py-3 pr-4">
                {d.safe_mode_triggered ? (
                  <span className="inline-flex items-center gap-1 text-xs text-yellow-400">
                    <Shield className="w-3 h-3" />
                    Safe
                  </span>
                ) : (
                  <span className="text-xs text-muted-foreground">Normal</span>
                )}
              </td>
              <td className="py-3 pr-4">
                <div className="flex items-center gap-1.5">
                  {d.on_chain_submitted ? (
                    <CheckCircle2 className="w-3.5 h-3.5 text-[#14f195]" />
                  ) : (
                    <XCircle className="w-3.5 h-3.5 text-muted-foreground" />
                  )}
                  {d.submit_tx_sig && <TxLink sig={d.submit_tx_sig} />}
                </div>
              </td>
              <td className="py-3 text-xs text-muted-foreground tabular-nums">
                {d.created_at ? format(new Date(d.created_at), "MM/dd HH:mm") : "—"}
              </td>
            </tr>
            {d.market_snapshot?.reasoning && (
                <tr key={`${d.id}-reasoning`} className="border-b border-border/50 bg-[#9945ff]/5">
                    <td colSpan={8} className="py-2.5 px-4 text-xs">
                        <span className="font-semibold text-[#14f195]">AI Reason: </span>
                        <span className="text-muted-foreground italic">"{d.market_snapshot.reasoning}"</span>
                    </td>
                </tr>
            )}
          </>))}
        </tbody>
      </table>
    </div>
  );
}
