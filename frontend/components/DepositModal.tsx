"use client";

import { useState } from "react";
import { useWallet, useConnection } from "@solana/wallet-adapter-react";
import { PublicKey, Transaction, SystemProgram, LAMPORTS_PER_SOL } from "@solana/web3.js";
import { PROGRAM_ID } from "@/lib/constants";
import { getVaultPda, getInstructionDiscriminator } from "@/lib/solana";
import { X, Loader2, CheckCircle2, AlertTriangle } from "lucide-react";

interface Props {
  onClose: () => void;
  onSuccess: () => void;
  vaultPubkey: string;
}

export default function DepositModal({ onClose, onSuccess, vaultPubkey }: Props) {
  const { publicKey, signTransaction } = useWallet();
  const { connection } = useConnection();
  const [amount, setAmount] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState(false);

  const amountLamports = parseFloat(amount || "0") * LAMPORTS_PER_SOL;
  const isValid = amountLamports >= 1_000_000 && !isNaN(amountLamports);

  async function handleDeposit() {
    if (!publicKey || !signTransaction || !isValid) return;
    setLoading(true);
    setError(null);

    try {
      const programId = new PublicKey(PROGRAM_ID);
      const vaultPda = new PublicKey(vaultPubkey);

      const discriminator = await getInstructionDiscriminator("deposit");
      const amountBuf = Buffer.alloc(8);
      amountBuf.writeBigUInt64LE(BigInt(Math.floor(amountLamports)));
      const data = Buffer.concat([discriminator, amountBuf]);

      const { blockhash } = await connection.getLatestBlockhash();
      const tx = new Transaction({ recentBlockhash: blockhash, feePayer: publicKey });

      tx.add({
        programId,
        keys: [
          { pubkey: vaultPda, isSigner: false, isWritable: true },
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
      <div className="bg-card border border-border rounded-2xl w-full max-w-sm p-6">
        <div className="flex items-center justify-between mb-6">
          <h2 className="text-lg font-semibold">Deposit SOL</h2>
          <button onClick={onClose} className="text-muted-foreground hover:text-foreground">
            <X className="w-5 h-5" />
          </button>
        </div>

        {success ? (
          <div className="text-center py-8">
            <CheckCircle2 className="w-12 h-12 text-[#14f195] mx-auto mb-3" />
            <p className="font-medium">Deposit confirmed</p>
            <p className="text-sm text-muted-foreground mt-1">AI agent will allocate on next cycle</p>
          </div>
        ) : (
          <>
            <div className="mb-2">
              <label className="text-sm font-medium block mb-2">Amount (SOL)</label>
              <div className="relative">
                <input
                  type="number"
                  min="0.001"
                  step="0.001"
                  placeholder="0.00"
                  value={amount}
                  onChange={(e) => setAmount(e.target.value)}
                  className="w-full bg-secondary border border-border rounded-xl px-4 py-3 text-sm focus:outline-none focus:ring-1 focus:ring-[#9945ff] pr-16"
                />
                <span className="absolute right-4 top-1/2 -translate-y-1/2 text-sm text-muted-foreground font-medium">
                  SOL
                </span>
              </div>
            </div>

            <div className="flex gap-2 mb-5">
              {[0.1, 0.5, 1, 2].map((v) => (
                <button
                  key={v}
                  onClick={() => setAmount(String(v))}
                  className="flex-1 text-xs py-1.5 rounded-lg bg-secondary hover:bg-accent transition-colors"
                >
                  {v}
                </button>
              ))}
            </div>

            <div className="bg-secondary/50 rounded-xl p-3 mb-5 text-xs text-muted-foreground space-y-1">
              <div className="flex justify-between">
                <span>Min deposit</span>
                <span>0.001 SOL</span>
              </div>
              <div className="flex justify-between">
                <span>Withdraw anytime</span>
                <span className="text-[#14f195]">Guaranteed on-chain</span>
              </div>
            </div>

            {error && (
              <div className="flex items-start gap-2 text-sm text-red-400 mb-4 p-3 bg-red-400/10 rounded-lg">
                <AlertTriangle className="w-4 h-4 mt-0.5 shrink-0" />
                <span>{error}</span>
              </div>
            )}

            <button
              onClick={handleDeposit}
              disabled={loading || !isValid}
              className="w-full py-3 rounded-xl font-semibold text-sm bg-gradient-to-r from-[#9945ff] to-[#14f195] text-black hover:opacity-90 transition-opacity disabled:opacity-50 flex items-center justify-center gap-2"
            >
              {loading ? (
                <>
                  <Loader2 className="w-4 h-4 animate-spin" />
                  Depositing...
                </>
              ) : (
                "Deposit " + (amount || "0") + " SOL"
              )}
            </button>
          </>
        )}
      </div>
    </div>
  );
}
