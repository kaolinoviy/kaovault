use anchor_lang::prelude::*;

#[event]
pub struct DecisionSubmittedEvent {
    pub vault: Pubkey,
    pub decision_hash: [u8; 32],
    pub confidence_score: u8,
    pub market_volatility: u8,
    pub safe_mode_triggered: bool,
    pub staking_bps: u16,
    pub lending_bps: u16,
    pub trading_bps: u16,
    pub sequence: u64,
    pub slot: u64,
}

#[event]
pub struct AllocationExecutedEvent {
    pub vault: Pubkey,
    pub staking_bps: u16,
    pub lending_bps: u16,
    pub trading_bps: u16,
    pub safe_mode: bool,
    pub sequence: u64,
}

#[event]
pub struct DecisionVetoedEvent {
    pub vault: Pubkey,
    pub sequence: u64,
}

#[event]
pub struct CircuitBreakerTriggeredEvent {
    pub vault: Pubkey,
    pub drawdown_bps: u16,
    pub threshold_bps: u16,
    pub current_value: u64,
    pub peak_value: u64,
    pub timestamp: i64,
}

#[event]
pub struct DepositEvent {
    pub vault: Pubkey,
    pub owner: Pubkey,
    pub amount: u64,
    pub total_value: u64,
    pub timestamp: i64,
}

#[event]
pub struct WithdrawEvent {
    pub vault: Pubkey,
    pub owner: Pubkey,
    pub amount: u64,
    pub timestamp: i64,
}

#[event]
pub struct YieldDistributedEvent {
    pub vault: Pubkey,
    pub owner: Pubkey,
    pub amount: u64,
    pub timestamp: i64,
}

#[event]
pub struct AgentKeypairRotatedEvent {
    pub old_agent: Pubkey,
    pub new_agent: Pubkey,
    pub authority: Pubkey,
    pub timestamp: i64,
}

#[event]
pub struct CpiExecutedEvent {
    pub vault: Pubkey,
    pub target_program: Pubkey,
    pub outflow_lamports: u64,
    pub cpi_index: u8,
    pub decision_sequence: u64,
}

#[event]
pub struct FeeCollectedEvent {
    pub vault: Pubkey,
    pub fee_amount: u64,
    pub profit: u64,
    pub fee_bps: u16,
    pub timestamp: i64,
}

#[event]
pub struct AutoCompoundEvent {
    pub vault: Pubkey,
    pub yield_amount: u64,
    pub new_value: u64,
    pub timestamp: i64,
}

#[event]
pub struct TreasuryWithdrawalEvent {
    pub authority: Pubkey,
    pub amount: u64,
    pub remaining: u64,
    pub timestamp: i64,
}

#[event]
pub struct MultisigInitializedEvent {
    pub authority: Pubkey,
    pub signers: [Pubkey; 5],
    pub threshold: u8,
    pub emergency_council: [Pubkey; 3],
    pub timestamp: i64,
}

#[event]
pub struct EmergencyPauseEvent {
    pub caller: Pubkey,
    pub authority: Pubkey,
    pub timestamp: i64,
    pub reason: String,
}

#[event]
pub struct EmergencyUnpauseEvent {
    pub caller: Pubkey,
    pub authority: Pubkey,
    pub timestamp: i64,
}

#[event]
pub struct AgentReactivatedEvent {
    pub authority: Pubkey,
    pub timestamp: i64,
    pub multisig_approved: bool,
}

#[event]
pub struct GovernanceInitializedEvent {
    pub kao_mint: Pubkey,
    pub total_supply: u64,
    pub authority: Pubkey,
    pub timestamp: i64,
}

#[event]
pub struct ProposalCreatedEvent {
    pub proposal_id: u64,
    pub proposer: Pubkey,
    pub title: String,
    pub proposal_type: ProposalType,
    pub voting_ends_at: i64,
    pub timestamp: i64,
}

#[event]
pub struct VoteCastEvent {
    pub proposal: Pubkey,
    pub voter: Pubkey,
    pub vote_for: bool,
    pub vote_weight: u64,
    pub timestamp: i64,
}

#[event]
pub struct ProposalExecutedEvent {
    pub proposal: Pubkey,
    pub executor: Pubkey,
    pub total_votes_for: u64,
    pub total_votes_against: u64,
    pub timestamp: i64,
}

#[event]
pub struct ProtocolParamsUpdatedEvent {
    pub governance: Pubkey,
    pub new_fee_bps: u16,
    pub timestamp: i64,
}

#[event]
pub struct InsuranceFundInitializedEvent {
    pub insurance_vault: Pubkey,
    pub council_members: [Pubkey; 5],
    pub timestamp: i64,
}

#[event]
pub struct InsuranceDepositEvent {
    pub depositor: Pubkey,
    pub amount: u64,
    pub total_capital: u64,
    pub timestamp: i64,
}

#[event]
pub struct InsuranceClaimSubmittedEvent {
    pub claim_id: u64,
    pub claimant: Pubkey,
    pub vault: Pubkey,
    pub claim_type: ClaimType,
    pub claimed_amount: u64,
    pub timestamp: i64,
}

#[event]
pub struct InsuranceClaimReviewedEvent {
    pub claim: Pubkey,
    pub reviewer: Pubkey,
    pub approved: bool,
    pub current_approvals: u8,
    pub current_rejections: u8,
    pub timestamp: i64,
}

#[event]
pub struct InsuranceClaimPaidEvent {
    pub claim: Pubkey,
    pub claimant: Pubkey,
    pub amount: u64,
    pub remaining_capital: u64,
    pub timestamp: i64,
}

#[event]
pub struct KaoDistributedEvent {
    pub recipient: Pubkey,
    pub amount: u64,
    pub authority: Pubkey,
    pub timestamp: i64,
}

#[derive(AnchorSerialize, AnchorDeserialize, Clone, Debug, PartialEq)]
pub enum ProposalType {
    UpdateAgentKeypair,
    UpdateProtocolParams,
    UpdateFeeStructure,
    EmergencyAction,
    TreasurySpend,
}

#[derive(AnchorSerialize, AnchorDeserialize, Clone, Debug, PartialEq)]
pub enum ClaimType {
    SmartContractExploit,
    ProtocolInsolvency,
    FlashLoanAttack,
    OracleManipulation,
    Other,
}
