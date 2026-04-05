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
