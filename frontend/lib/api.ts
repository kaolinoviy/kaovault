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
  auto_compound: boolean;
  performance_fee_bps: number;
  vault_index: number;
  // apy & usd enrichment from backend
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

  getVaults: (ownerPubkey: string) =>
    apiFetch<{ vaults: VaultState[] }>(`/vaults/${ownerPubkey}`),

  getVault: (ownerPubkey: string, vaultIndex = 0) =>
    apiFetch<VaultState>(`/vault/${ownerPubkey}?vault_index=${vaultIndex}`),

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

  getFiatQuotes: (params: { fiat_currency: string; crypto_currency: string; fiat_amount: number }) =>
    apiFetch<{
      enabled: boolean;
      quotes: Array<{
        provider: string;
        fiat_currency: string;
        crypto_currency: string;
        fiat_amount: number;
        crypto_amount: number;
        exchange_rate: number;
        total_fee: number;
        fee_pct: number;
        valid_until: number;
      }>;
      best_provider: string | null;
    }>(`/fiat/quote?fiat_currency=${params.fiat_currency}&crypto_currency=${params.crypto_currency}&fiat_amount=${params.fiat_amount}&provider=best`),

  getGovernanceStats: () =>
    apiFetch<{
      total_supply: number;
      proposal_count: number;
      min_proposal_threshold: number;
      voting_period_days: number;
      quorum_threshold_bps: number;
      approval_threshold_bps: number;
    }>("/governance/stats"),

  getProposals: () =>
    apiFetch<Array<{
      id: string;
      title: string;
      description: string;
      proposer: string;
      proposal_type: string;
      votes_for: number;
      votes_against: number;
      voting_ends_at: string;
      executed: boolean;
      status: "active" | "passed" | "failed" | "executed";
    }>>("/governance/proposals"),

  getKaoBalance: (pubkey: string) =>
    apiFetch<number>(`/governance/balance/${pubkey}`),

  createProposal: (data: { title: string; description: string; proposal_type: string }) =>
    fetch(`${AGENT_API_URL}/governance/proposals`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(data),
    }).then((r) => {
      if (!r.ok) throw new Error(`Create proposal failed: ${r.status}`);
      return r.json();
    }),

  castVote: (proposalId: string, voteFor: boolean) =>
    fetch(`${AGENT_API_URL}/governance/vote`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ proposal_id: proposalId, vote_for: voteFor }),
    }).then((r) => {
      if (!r.ok) throw new Error(`Vote failed: ${r.status}`);
      return r.json();
    }),

  getInsuranceFund: () =>
    apiFetch<{
      pubkey: string;
      total_capital: number;
      total_paid_out: number;
      active_claims: number;
      claim_count: number;
      council_members: string[];
      min_council_approvals: number;
      premium_rate_bps: number;
      is_active: boolean;
    }>("/insurance/fund"),

  getInsuranceClaims: () =>
    apiFetch<Array<{
      id: string;
      claimant: string;
      vault: string;
      claim_type: string;
      description: string;
      claimed_amount: number;
      status: "pending" | "under_review" | "approved" | "rejected" | "paid";
      council_approvals: number;
      submitted_at: string;
    }>>("/insurance/claims"),

  submitInsuranceClaim: (data: {
    vault_pubkey: string;
    claim_type: string;
    description: string;
    claimed_amount: number;
    evidence_hash?: string;
  }) =>
    fetch(`${AGENT_API_URL}/insurance/claims`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(data),
    }).then((r) => {
      if (!r.ok) throw new Error(`Submit claim failed: ${r.status}`);
      return r.json();
    }),

  getLeaderboard: (risk_profile?: string) =>
    apiFetch<{
      total: number;
      filter: { risk_profile: string };
      vaults: Array<{
        rank: number;
        vault_pubkey: string;
        risk_profile: string;
        total_return_pct: number;
        sharpe_ratio: number;
        max_drawdown_pct: number;
        win_rate_pct: number;
        total_decisions: number;
        rank_score: number;
      }>;
    }>(`/leaderboard?risk_profile=${risk_profile || "all"}&limit=20`),

  getRealWorldEconomy: () =>
    apiFetch<{
      timestamp: string;
      tradfi: {
        benchmark_yield_pct: number;
        fed_funds_rate_pct: number;
        treasury_yields: Array<{ duration: string; yield_pct: number }>;
      };
      tokenized_rwa: Array<{
        symbol: string;
        name: string;
        platform: string;
        yield_apy: number;
        tvl_usd: number;
      }>;
      macro_indicators: Array<{
        name: string;
        value: number;
        change_pct: number;
      }>;
    }>("/real-world-economy"),

  getRWAOpportunities: (riskProfile = "balanced", assetType = "all") =>
    apiFetch<{
      enabled: boolean;
      timestamp: number;
      risk_profile: string;
      categories: {
        treasuries?: Array<{
          symbol: string;
          name: string;
          yield_apy: number;
          price_usd: number;
          issuer: string;
          suitability_score: number;
          recommendation: string;
        }>;
        real_estate?: Array<{
          property_id: string;
          address: string;
          city: string;
          rental_yield_apy: number;
          token_price_usd: number;
          risk_score: number;
        }>;
        energy?: Array<{
          contract_id: string;
          project_name: string;
          yield_apy: number;
          esg_score: number;
          capacity_mw: number;
        }>;
      };
    }>(`/rwa/opportunities?risk_profile=${riskProfile}&asset_type=${assetType}`),

  getRWATreasuries: () =>
    apiFetch<{
      enabled: boolean;
      treasuries: Array<{
        symbol: string;
        name: string;
        yield_apy: number;
        price_usd: number;
        issuer: string;
        token_address?: string;
        metadata: Record<string, any>;
      }>;
    }>("/rwa/treasuries"),

  getRWARealEstate: (minYield = 0, maxRisk = 10) =>
    apiFetch<{
      enabled: boolean;
      total: number;
      properties: Array<{
        property_id: string;
        address: string;
        city: string;
        type: string;
        rental_yield_apy: number;
        total_value_usd: number;
        token_price_usd: number;
        risk_score: number;
        platform: string;
      }>;
    }>(`/rwa/real-estate?min_yield=${minYield}&max_risk=${maxRisk}`),

  getRWAEnergy: (minEsg = 0) =>
    apiFetch<{
      enabled: boolean;
      total: number;
      projects: Array<{
        contract_id: string;
        project_name: string;
        type: string;
        location: string;
        yield_apy: number;
        esg_score: number;
        carbon_offset_tons: number;
        capacity_mw: number;
      }>;
    }>(`/rwa/energy?min_esg=${minEsg}`),

  getTradFiYields: () =>
    apiFetch<{
      enabled: boolean;
      yields: Array<{
        instrument: string;
        provider: string;
        yield_apy: number;
        minimum_deposit: number;
        fdic_insured: boolean;
        liquidity: string;
        risk_level: string;
      }>;
    }>("/tradfi/yields"),

  compareYieldToTradFi: (defiApy: number, riskProfile = "balanced") =>
    apiFetch<{
      enabled: boolean;
      recommendation: string;
      reasoning: string;
      defi_apy: number;
      tradfi_benchmark: number;
      premium_pct: number;
    }>(`/tradfi/comparison?defi_apy=${defiApy}&risk_profile=${riskProfile}`),

  createPlaidLinkToken: (clientUserId: string) =>
    apiFetch<{
      link_token?: string;
      expiration?: string;
      error?: string;
    }>(`/tradfi/plaid/link?client_user_id=${clientUserId}`),

  runBacktest: (params: {
    days?: number;
    initial_deposit_sol?: number;
    risk_profile?: string;
    decision_interval_hours?: number;
  }) => {
    const q = new URLSearchParams();
    if (params.days)                   q.set("days",                   String(params.days));
    if (params.initial_deposit_sol)    q.set("initial_deposit_sol",    String(params.initial_deposit_sol));
    if (params.risk_profile)           q.set("risk_profile",           params.risk_profile);
    if (params.decision_interval_hours) q.set("decision_interval_hours", String(params.decision_interval_hours));
    return fetch(`${AGENT_API_URL}/backtest?${q}`, { method: "POST", cache: "no-store" })
      .then((r) => { if (!r.ok) throw new Error(`Backtest failed: ${r.status}`); return r.json(); });
  },

  compareBacktest: (days = 30, initial_deposit_sol = 100) =>
    apiFetch<{
      params: { days: number; initial_deposit_sol: number };
      comparison: Record<string, {
        total_return_pct: number;
        annualized_return_pct: number;
        sharpe_ratio: number;
        max_drawdown_pct: number;
        var_95: number;
        final_value_sol: number;
        win_rate_pct: number;
      }>;
    }>(`/backtest/compare?days=${days}&initial_deposit_sol=${initial_deposit_sol}`),

  getBrokeragePositions: (brokerage = "alpaca") =>
    apiFetch<{
      enabled: boolean;
      brokerage: string;
      positions: Array<{
        symbol: string;
        name: string;
        asset_type: string;
        quantity: number;
        current_price: number;
        market_value: number;
        unrealized_pnl: number;
      }>;
    }>(`/tradfi/brokerage/positions?brokerage=${brokerage}`),
};

