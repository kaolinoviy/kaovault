use anchor_lang::prelude::*;

pub mod constants;
pub mod errors;
pub mod events;
pub mod state;
pub mod instructions;

use state::*;
use instructions::*;

declare_id!("GG4PP13Emtk3zo9yPS1BghuVr6EjpXU6Qfh9LDid8Sr6");

#[program]
pub mod kaovault {
    use super::*;

    pub fn register_agent(ctx: Context<RegisterAgent>, agent_pubkey: Pubkey) -> Result<()> {
        instructions::agent::register_agent(ctx, agent_pubkey)
    }

    pub fn deactivate_agent(ctx: Context<DeactivateAgent>) -> Result<()> {
        instructions::agent::deactivate_agent(ctx)
    }

    pub fn update_agent_keypair(ctx: Context<UpdateAgentKeypair>, new_agent_pubkey: Pubkey) -> Result<()> {
        instructions::agent::update_agent_keypair(ctx, new_agent_pubkey)
    }

    pub fn reactivate_agent(ctx: Context<DeactivateAgent>) -> Result<()> {
        instructions::agent::reactivate_agent(ctx)
    }

    pub fn initialize_vault(ctx: Context<InitializeVault>, risk_profile: RiskProfile, drawdown_threshold_bps: u16) -> Result<()> {
        instructions::vault::initialize_vault(ctx, risk_profile, drawdown_threshold_bps)
    }

    pub fn deposit(ctx: Context<Deposit>, amount_lamports: u64) -> Result<()> {
        instructions::vault::deposit(ctx, amount_lamports)
    }

    pub fn partial_withdraw(ctx: Context<PartialWithdraw>, amount_lamports: u64) -> Result<()> {
        instructions::vault::partial_withdraw(ctx, amount_lamports)
    }

    pub fn emergency_withdraw(ctx: Context<EmergencyWithdraw>) -> Result<()> {
        instructions::vault::emergency_withdraw(ctx)
    }

    pub fn update_vault_config(ctx: Context<UpdateVaultConfig>, risk_profile: RiskProfile, drawdown_threshold_bps: u16) -> Result<()> {
        instructions::vault::update_vault_config(ctx, risk_profile, drawdown_threshold_bps)
    }

    pub fn reset_circuit_breaker(ctx: Context<ResetCircuitBreaker>) -> Result<()> {
        instructions::vault::reset_circuit_breaker(ctx)
    }

    pub fn close_vault(ctx: Context<CloseVault>) -> Result<()> {
        instructions::vault::close_vault(ctx)
    }

    pub fn distribute_yield(ctx: Context<DistributeYield>) -> Result<()> {
        instructions::vault::distribute_yield(ctx)
    }

    pub fn submit_decision(
        ctx: Context<SubmitDecision>,
        decision_hash: [u8; 32],
        staking_bps: u16,
        lending_bps: u16,
        trading_bps: u16,
        confidence_score: u8,
        market_volatility: u8,
        dynamic_drawdown_bps: u16,
    ) -> Result<()> {
        instructions::decision::submit_decision(
            ctx,
            decision_hash,
            staking_bps,
            lending_bps,
            trading_bps,
            confidence_score,
            market_volatility,
            dynamic_drawdown_bps,
        )
    }

    pub fn execute_allocation(ctx: Context<ExecuteAllocation>) -> Result<()> {
        instructions::decision::execute_allocation(ctx)
    }

    pub fn update_vault_value(ctx: Context<UpdateVaultValue>, new_value_lamports: u64) -> Result<()> {
        instructions::decision::update_vault_value(ctx, new_value_lamports)
    }

    pub fn execute_cpi(ctx: Context<ExecuteCpi>, data: Vec<u8>) -> Result<()> {
        instructions::cpi::execute_cpi(ctx, data)
    }

    // ── Treasury & Fee Management ────────────────────────────────

    pub fn init_treasury(ctx: Context<InitTreasury>) -> Result<()> {
        instructions::treasury::init_treasury(ctx)
    }

    pub fn collect_performance_fee(ctx: Context<CollectPerformanceFee>) -> Result<()> {
        instructions::treasury::collect_performance_fee(ctx)
    }

    pub fn update_fee_config(ctx: Context<UpdateFeeConfig>, new_fee_bps: u16) -> Result<()> {
        instructions::treasury::update_fee_config(ctx, new_fee_bps)
    }

    pub fn withdraw_treasury(ctx: Context<WithdrawTreasury>, amount: u64) -> Result<()> {
        instructions::treasury::withdraw_treasury(ctx, amount)
    }

    pub fn set_auto_compound(ctx: Context<SetAutoCompound>, enabled: bool) -> Result<()> {
        instructions::vault::set_auto_compound(ctx, enabled)
    }

    pub fn compound_yield(ctx: Context<CompoundYield>) -> Result<()> {
        instructions::vault::compound_yield(ctx)
    }
}
