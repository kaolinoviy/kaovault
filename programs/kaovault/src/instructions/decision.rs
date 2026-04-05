use anchor_lang::prelude::*;
use pyth_sdk_solana::load_price_feed_from_account_info;
use crate::state::*;
use crate::constants::*;
use crate::errors::*;
use crate::events::*;

#[derive(Accounts)]
pub struct SubmitDecision<'info> {
    #[account(
        mut,
        seeds = [VAULT_SEED, vault_state.owner.as_ref()],
        bump = vault_state.bump,
    )]
    pub vault_state: Account<'info, VaultState>,
    #[account(
        seeds = [AGENT_SEED],
        bump = agent_state.bump,
    )]
    pub agent_state: Account<'info, AgentState>,
    #[account(
        init,
        payer = agent,
        space = 8 + std::mem::size_of::<DecisionRecord>() + 16,
        seeds = [DECISION_SEED, vault_state.key().as_ref(), vault_state.total_decisions.to_le_bytes().as_ref()],
        bump
    )]
    pub decision_record: Account<'info, DecisionRecord>,
    
    /// CHECK: Address validated inside instruction
    pub pyth_sol_feed: AccountInfo<'info>,

    #[account(
        mut,
        constraint = agent.key() == agent_state.agent_pubkey @ VaultError::AgentNotAuthorized
    )]
    pub agent: Signer<'info>,
    pub system_program: Program<'info, System>
}

#[derive(Accounts)]
pub struct ExecuteAllocation<'info> {
    #[account(
        mut,
        seeds = [VAULT_SEED, vault_state.owner.as_ref()],
        bump = vault_state.bump,
    )]
    pub vault_state: Account<'info, VaultState>,
    #[account(
        mut,
        seeds = [AGENT_SEED],
        bump = agent_state.bump,
    )]
    pub agent_state: Account<'info, AgentState>,
    #[account(
        mut,
        seeds = [
            DECISION_SEED,
            vault_state.key().as_ref(),
            decision_record.sequence.to_le_bytes().as_ref()
        ],
        bump = decision_record.bump,
        constraint = decision_record.vault == vault_state.key() @ VaultError::InvalidDecision,
        constraint = !decision_record.executed @ VaultError::AlreadyExecuted,
    )]
    pub decision_record: Account<'info, DecisionRecord>,
    #[account(
        mut, // FIX: Agent signs execution
        constraint = agent.key() == agent_state.agent_pubkey @ VaultError::AgentNotAuthorized
    )]
    pub agent: Signer<'info>,
}

#[derive(Accounts)]
pub struct UpdateVaultValue<'info> {
    #[account(
        mut,
        seeds = [VAULT_SEED, vault_state.owner.as_ref()],
        bump = vault_state.bump,
    )]
    pub vault_state: Account<'info, VaultState>,
    #[account(
        seeds = [AGENT_SEED],
        bump = agent_state.bump,
    )]
    pub agent_state: Account<'info, AgentState>,
    #[account(
        constraint = agent.key() == agent_state.agent_pubkey @ VaultError::AgentNotAuthorized
    )]
    pub agent: Signer<'info>,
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
    let expected_feed = PYTH_SOL_USD_FEED.parse::<Pubkey>().map_err(|_| VaultError::InvalidPythFeed)?;
    require!(ctx.accounts.pyth_sol_feed.key() == expected_feed, VaultError::InvalidPythFeed);

    let price_feed = load_price_feed_from_account_info(&ctx.accounts.pyth_sol_feed).map_err(|_| VaultError::InvalidPythFeed)?;
    let clock = Clock::get()?;
    let current_price = price_feed.get_price_no_older_than(clock.unix_timestamp, PYTH_MAX_STALENESS_SECONDS).ok_or(VaultError::StalePythPrice)?;

    let sol_price_usd_cents = if current_price.expo < 0 {
        let shift = 10_u64.checked_pow((-current_price.expo).try_into().unwrap_or(0)).unwrap_or(1);
        (current_price.price.max(0) as u64).checked_mul(100).unwrap_or(0) / shift.max(1)
    } else {
        let shift = 10_u64.checked_pow(current_price.expo.try_into().unwrap_or(0)).unwrap_or(1);
        (current_price.price.max(0) as u64).checked_mul(shift).unwrap_or(0).checked_mul(100).unwrap_or(0)
    };

    let vault = &ctx.accounts.vault_state;
    require!(vault.is_active, VaultError::VaultNotActive);
    require!(!vault.is_circuit_broken, VaultError::CircuitBreakerActive);
    require!(ctx.accounts.agent_state.is_active, VaultError::AgentNotAuthorized);

    let total = (staking_bps as u32).checked_add(lending_bps as u32).ok_or(VaultError::Overflow)?.checked_add(trading_bps as u32).ok_or(VaultError::Overflow)?;
    require!(total == MAX_BPS, VaultError::InvalidAllocation);
    require!(vault.risk_profile.validate_allocation(staking_bps, trading_bps), VaultError::RiskProfileViolation);
    
    // Checked difference to avoid underflows
    let slots_passed = clock.slot.saturating_sub(vault.last_decision_slot);
    require!(slots_passed >= MIN_DECISION_INTERVAL_SLOTS, VaultError::TooFrequentDecisions);

    let safe_mode_triggered = confidence_score < CONFIDENCE_THRESHOLD || market_volatility > VOLATILITY_SAFE_THRESHOLD;

    let r = &mut ctx.accounts.decision_record;
    r.vault = vault.key();
    r.decision_hash = decision_hash;
    r.confidence_score = confidence_score;
    r.market_volatility = market_volatility;
    r.sol_price_usd_cents = sol_price_usd_cents;
    r.timestamp = clock.unix_timestamp;
    r.slot = clock.slot;
    r.executed = false;
    r.safe_mode_triggered = safe_mode_triggered;
    r.sequence = vault.total_decisions;
    r.bump = ctx.bumps.decision_record;
    r.cpi_executions = 0;
    
    // Agent can only make the limit stricter (lower value) than the user's base limit, 
    // or set it back to the user's base limit.
    if dynamic_drawdown_bps > 0 && dynamic_drawdown_bps <= vault.drawdown_threshold_bps {
        r.dynamic_drawdown_limit_bps = dynamic_drawdown_bps;
    } else {
        r.dynamic_drawdown_limit_bps = vault.drawdown_threshold_bps;
    }

    if safe_mode_triggered {
        r.staking_bps = 10_000;
        r.lending_bps = 0;
        r.trading_bps = 0;
    } else {
        r.staking_bps = staking_bps;
        r.lending_bps = lending_bps;
        r.trading_bps = trading_bps;
    }

    emit!(DecisionSubmittedEvent {
        vault: vault.key(),
        decision_hash,
        confidence_score,
        market_volatility,
        safe_mode_triggered,
        staking_bps: r.staking_bps,
        lending_bps: r.lending_bps,
        trading_bps: r.trading_bps,
        sequence: vault.total_decisions,
        slot: clock.slot,
    });

    Ok(())
}


pub fn execute_allocation(ctx: Context<ExecuteAllocation>) -> Result<()> {
    require!(ctx.accounts.vault_state.is_active, VaultError::VaultNotActive);
    require!(!ctx.accounts.vault_state.is_circuit_broken, VaultError::CircuitBreakerActive);

    let staking = ctx.accounts.decision_record.staking_bps;
    let lending = ctx.accounts.decision_record.lending_bps;
    let trading = ctx.accounts.decision_record.trading_bps;
    let safe_mode = ctx.accounts.decision_record.safe_mode_triggered;
    let new_limit = ctx.accounts.decision_record.dynamic_drawdown_limit_bps;
    let sequence = ctx.accounts.decision_record.sequence;
    let slot = ctx.accounts.decision_record.slot;

    let v = &mut ctx.accounts.vault_state;
    // On-chain reality sync
    v.staking_allocation_bps = staking;
    v.lending_allocation_bps = lending;
    v.trading_allocation_bps = trading;
    v.safe_mode = safe_mode;
    v.dynamic_drawdown_limit_bps = new_limit;
    v.last_decision_slot = slot;
    v.total_decisions = v.total_decisions.checked_add(1).ok_or(VaultError::Overflow)?;

    ctx.accounts.decision_record.executed = true;
    ctx.accounts.agent_state.decisions_executed = ctx.accounts.agent_state.decisions_executed.checked_add(1).ok_or(VaultError::Overflow)?;

    emit!(AllocationExecutedEvent {
        vault: v.key(),
        staking_bps: staking,
        lending_bps: lending,
        trading_bps: trading,
        safe_mode,
        sequence,
    });
    Ok(())
}

pub fn update_vault_value(ctx: Context<UpdateVaultValue>, new_value_lamports: u64) -> Result<()> {
    let v = &mut ctx.accounts.vault_state;
    require!(v.is_active, VaultError::VaultNotActive);
    require!(!v.is_circuit_broken, VaultError::CircuitBreakerActive);
    require!(ctx.accounts.agent_state.is_active, VaultError::AgentNotAuthorized);

    // S-1 FIX: Bound the per-call delta to ±MAX_VALUE_DELTA_BPS of current_value.
    // This prevents a compromised agent from arbitrarily inflating or deflating the value.
    // First update after deposit (current_value > 0) is bounded; zero-value vaults skip the check.
    if v.current_value > 0 {
        let max_delta = (v.current_value as u128)
            .checked_mul(MAX_VALUE_DELTA_BPS as u128)
            .unwrap_or(0)
            / 10_000;
        let delta = if new_value_lamports > v.current_value {
            (new_value_lamports - v.current_value) as u128
        } else {
            (v.current_value - new_value_lamports) as u128
        };
        require!(delta <= max_delta, VaultError::ValueDeltaExceeded);
    }

    v.current_value = new_value_lamports;
    if new_value_lamports > v.peak_value {
        v.peak_value = new_value_lamports;
    }

    if v.peak_value > 0 && new_value_lamports < v.peak_value {
        let loss = v.peak_value - new_value_lamports;
        let drawdown_bps = ((loss as u128 * 10_000) / v.peak_value as u128) as u16;
        
        let active_limit = if v.dynamic_drawdown_limit_bps > 0 && v.dynamic_drawdown_limit_bps <= v.drawdown_threshold_bps {
            v.dynamic_drawdown_limit_bps
        } else {
            v.drawdown_threshold_bps
        };

        if drawdown_bps >= active_limit {
            v.is_circuit_broken = true;
            emit!(CircuitBreakerTriggeredEvent {
                vault: v.key(),
                drawdown_bps,
                threshold_bps: active_limit,
                current_value: new_value_lamports,
                peak_value: v.peak_value,
                timestamp: Clock::get()?.unix_timestamp,
            });
        }
    }
    Ok(())
}
