"use client";

import { useState } from "react";
import { useWallet, useConnection } from "@solana/wallet-adapter-react";
import { PublicKey, Transaction, SystemProgram } from "@solana/web3.js";
import { PROGRAM_ID, RISK_PROFILES } from "@/lib/constants";
import { getVaultPda, getAgentPda, getInstructionDiscriminator } from "@/lib/solana";
import { X, Loader2, CheckCircle2 } from "lucide-react";

interface Props {
  onClose: () => void;
  onSuccess: () => void;
}

export default function CreateVaultModal({ onClose, onSuccess }: Props) {
  const { publicKey, signTransaction } = useWallet();
  const { connection } = useConnection();
  const [selectedProfile, setSelectedProfile] = useState("Balanced");
  const [drawdownBps, setDrawdownBps] = useState(1000);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState(false);

  const selectedProfileData = RISK_PROFILES.find((p) => p.id === selectedProfile)!;

  async function handleCreate() {
    if (!publicKey || !signTransaction) return;
    setLoading(true);
    setError(null);

    try {
      const programId = new PublicKey(PROGRAM_ID);
      const [agentPda] = getAgentPda();

      // find the next available vault index (0, 1, or 2) by checking which pdas exist
      let vaultIndex = 0;
      for (let i = 0; i < 3; i++) {
        const [candidatePda] = getVaultPda(publicKey, i);
        const info = await connection.getAccountInfo(candidatePda);
        if (!info) {
          vaultIndex = i;
          break;
        }
        if (i === 2) throw new Error("Maximum 3 vaults reached for this wallet");
      }

      const [vaultPda] = getVaultPda(publicKey, vaultIndex);
      const discriminator = await getInstructionDiscriminator("initialize_vault");
      const profileIndex = RISK_PROFILES.findIndex((p) => p.id === selectedProfile);
      const riskProfileBuf = Buffer.alloc(1);
      riskProfileBuf.writeUInt8(profileIndex);
      const drawdownBuf = Buffer.alloc(2);
      drawdownBuf.writeUInt16LE(drawdownBps);
      const vaultIndexBuf = Buffer.alloc(1);
      vaultIndexBuf.writeUInt8(vaultIndex);
      const data = Buffer.concat([discriminator, riskProfileBuf, drawdownBuf, vaultIndexBuf]);

      const { blockhash } = await connection.getLatestBlockhash();
      const tx = new Transaction({ recentBlockhash: blockhash, feePayer: publicKey });

      tx.add({
        programId,
        keys: [
          { pubkey: vaultPda, isSigner: false, isWritable: true },
          { pubkey: agentPda, isSigner: false, isWritable: false },
          { pubkey: publicKey, isSigner: true, isWritable: true },
          { pubkey: SystemProgram.programId, isSigner: false, isWritable: false },
        ],
        data,
      });

      const signed = await signTransaction(tx);
      const sig = await connection.sendRawTransaction(signed.serialize());
      await connection.confirmTransaction(sig, "confirmed");

      setSuccess(true);
      setTimeout(() => { onSuccess(); onClose(); }, 1500);
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "Transaction failed");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="fixed inset-0 bg-black/70 backdrop-blur-sm flex items-center justify-center z-50 p-4">
      <div className="bg-card border border-border rounded-2xl w-full max-w-md p-6">
        <div className="flex items-center justify-between mb-6">
          <h2 className="text-lg font-semibold">Create Vault</h2>
          <button onClick={onClose} className="text-muted-foreground hover:text-foreground">
            <X className="w-5 h-5" />
          </button>
        </div>

        {success ? (
          <div className="text-center py-8">
            <CheckCircle2 className="w-12 h-12 text-[#14f195] mx-auto mb-3" />
            <p className="font-medium">Vault created successfully</p>
          </div>
        ) : (
          <>
            <p className="text-sm text-muted-foreground mb-5">
              Choose a risk profile. The AI agent will keep allocations within these bounds at all times.
            </p>

            <div className="space-y-3 mb-6">
              {RISK_PROFILES.map((profile) => (
                <button
                  key={profile.id}
                  onClick={() => { setSelectedProfile(profile.id); setDrawdownBps(profile.defaultDrawdown); }}
                  className={"w-full text-left p-4 rounded-xl border transition-all " + (selectedProfile === profile.id ? "border-[#9945ff] bg-[#9945ff]/10" : "border-border hover:border-border/80 bg-secondary/30")}
                >
                  <div className="flex items-center gap-2 mb-1">
                    <div className="w-2.5 h-2.5 rounded-full" style={{ background: profile.color }} />
                    <span className="font-medium text-sm">{profile.label}</span>
                  </div>
                  <p className="text-xs text-muted-foreground">{profile.description}</p>
                </button>
              ))}
            </div>

            <div className="mb-6">
              <label className="text-sm font-medium mb-2 block">
                Max Drawdown Limit:{" "}
                <span className="text-[#14f195]">{(drawdownBps / 100).toFixed(0)}%</span>
              </label>
              <input
                type="range"
                min={selectedProfileData.defaultDrawdown}
                max={5000}
                step={100}
                value={drawdownBps}
                onChange={(e) => setDrawdownBps(Number(e.target.value))}
                className="w-full accent-[#9945ff]"
              />
              <div className="flex justify-between text-xs text-muted-foreground mt-1">
                <span>Conservative</span>
                <span>Aggressive</span>
              </div>
            </div>

            {error && (
              <p className="text-sm text-red-400 mb-4 p-3 bg-red-400/10 rounded-lg">{error}</p>
            )}

            <button
              onClick={handleCreate}
              disabled={loading}
              className="w-full py-3 rounded-xl font-semibold text-sm bg-gradient-to-r from-[#9945ff] to-[#14f195] text-black hover:opacity-90 transition-opacity disabled:opacity-50 flex items-center justify-center gap-2"
            >
              {loading ? (
                <>
                  <Loader2 className="w-4 h-4 animate-spin" />
                  Creating vault...
                </>
              ) : (
                "Create Vault"
              )}
            </button>
          </>
        )}
      </div>
    </div>
  );
}
