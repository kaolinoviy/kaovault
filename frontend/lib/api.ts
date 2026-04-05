import { AGENT_API_URL } from "./constants";

export interface ApyData {
  apy_7d: number;
  apy_30d: number;
  apy_all_time: number;
  daily_return_7d: number;
  total_return_pct: number;
}

export interface VaultState {
  pubkey: string;
  owner: string;
  deposited_amount: number;
  current_value: number;
  peak_value: number;
  risk_profile: string;
  drawdown_threshold_bps: number;
  is_active: boolean;
  is_circuit_broken: boolean;
  safe_mode: boolean;
  total_decisions: number;
  staking_allocation_bps: number;
  lending_allocation_bps: number;
  trading_allocation_bps: number;
  // APY & USD enrichment from backend
  apy?: ApyData;
  sol_price_usd?: number;
  deposited_amount_usd?: number;
  current_value_usd?: number;
  peak_value_usd?: number;
}

export interface Decision {
  id: string;
  sequence: number;
  decision_hash: string;
  staking_bps: number;
  lending_bps: number;
  trading_bps: number;
  confidence_score: number;
  market_volatility: number;
  sol_price_usd: number;
  expected_return: number;
  sharpe_ratio: number;
  on_chain_submitted: boolean;
  on_chain_executed: boolean;
  safe_mode_triggered: boolean;
  submit_tx_sig: string | null;
  execute_tx_sig: string | null;
  market_snapshot: { reasoning?: string; [key: string]: any } | null;
  created_at: string;
  executed_at: string | null;
}

export interface Snapshot {
  value_lamports: number;
  deposited_lamports: number;
  pnl_lamports: number;
  recorded_at: string;
}

export interface GlobalStats {
  total_decisions: number;
  on_chain_executed: number;
  safe_mode_triggered: number;
  program_id: string;
  network?: string;
  enable_real_cpi?: boolean;
}

export interface ActivityEvent {
  type: "rebalance" | "decision" | "deposit" | "withdraw" | "compound" | "fee";
  timestamp: string | null;
  sequence?: number;
  staking_bps?: number;
  lending_bps?: number;
  trading_bps?: number;
  confidence?: number;
  volatility?: number;
  sol_price_usd?: number;
  expected_return?: number;
  sharpe_ratio?: number;
  safe_mode?: boolean;
  on_chain_submitted?: boolean;
  on_chain_executed?: boolean;
  submit_tx?: string | null;
  execute_tx?: string | null;
  reasoning?: string | null;
  executed_at?: string | null;
  amount_lamports?: number;
  value_after?: number;
  pnl_lamports?: number;
}

export interface ActivityResponse {
  vault_pubkey: string;
  total: number;
  events: ActivityEvent[];
}

export interface BenchmarkProtocol {
  name: string;
  strategy: string;
  apy: number;
  tvl_sol?: number;
  utilization?: number;
  token?: string;
}

export interface BenchmarkData {
  timestamp: number;
  protocols: BenchmarkProtocol[];
  best_lending: { protocol: string; apy: number };
  jupiter_24h_volume_usd: number;
  jupiter_price_impact_bps: number;
}

async function apiFetch<T>(path: string): Promise<T> {
  const res = await fetch(`${AGENT_API_URL}${path}`, {
    cache: "no-store",
  });
  if (!res.ok) {
    const text = await res.text();
    throw new Error(`API error ${res.status}: ${text}`);
  }
  return res.json();
}

export const api = {
  health: () => apiFetch<{ status: string }>("/health"),

  getVault: (ownerPubkey: string) =>
    apiFetch<VaultState>(`/vault/${ownerPubkey}`),

  getDecisions: (vaultPubkey: string, limit = 20) =>
    apiFetch<Decision[]>(`/vault/${vaultPubkey}/decisions?limit=${limit}`),

  getSnapshots: (vaultPubkey: string, limit = 48) =>
    apiFetch<Snapshot[]>(`/vault/${vaultPubkey}/snapshots?limit=${limit}`),

  getApy: (vaultPubkey: string) =>
    apiFetch<ApyData>(`/vault/${vaultPubkey}/apy`),

  getStats: () => apiFetch<GlobalStats>("/stats"),

  getActivity: (vaultPubkey: string, limit = 50, offset = 0, eventType = "all") =>
    apiFetch<ActivityResponse>(
      `/vault/${vaultPubkey}/activity?limit=${limit}&offset=${offset}&event_type=${eventType}`
    ),

  getBenchmarks: () => apiFetch<BenchmarkData>("/benchmarks"),

  exportActivityCsv: async (vaultPubkey: string) => {
    const res = await fetch(`${AGENT_API_URL}/vault/${vaultPubkey}/activity/csv`, {
      cache: "no-store",
    });
    if (!res.ok) throw new Error(`Export failed: ${res.status}`);
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `kaovault_activity_${vaultPubkey.slice(0, 8)}.csv`;
    a.click();
    URL.revokeObjectURL(url);
  },

  triggerCycle: () =>
    fetch("/api/trigger", {
      method: "POST",
    }).then((r) => {
      if (!r.ok) throw new Error(`Trigger failed: ${r.status}`);
      return r.json();
    }),
};

