export const PROGRAM_ID = "7ecQJ2tCBJ72wNswxjdexWoin2p3nu7y4totC2Ve3SsX";
export const AGENT_API_URL = process.env.NEXT_PUBLIC_AGENT_API_URL || "/api/agent";
// api key is now server-side only (see app/api/trigger/route.ts)
export const SOLANA_RPC = process.env.NEXT_PUBLIC_SOLANA_RPC || "https://api.devnet.solana.com";
export const SOLANA_CLUSTER = process.env.NEXT_PUBLIC_SOLANA_CLUSTER || "devnet";

export const VAULT_SEED = "vault_v1";
export const AGENT_SEED = "agent_v1";
export const DECISION_SEED = "decision_v1";

export const LAMPORTS_PER_SOL = 1_000_000_000;

export const RISK_PROFILES = [
  {
    id: "Conservative",
    label: "Conservative",
    description: "≥60% staking · ≤20% trading · max 5% drawdown",
    color: "#14f195",
    defaultDrawdown: 500,
  },
  {
    id: "Balanced",
    label: "Balanced",
    description: "≥30% staking · ≤40% trading · max 10% drawdown",
    color: "#9945ff",
    defaultDrawdown: 1000,
  },
  {
    id: "Aggressive",
    label: "Aggressive",
    description: "≥10% staking · ≤70% trading · max 20% drawdown",
    color: "#f97316",
    defaultDrawdown: 2000,
  },
];

export const ALLOCATION_COLORS = {
  staking: "#14f195",
  lending: "#9945ff",
  trading: "#f97316",
};

export function getNetworkLabel(cluster: string): string {
  if (cluster === "mainnet-beta") return "Solana Mainnet";
  if (cluster === "testnet") return "Solana Testnet";
  return "Solana Devnet";
}
