import { Connection, PublicKey } from "@solana/web3.js";
import { PROGRAM_ID, VAULT_SEED, AGENT_SEED, SOLANA_RPC, SOLANA_CLUSTER } from "./constants";

export function getConnection(): Connection {
  return new Connection(SOLANA_RPC, "confirmed");
}

export function getVaultPda(ownerPubkey: PublicKey, vaultIndex: number = 0): [PublicKey, number] {
  return PublicKey.findProgramAddressSync(
    [Buffer.from(VAULT_SEED), ownerPubkey.toBuffer(), Buffer.from([vaultIndex])],
    new PublicKey(PROGRAM_ID)
  );
}

export function getAgentPda(): [PublicKey, number] {
  return PublicKey.findProgramAddressSync(
    [Buffer.from(AGENT_SEED)],
    new PublicKey(PROGRAM_ID)
  );
}

export function lamportsToSol(lamports: number): number {
  return lamports / 1_000_000_000;
}

export function solToLamports(sol: number): number {
  return Math.floor(sol * 1_000_000_000);
}

export function formatSol(lamports: number, decimals = 4): string {
  return lamportsToSol(lamports).toFixed(decimals);
}

export function shortAddress(addr: string, chars = 4): string {
  if (!addr) return "";
  return addr.slice(0, chars) + "..." + addr.slice(-chars);
}

export function explorerUrl(sig: string, type: "tx" | "account" = "tx"): string {
  const base = "https://explorer.solana.com";
  const cluster = `?cluster=${encodeURIComponent(SOLANA_CLUSTER)}`;
  if (type === "tx") return base + "/tx/" + sig + cluster;
  return base + "/address/" + sig + cluster;
}

export function bpsToPercent(bps: number): string {
  return (bps / 100).toFixed(1) + "%";
}

export function calcPnlPercent(current: number, deposited: number): number {
  if (deposited === 0) return 0;
  return ((current - deposited) / deposited) * 100;
}

// f-2 fix: parse anchor-serialized riskprofile enum into a clean display string
// handles formats like "conservative", "{conservative}", "riskprofile.conservative", etc.
export function parseRiskProfile(raw: string): string {
  const cleaned = raw.replace(/[{}]/g, "").replace("RiskProfile.", "").trim();
  const valid = ["Conservative", "Balanced", "Aggressive"];
  return valid.find((v) => v.toLowerCase() === cleaned.toLowerCase()) || cleaned;
}

// compute anchor instruction discriminator
// equivalent to sha256("global:<instruction_name>")[0..8]
// replaces borshinstructioncoder.instructiondiscriminator (removed in anchor 0.30+)
export async function getInstructionDiscriminator(name: string): Promise<Buffer> {
  const msgBuffer = new TextEncoder().encode(`global:${name}`);
  const hashBuffer = await crypto.subtle.digest("SHA-256", msgBuffer.buffer as ArrayBuffer);
  return Buffer.from(new Uint8Array(hashBuffer).slice(0, 8));
}
