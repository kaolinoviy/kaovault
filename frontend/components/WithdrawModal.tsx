"use client";

import { useState } from "react";
import { useWallet, useConnection } from "@solana/wallet-adapter-react";
import { PublicKey, Transaction } from "@solana/web3.js";
import { PROGRAM_ID, LAMPORTS_PER_SOL } from "@/lib/constants";
import { getVaultPda, getInstructionDiscriminator } from "@/lib/solana";
import { X, Loader2, CheckCircle2, AlertTriangle } from "lucide-react";
// f-1 fix: removed bn.js - using native bigint for consistency with depositmodal

interface Props {
  currentValue: number;
  onClose: () => void;
  onSuccess: () => void;
  vaultPubkey: string;
}

export default function WithdrawModal({ currentValue, onClose, onSuccess, vaultPubkey }: Props) {
  const { publicKey, signTransaction } = useWallet();
  const { connection } = useConnection();
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState(false);
  const [amount, setAmount] = useState("");
  const [isEmergency, setIsEmergency] = useState(false);

  // vault pda must retain ~0.002 sol for rent-exemption on partial withdraw
  // emergency withdraw handles this differently (closes the account)
  const RENT_EXEMPT_LAMPORTS = 2_039_280; // ~0.002 SOL for VaultState account
  const partialMaxLamports = Math.max(0, currentValue - RENT_EXEMPT_LAMPORTS);
  const maxSol = isEmergency
    ? currentValue / LAMPORTS_PER_SOL
    : partialMaxLamports / LAMPORTS_PER_SOL;

  async function handleWithdraw() {
    if (!publicKey || !signTransaction) return;
    setLoading(true);
    setError(null);

    try {
      const programId = new PublicKey(PROGRAM_ID);
      const vaultPda = new PublicKey(vaultPubkey);
      const { blockhash } = await connection.getLatestBlockhash();
      const tx = new Transaction({ recentBlockhash: blockhash, feePayer: publicKey });

      if (isEmergency) {
        // emergency: withdraw all, deactivate vault
        const discriminator = await getInstructionDiscriminator("emergency_withdraw");
        tx.add({
          programId,
          keys: [
            { pubkey: vaultPda, isSigner: false, isWritable: true },
            { pubkey: publicKey, isSigner: true, isWritable: true },
          ],
          data: discriminator,
        });
      } else {
        // partial: withdraw specific amount
        const solAmount = parseFloat(amount);
        if (isNaN(solAmount) || solAmount <= 0 || solAmount > maxSol) {
          setError(`Enter a valid amount between 0 and ${maxSol.toFixed(4)} SOL`);
          setLoading(false);
          return;
        }
        const lamportsBuf = Buffer.alloc(8);
        lamportsBuf.writeBigUInt64LE(BigInt(Math.floor(solAmount * LAMPORTS_PER_SOL)));
        const discriminator = await getInstructionDiscriminator("partial_withdraw");
        const data = Buffer.concat([discriminator, lamportsBuf]);
        tx.add({
          programId,
          keys: [
            { pubkey: vaultPda, isSigner: false, isWritable: true },
            { pubkey: publicKey, isSigner: true, isWritable: true },
          ],
          data,
        });
      }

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
          <h2 className="text-lg font-semibold">Withdraw Funds</h2>
          <button onClick={onClose} className="text-muted-foreground hover:text-foreground">
            <X className="w-5 h-5" />
          </button>
        </div>

        {success ? (
          <div className="text-center py-8">
            <CheckCircle2 className="w-12 h-12 text-[#14f195] mx-auto mb-3" />
            <p className="font-medium">Withdrawal confirmed</p>
            <p className="text-sm text-muted-foreground mt-1">Funds returned to your wallet</p>
          </div>
        ) : (
          <>
            {/* Mode toggle */}
            <div className="flex gap-2 mb-5">
              <button
                onClick={() => setIsEmergency(false)}
                className={`flex-1 py-2 rounded-lg text-xs font-medium transition-colors ${
                  !isEmergency
                    ? "bg-[#9945ff]/20 text-[#9945ff] border border-[#9945ff]/40"
                    : "bg-secondary/50 text-muted-foreground"
                }`}
              >
                Partial
              </button>
              <button
                onClick={() => setIsEmergency(true)}
                className={`flex-1 py-2 rounded-lg text-xs font-medium transition-colors ${
                  isEmergency
                    ? "bg-red-500/20 text-red-400 border border-red-500/40"
                    : "bg-secondary/50 text-muted-foreground"
                }`}
              >
                Emergency (All)
              </button>
            </div>

            {isEmergency ? (
              <div className="bg-yellow-400/10 border border-yellow-400/30 rounded-xl p-4 mb-5">
                <div className="flex items-start gap-2">
                  <AlertTriangle className="w-4 h-4 text-yellow-400 mt-0.5 shrink-0" />
                  <div className="text-xs text-muted-foreground">
                    <p className="font-medium text-yellow-400 mb-1">This withdraws ALL funds</p>
                    <p>Emergency withdraw pulls all lamports from the vault PDA. The vault will be deactivated.</p>
                  </div>
                </div>
              </div>
            ) : (
              <div className="mb-5">
                <label className="block text-xs text-muted-foreground mb-2">
                  Amount (SOL) — max {maxSol.toFixed(4)}
                </label>
                <div className="flex gap-2">
                  <input
                    type="number"
                    step="0.0001"
                    min="0"
                    max={maxSol}
                    value={amount}
                    onChange={(e) => setAmount(e.target.value)}
                    placeholder="0.0"
                    className="flex-1 bg-secondary/50 border border-border rounded-lg px-3 py-2 text-sm outline-none focus:border-[#9945ff]/50"
                  />
                  <button
                    onClick={() => setAmount(maxSol.toFixed(4))}
                    className="px-3 py-2 bg-secondary/50 border border-border rounded-lg text-xs text-muted-foreground hover:text-foreground"
                  >
                    MAX
                  </button>
                </div>
              </div>
            )}

            <div className="bg-secondary/50 rounded-xl p-4 mb-5 text-center">
              <p className="text-xs text-muted-foreground mb-1">Available in vault</p>
              <p className="text-2xl font-bold text-[#14f195] tabular-nums">{maxSol.toFixed(4)} SOL</p>
            </div>

            {error && (
              <div className="flex items-start gap-2 text-sm text-red-400 mb-4 p-3 bg-red-400/10 rounded-lg">
                <AlertTriangle className="w-4 h-4 mt-0.5 shrink-0" />
                <span>{error}</span>
              </div>
            )}

            <button
              onClick={handleWithdraw}
              disabled={loading || currentValue <= 0}
              className={`w-full py-3 rounded-xl font-semibold text-sm text-white transition-colors disabled:opacity-50 flex items-center justify-center gap-2 ${
                isEmergency
                  ? "bg-red-500/80 hover:bg-red-500"
                  : "bg-[#9945ff]/80 hover:bg-[#9945ff]"
              }`}
            >
              {loading ? (
                <>
                  <Loader2 className="w-4 h-4 animate-spin" />
                  Withdrawing...
                </>
              ) : isEmergency ? (
                "Withdraw All & Deactivate"
              ) : (
                "Withdraw"
              )}
            </button>
          </>
        )}
      </div>
    </div>
  );
}
