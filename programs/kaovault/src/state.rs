use anchor_lang::prelude::*;

#[derive(AnchorSerialize, AnchorDeserialize, Clone, Copy, PartialEq, Eq, Debug)]
pub enum RiskProfile {
    Conservative,
    Balanced,
    Aggressive,
}

impl RiskProfile {
    pub fn validate_allocation(&self, staking_bps: u16, trading_bps: u16) -> bool {
        match self {
            RiskProfile::Conservative => staking_bps >= 6000 && trading_bps <= 2000,
            RiskProfile::Balanced     => staking_bps >= 3000 && trading_bps <= 4000,
            RiskProfile::Aggressive   => staking_bps >= 1000 && trading_bps <= 7000,
        }
    }
}

/// Global AI agent registration. One per deployment.
#[account]
pub struct AgentState {
    pub authority: Pubkey,
    pub agent_pubkey: Pubkey,
    pub is_active: bool,
    pub decisions_executed: u64,
    pub registered_at: i64,
    pub bump: u8,
}

/// Protocol treasury — collects performance fees from all vaults.
/// One per deployment, seeded by TREASURY_SEED.
#[account]
pub struct TreasuryState {
    pub authority: Pubkey,      // who can withdraw treasury funds
    pub total_fees_collected: u64,  // cumulative lamports collected
    pub total_withdrawals: u64,     // cumulative lamports withdrawn by authority
    pub created_at: i64,
    pub bump: u8,
}

/// Per-user vault. Stores all state about user's position.
#[account]
pub struct VaultState {
    pub owner: Pubkey,
    pub deposited_amount: u64,
    pub current_value: u64,
    pub peak_value: u64,
    pub risk_profile: RiskProfile,
    pub drawdown_threshold_bps: u16,
    pub is_active: bool,
    pub is_circuit_broken: bool,
    pub safe_mode: bool,
    pub dynamic_drawdown_limit_bps: u16, // dynamically set by AI
    pub last_decision_slot: u64,
    pub total_decisions: u64,
    pub staking_allocation_bps: u16,
    pub lending_allocation_bps: u16,
    pub trading_allocation_bps: u16,
    pub created_at: i64,
    pub bump: u8,
    // ── Performance fee & auto-compound ──────────────────────────
    pub performance_fee_bps: u16,       // fee taken from realized profit (default 1000 = 10%)
    pub total_fees_paid: u64,           // cumulative fees paid by this vault
    pub auto_compound: bool,            // if true, agent reinvests yield automatically
    pub last_compound_slot: u64,        // last slot when auto-compound ran
    pub vault_index: u8,                // 0-based index for multi-vault per user
    pub cumulative_yield: u64,          // total yield earned (before fees) for APY calc
    pub first_deposit_ts: i64,          // timestamp of first deposit for APY calculation
}

/// On-chain record of every AI decision. Immutable after creation.
#[account]
pub struct DecisionRecord {
    pub vault: Pubkey,
    pub decision_hash: [u8; 32],
    pub staking_bps: u16,
    pub lending_bps: u16,
    pub trading_bps: u16,
    pub confidence_score: u8,
    pub market_volatility: u8,
    pub sol_price_usd_cents: u64,
    pub timestamp: i64,
    pub slot: u64,
    pub dynamic_drawdown_limit_bps: u16,
    pub executed: bool,
    pub safe_mode_triggered: bool,
    pub sequence: u64,
    pub cpi_executions: u8,
    pub bump: u8,
}
