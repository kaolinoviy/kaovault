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

#[account]
pub struct AgentState {
    pub authority: Pubkey,
    pub agent_pubkey: Pubkey,
    pub is_active: bool,
    pub decisions_executed: u64,
    pub registered_at: i64,
    pub bump: u8,
        pub pyth_sol_feed: Pubkey,
    pub multisig_enabled: bool,
    pub multisig_threshold: u8,              pub multisig_signers: [Pubkey; 5],
    pub emergency_council: [Pubkey; 3],
    pub is_emergency_paused: bool,
    pub emergency_pause_timestamp: i64,
}

impl AgentState {
    pub fn is_multisig_signer(&self, pubkey: &Pubkey) -> bool {
        self.multisig_signers.iter().any(|s| s == pubkey)
    }
    
    pub fn is_emergency_council(&self, pubkey: &Pubkey) -> bool {
        self.emergency_council.iter().any(|c| c == pubkey)
    }
    
    pub fn is_multisig_approved(&self, signers: &[Pubkey]) -> bool {
        if !self.multisig_enabled {
            return true;
        }
        
        let valid_signatures = signers
            .iter()
            .filter(|s| self.is_multisig_signer(s))
            .count() as u8;
            
        valid_signatures >= self.multisig_threshold
    }
}

// treasury collects fees from vaults
#[account]
pub struct TreasuryState {
    pub authority: Pubkey,
    pub total_fees_collected: u64,
    pub total_withdrawals: u64,
    pub created_at: i64,
    pub bump: u8,
}

// vault state per user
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
    pub dynamic_drawdown_limit_bps: u16, // set by agent each cycle
    pub last_decision_slot: u64,
    pub total_decisions: u64,
    pub staking_allocation_bps: u16,
    pub lending_allocation_bps: u16,
    pub trading_allocation_bps: u16,
    pub created_at: i64,
    pub bump: u8,
    pub performance_fee_bps: u16,
    pub total_fees_paid: u64,
    pub auto_compound: bool,
    pub last_compound_slot: u64,
    pub vault_index: u8,                // 0-based, supports up to 3 vaults per user
    pub cumulative_yield: u64,
    pub first_deposit_ts: i64,
    pub lp_mint: Pubkey,         // spl mint for vault share tokens
    pub total_lp_supply: u64,    // total outstanding lp tokens (9 decimals)
}

// record of each agent decision
#[account]
pub struct DecisionRecord {
    pub vault: Pubkey,
    pub decision_hash: [u8; 32],
    pub ipfs_cid: [u8; 64],
    pub execution_unlock_timestamp: i64,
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

#[account]
pub struct GovernanceState {
    pub authority: Pubkey,
    pub kao_mint: Pubkey,
    pub total_supply: u64,
    pub proposal_count: u64,
    pub min_proposal_threshold: u64,
    pub voting_period_days: u8,
    pub quorum_threshold_bps: u16,
    pub approval_threshold_bps: u16,
    pub bump: u8,
    pub is_dao_initialized: bool,
    pub team_vesting: Vec<VestingSchedule>,
    pub team_tokens_claimed: u64,
}

#[account]
pub struct Proposal {
    pub governance: Pubkey,
    pub proposer: Pubkey,
    pub title: String,
    pub description: String,
    pub proposal_type: ProposalType,
    pub params: ProposalParams,
    pub created_at: i64,
    pub voting_ends_at: i64,
    pub votes_for: u64,
    pub votes_against: u64,
    pub executed: bool,
    pub executed_at: i64,
    pub is_expired: bool,
    pub bump: u8,
}

#[account]
pub struct Vote {
    pub proposal: Pubkey,
    pub voter: Pubkey,
    pub vote_for: bool,
    pub vote_weight: u64,
    pub has_voted: bool,
    pub timestamp: i64,
}

#[account]
pub struct InsuranceFund {
    pub authority: Pubkey,
    pub insurance_vault: Pubkey,
    pub insurance_token_mint: Pubkey,
    pub total_capital: u64,
    pub total_paid_out: u64,
    pub active_claims: u16,
    pub claim_count: u64,
    pub council_members: [Pubkey; 5],
    pub min_council_approvals: u8,
    pub premium_rate_bps: u16,
    pub performance_fee_contribution_bps: u16,
    pub max_payout_bps: u16,             // max % of fund per claim
    pub bump: u8,
    pub vault_bump: u8,
    pub is_active: bool,
}

#[account]
pub struct InsuranceClaim {
    pub insurance_fund: Pubkey,
    pub claimant: Pubkey,
    pub vault: Pubkey,
    pub claim_type: ClaimType,
    pub description: String,
    pub claimed_amount: u64,
    pub evidence_hash: [u8; 32],
    pub status: ClaimStatus,
    pub council_approvals: u8,
    pub council_rejections: u8,
    pub submitted_at: i64,
    pub reviewed_at: i64,
    pub is_paid: bool,
    pub paid_at: i64,
    pub bump: u8,
}

impl InsuranceFund {
    pub fn is_council_member(&self, pubkey: &Pubkey) -> bool {
        self.council_members.iter().any(|m| m == pubkey)
    }
    
    pub fn can_execute_payout(&self) -> bool {
        self.is_active && self.council_members.iter().any(|m| m != &Pubkey::default())
    }
}

#[derive(AnchorSerialize, AnchorDeserialize, Clone, Debug)]
pub struct VestingSchedule {
    pub beneficiary: Pubkey,
    pub total_amount: u64,
    pub cliff_seconds: i64,
    pub vesting_duration_seconds: i64,
    pub start_timestamp: i64,
}

#[derive(AnchorSerialize, AnchorDeserialize, Clone, Debug, PartialEq)]
pub enum ProposalType {
    UpdateAgentKeypair,
    UpdateProtocolParams,
    UpdateFeeStructure,
    EmergencyAction,
    TreasurySpend,
}

#[derive(AnchorSerialize, AnchorDeserialize, Clone, Debug)]
pub struct ProposalParams {
    pub new_agent_pubkey: Option<Pubkey>,
    pub new_fee_bps: Option<u16>,
    pub emergency_action: Option<EmergencyAction>,
    pub treasury_spend_amount: Option<u64>,
    pub treasury_spend_recipient: Option<Pubkey>,
}

#[derive(AnchorSerialize, AnchorDeserialize, Clone, Debug)]
pub enum EmergencyAction {
    Pause,
    Unpause,
}

#[derive(AnchorSerialize, AnchorDeserialize, Clone, Debug, PartialEq)]
pub enum ClaimType {
    SmartContractExploit,
    ProtocolInsolvency,
    FlashLoanAttack,
    OracleManipulation,
    Other,
}

#[derive(AnchorSerialize, AnchorDeserialize, Clone, Debug, PartialEq)]
pub enum ClaimStatus {
    Pending,
    UnderReview,
    Approved,
    Rejected,
    Paid,
}
