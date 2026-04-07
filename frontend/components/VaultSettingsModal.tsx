"use client";

import { useState } from "react";
import { useWallet, useConnection } from "@solana/wallet-adapter-react";
import { PublicKey, Transaction } from "@solana/web3.js";
import { PROGRAM_ID, RISK_PROFILES } from "@/lib/constants";
import { getVaultPda, getInstructionDiscriminator } from "@/lib/solana";
import { X, Loader2, CheckCircle2, AlertTriangle } from "lucide-react";

interface Props {
  currentProfile: string;
  currentDrawdownBps: number;
  isCircuitBroken: boolean;
  autoCompound?: boolean;
  onClose: () => void;
  onSuccess: () => void;
  vaultPubkey: string;
}

export default function VaultSettingsModal({
  currentProfile, currentDrawdownBps, isCircuitBroken, autoCompound = false, onClose, onSuccess, vaultPubkey,
}: Props) {
  const { publicKey, signTransaction } = useWallet();
  const { connection } = useConnection();
  const clean = currentProfile.replace(/[{}]/g, "").replace("RiskProfile.", "");
  const [selectedProfile, setSelectedProfile] = useState(clean);
  const [drawdownBps, setDrawdownBps] = useState(currentDrawdownBps);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState(false);
  const [tab, setTab] = useState<"config" | "compound" | "reset">(isCircuitBroken ? "reset" : "config");
  const [compoundEnabled, setCompoundEnabled] = useState(autoCompound);

  const selData = RISK_PROFILES.find((p) => p.id === selectedProfile);

  async function handleUpdateConfig() {
    if (!publicKey || !signTransaction) return;
    setLoading(true); setError(null);
    try {
      const programId = new PublicKey(PROGRAM_ID);
      const vaultPda = new PublicKey(vaultPubkey);
      const disc = await getInstructionDiscriminator("update_vault_config");
      const profileIdx = RISK_PROFILES.findIndex((p) => p.id === selectedProfile);
      const buf = Buffer.alloc(3);
      buf.writeUInt8(profileIdx, 0);
      buf.writeUInt16LE(drawdownBps, 1);
      const data = Buffer.concat([disc, buf]);
      const { blockhash } = await connection.getLatestBlockhash();
      const tx = new Transaction({ recentBlockhash: blockhash, feePayer: publicKey });
      tx.add({ programId, keys: [
        { pubkey: vaultPda, isSigner: false, isWritable: true },
        { pubkey: publicKey, isSigner: true, isWritable: false },
      ], data });
      const signed = await signTransaction(tx);
      const sig = await connection.sendRawTransaction(signed.serialize());
      await connection.confirmTransaction(sig, "confirmed");
      setSuccess(true);
      setTimeout(() => { onSuccess(); onClose(); }, 1500);
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "Transaction failed");
    } finally { setLoading(false); }
  }

  async function handleToggleAutoCompound() {
    if (!publicKey || !signTransaction) return;
    setLoading(true); setError(null);
    try {
      const programId = new PublicKey(PROGRAM_ID);
      const [vaultPda] = getVaultPda(publicKey);
      const disc = await getInstructionDiscriminator("set_auto_compound");
      const buf = Buffer.alloc(1);
      buf.writeUInt8(compoundEnabled ? 0 : 1, 0);
      const data = Buffer.concat([disc, buf]);
      const { blockhash } = await connection.getLatestBlockhash();
      const tx = new Transaction({ recentBlockhash: blockhash, feePayer: publicKey });
      tx.add({ programId, keys: [
        { pubkey: vaultPda, isSigner: false, isWritable: true },
        { pubkey: publicKey, isSigner: true, isWritable: false },
      ], data });
      const signed = await signTransaction(tx);
      const sig = await connection.sendRawTransaction(signed.serialize());
      await connection.confirmTransaction(sig, "confirmed");
      setCompoundEnabled(!compoundEnabled);
      setSuccess(true);
      setTimeout(() => { onSuccess(); onClose(); }, 1500);
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "Transaction failed");
    } finally { setLoading(false); }
  }

  async function handleResetCircuitBreaker() {
    if (!publicKey || !signTransaction) return;
    setLoading(true); setError(null);
    try {
      const programId = new PublicKey(PROGRAM_ID);
      const [vaultPda] = getVaultPda(publicKey);
      const disc = await getInstructionDiscriminator("reset_circuit_breaker");
      const { blockhash } = await connection.getLatestBlockhash();
      const tx = new Transaction({ recentBlockhash: blockhash, feePayer: publicKey });
      tx.add({ programId, keys: [
        { pubkey: vaultPda, isSigner: false, isWritable: true },
        { pubkey: publicKey, isSigner: true, isWritable: false },
      ], data: disc });
      const signed = await signTransaction(tx);
      const sig = await connection.sendRawTransaction(signed.serialize());
      await connection.confirmTransaction(sig, "confirmed");
      setSuccess(true);
      setTimeout(() => { onSuccess(); onClose(); }, 1500);
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "Transaction failed");
    } finally { setLoading(false); }
  }

  return (
    <div className="fixed inset-0 bg-black/70 backdrop-blur-sm flex items-center justify-center z-50 p-4">
      <div className="bg-card border border-border rounded-2xl w-full max-w-md p-6">
        <div className="flex items-center justify-between mb-6">
          <h2 className="text-lg font-semibold">Vault Settings</h2>
          <button onClick={onClose} className="text-muted-foreground hover:text-foreground"><X className="w-5 h-5" /></button>
        </div>

        {success ? (
          <div className="text-center py-8">
            <CheckCircle2 className="w-12 h-12 text-[#14f195] mx-auto mb-3" />
            <p className="font-medium">{tab === "reset" ? "Circuit breaker reset" : "Settings updated"}</p>
          </div>
        ) : (
          <>
            <div className="flex gap-2 mb-5">
              <button onClick={() => setTab("config")}
                className={`flex-1 py-2 rounded-lg text-xs font-medium transition-colors ${tab === "config" ? "bg-[#9945ff]/20 text-[#9945ff] border border-[#9945ff]/40" : "bg-secondary/50 text-muted-foreground"}`}>
                Risk Profile
              </button>
              <button onClick={() => setTab("compound")}
                className={`flex-1 py-2 rounded-lg text-xs font-medium transition-colors ${tab === "compound" ? "bg-[#14f195]/20 text-[#14f195] border border-[#14f195]/40" : "bg-secondary/50 text-muted-foreground"}`}>
                Auto-Compound
              </button>
              {isCircuitBroken && (
                <button onClick={() => setTab("reset")}
                  className={`flex-1 py-2 rounded-lg text-xs font-medium transition-colors ${tab === "reset" ? "bg-red-500/20 text-red-400 border border-red-500/40" : "bg-secondary/50 text-muted-foreground"}`}>
                  Reset CB
                </button>
              )}
            </div>

            {tab === "config" ? (
              <>
                <div className="space-y-3 mb-5">
                  {RISK_PROFILES.map((p) => (
                    <button key={p.id} onClick={() => { setSelectedProfile(p.id); setDrawdownBps(p.defaultDrawdown); }}
                      className={"w-full text-left p-3 rounded-xl border transition-all " + (selectedProfile === p.id ? "border-[#9945ff] bg-[#9945ff]/10" : "border-border bg-secondary/30")}>
                      <div className="flex items-center gap-2 mb-0.5">
                        <div className="w-2 h-2 rounded-full" style={{ background: p.color }} />
                        <span className="font-medium text-sm">{p.label}</span>
                      </div>
                      <p className="text-xs text-muted-foreground">{p.description}</p>
                    </button>
                  ))}
                </div>
                <div className="mb-5">
                  <label className="text-sm font-medium mb-2 block">
                    Max Drawdown: <span className="text-[#14f195]">{(drawdownBps / 100).toFixed(0)}%</span>
                  </label>
                  <input type="range" min={selData?.defaultDrawdown || 500} max={5000} step={100}
                    value={drawdownBps} onChange={(e) => setDrawdownBps(Number(e.target.value))}
                    className="w-full accent-[#9945ff]" />
                </div>
                {error && <p className="text-sm text-red-400 mb-4 p-3 bg-red-400/10 rounded-lg">{error}</p>}
                <button onClick={handleUpdateConfig} disabled={loading}
                  className="w-full py-3 rounded-xl font-semibold text-sm bg-gradient-to-r from-[#9945ff] to-[#14f195] text-black hover:opacity-90 disabled:opacity-50 flex items-center justify-center gap-2">
                  {loading ? <><Loader2 className="w-4 h-4 animate-spin" />Updating...</> : "Update Settings"}
                </button>
              </>
            ) : tab === "compound" ? (
              <>
                <div className="bg-[#14f195]/5 border border-[#14f195]/20 rounded-xl p-4 mb-5">
                  <p className="text-sm font-medium text-[#14f195] mb-2">Auto-Compound</p>
                  <p className="text-xs text-muted-foreground">
                    When enabled, the AI agent automatically reinvests your vault profits back into the vault
                    instead of accumulating idle SOL. A 10% performance fee is deducted on compounded profits.
                  </p>
                </div>
                <div className="flex items-center justify-between bg-secondary/30 rounded-xl p-4 mb-5">
                  <div>
                    <p className="text-sm font-medium">Auto-Compound</p>
                    <p className="text-xs text-muted-foreground mt-0.5">
                      {compoundEnabled ? "Currently enabled" : "Currently disabled"}
                    </p>
                  </div>
                  <button
                    onClick={handleToggleAutoCompound}
                    disabled={loading}
                    className={"relative inline-flex h-7 w-12 items-center rounded-full transition-colors " +
                      (compoundEnabled ? "bg-[#14f195]" : "bg-secondary")}
                  >
                    <span className={"inline-block h-5 w-5 rounded-full bg-white shadow-sm transform transition-transform " +
                      (compoundEnabled ? "translate-x-6" : "translate-x-1")} />
                  </button>
                </div>
                {error && <p className="text-sm text-red-400 mb-4 p-3 bg-red-400/10 rounded-lg">{error}</p>}
              </>
            ) : (
              <>
                <div className="bg-yellow-400/10 border border-yellow-400/30 rounded-xl p-4 mb-5">
                  <div className="flex items-start gap-2">
                    <AlertTriangle className="w-4 h-4 text-yellow-400 mt-0.5 shrink-0" />
                    <div className="text-xs text-muted-foreground">
                      <p className="font-medium text-yellow-400 mb-1">Reset Circuit Breaker</p>
                      <p>This re-enables AI trading for your vault. The peak value will be reset to current value. Only do this if you understand the risk.</p>
                    </div>
                  </div>
                </div>
                {error && <p className="text-sm text-red-400 mb-4 p-3 bg-red-400/10 rounded-lg">{error}</p>}
                <button onClick={handleResetCircuitBreaker} disabled={loading}
                  className="w-full py-3 rounded-xl font-semibold text-sm bg-red-500/80 hover:bg-red-500 text-white disabled:opacity-50 flex items-center justify-center gap-2">
                  {loading ? <><Loader2 className="w-4 h-4 animate-spin" />Resetting...</> : "Reset Circuit Breaker"}
                </button>
              </>
            )}
          </>
        )}
      </div>
    </div>
  );
}
