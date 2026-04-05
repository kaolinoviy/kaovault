use anchor_lang::prelude::*;

#[error_code]
pub enum VaultError {
    #[msg("Circuit breaker active — AI trading halted")]
    CircuitBreakerActive,
    #[msg("Circuit breaker is not currently active")]
    CircuitBreakerNotActive,
    #[msg("Vault is not active — deposit first")]
    VaultNotActive,
    #[msg("Agent not authorized to sign this instruction")]
    AgentNotAuthorized,
    #[msg("Allocation must sum to exactly 10000 basis points")]
    InvalidAllocation,
    #[msg("Allocation violates selected risk profile constraints")]
    RiskProfileViolation,
    #[msg("Minimum interval between decisions not met")]
    TooFrequentDecisions,
    #[msg("This decision has already been executed")]
    AlreadyExecuted,
    #[msg("Drawdown threshold must be between 500 and 5000 bps")]
    InvalidDrawdownThreshold,
    #[msg("Deposit too small — minimum 0.001 SOL")]
    DepositTooSmall,
    #[msg("Arithmetic overflow")]
    Overflow,
    #[msg("No funds to withdraw")]
    InsufficientFunds,
    #[msg("Decision belongs to a different vault")]
    InvalidDecision,
    #[msg("Unauthorized")]
    Unauthorized,
    #[msg("Target program is not a whitelisted protocol")]
    UntrustedCPI,
    #[msg("CPI execution failed")]
    CpiFailed,
    #[msg("CPI outflow exceeds per-instruction cap or strategy allocation")]
    CpiOutflowExceeded,
    #[msg("Decision must be executed before CPI calls can reference it")]
    DecisionNotExecuted,
    #[msg("CPI calls can only use the latest decision for this vault")]
    StaleDecision,
    #[msg("Maximum CPI calls per decision reached")]
    CpiLimitExceeded,
    #[msg("Failed to read Pyth price feed")]
    InvalidPythFeed,
    #[msg("Pyth price feed is stale")]
    StalePythPrice,
    #[msg("Agent is already active")]
    AgentAlreadyActive,
    #[msg("No realized yield available to distribute")]
    NoYieldToDistribute,
    #[msg("Not enough liquid funds in the vault. Try rebalancing first.")]
    InsufficientLiquidFunds,
    #[msg("CPI destination token account is not authorized. Possible malicious PDA.")]
    UntrustedTokenDestination,
    #[msg("Vault must be empty before closing")]
    VaultNotEmpty,
    #[msg("Value update exceeds maximum allowed delta per call")]
    ValueDeltaExceeded,
    #[msg("Performance fee exceeds maximum allowed (30%)")]
    FeeTooHigh,
    #[msg("Maximum number of vaults per user reached")]
    MaxVaultsReached,
    #[msg("No profit to compound")]
    NoProfitToCompound,
    #[msg("Treasury not initialized")]
    TreasuryNotInitialized,
    #[msg("Vault index out of range")]
    InvalidVaultIndex,
    #[msg("Auto-compound is disabled for this vault")]
    AutoCompoundDisabled,
}
