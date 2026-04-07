use anchor_lang::prelude::*;

pub mod constants;
pub mod errors;
pub mod events;
pub mod state;
pub mod instructions;

use state::*;
use instructions::*;

declare_id!("7ecQJ2tCBJ72wNswxjdexWoin2p3nu7y4totC2Ve3SsX");

#[program]
pub mod kaovault {
    use super::*;

    pub fn register_agent(
        ctx: Context<RegisterAgent>,
        agent_pubkey: Pubkey,
        pyth_sol_feed: Pubkey,
    ) -> Result<()> {
        instructions::agent::register_agent(ctx, agent_pubkey, pyth_sol_feed)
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

    pub fn initialize_multisig(
        ctx: Context<InitializeMultisig>,
        signers: [Pubkey; 5],
        threshold: u8,
        emergency_council: [Pubkey; 3],
    ) -> Result<()> {
        instructions::agent::initialize_multisig(ctx, signers, threshold, emergency_council)
    }

    pub fn emergency_pause(ctx: Context<EmergencyPause>) -> Result<()> {
        instructions::agent::emergency_pause(ctx)
    }

    pub fn emergency_unpause(ctx: Context<EmergencyPause>) -> Result<()> {
        instructions::agent::emergency_unpause(ctx)
    }

    pub fn initialize_vault(ctx: Context<InitializeVault>, risk_profile: RiskProfile, drawdown_threshold_bps: u16, vault_index: u8) -> Result<()> {
        instructions::vault::initialize_vault(ctx, risk_profile, drawdown_threshold_bps, vault_index)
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
        ipfs_cid: [u8; 64],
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
            ipfs_cid,
            staking_bps,
            lending_bps,
            trading_bps,
            confidence_score,
            market_volatility,
            dynamic_drawdown_bps,
        )
    }

    pub fn veto_decision(ctx: Context<VetoDecision>) -> Result<()> {
        instructions::decision::veto_decision(ctx)
    }

    pub fn execute_allocation(ctx: Context<ExecuteAllocation>) -> Result<()> {
        instructions::decision::execute_allocation(ctx)
    }

    pub fn update_vault_value(ctx: Context<UpdateVaultValue>, new_value_lamports: u64) -> Result<()> {
        instructions::decision::update_vault_value(ctx, new_value_lamports)
    }

    pub fn execute_cpi<'info>(ctx: Context<'_, '_, 'info, 'info, ExecuteCpi<'info>>, data: Vec<u8>) -> Result<()> {
        instructions::cpi::execute_cpi(ctx, data)
    }

    pub fn init_treasury(ctx: Context<InitTreasury>) -> Result<()> {
        instructions::treasury::init_treasury(ctx)
    }

    pub fn collect_performance_fee(ctx: Context<CollectPerformanceFee>) -> Result<()> {
        instructions::treasury::collect_performance_fee(ctx)
    }

    pub fn update_protocol_params(ctx: Context<UpdateProtocolParams>, new_params: ProtocolParams) -> Result<()> {
        instructions::governance::update_protocol_params(ctx, new_params)
    }

    pub fn distribute_kao(ctx: Context<DistributeKao>, amount: u64) -> Result<()> {
        instructions::governance::distribute_kao(ctx, amount)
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

    pub fn initialize_governance(
        ctx: Context<InitializeGovernance>,
        team_vesting_schedule: Vec<VestingSchedule>,
    ) -> Result<()> {
        instructions::governance::initialize_governance(ctx, team_vesting_schedule)
    }

    pub fn create_proposal(
        ctx: Context<CreateProposal>,
        title: String,
        description: String,
        proposal_type: ProposalType,
        params: ProposalParams,
    ) -> Result<()> {
        instructions::governance::create_proposal(ctx, title, description, proposal_type, params)
    }

    pub fn cast_vote(ctx: Context<CastVote>, vote_for: bool) -> Result<()> {
        instructions::governance::cast_vote(ctx, vote_for)
    }

    pub fn execute_proposal(ctx: Context<ExecuteProposal>) -> Result<()> {
        instructions::governance::execute_proposal(ctx)
    }

    pub fn initialize_insurance_fund(
        ctx: Context<InitializeInsuranceFund>,
        council_members: [Pubkey; 5],
    ) -> Result<()> {
        instructions::insurance::initialize_insurance_fund(ctx, council_members)
    }

    pub fn deposit_to_insurance(ctx: Context<DepositToInsurance>, amount_lamports: u64) -> Result<()> {
        instructions::insurance::deposit_to_insurance(ctx, amount_lamports)
    }

    pub fn submit_insurance_claim(
        ctx: Context<SubmitInsuranceClaim>,
        claim_type: ClaimType,
        description: String,
        claimed_amount: u64,
        evidence_hash: [u8; 32],
    ) -> Result<()> {
        instructions::insurance::submit_insurance_claim(ctx, claim_type, description, claimed_amount, evidence_hash)
    }

    pub fn review_insurance_claim(ctx: Context<ReviewInsuranceClaim>, approved: bool) -> Result<()> {
        instructions::insurance::review_insurance_claim(ctx, approved)
    }

    pub fn payout_insurance_claim(ctx: Context<PayoutInsuranceClaim>) -> Result<()> {
        instructions::insurance::payout_insurance_claim(ctx)
    }
}
