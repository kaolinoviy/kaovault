use anchor_lang::prelude::*;
use crate::state::*;
use crate::constants::*;
use crate::errors::*;
use crate::events::*;

#[derive(Accounts)]
pub struct InitializeVault<'info> {
    #[account(
        init,
        payer = owner,
        space = 8 + std::mem::size_of::<VaultState>() + 32,
        seeds = [VAULT_SEED, owner.key().as_ref()],
        bump
    )]
    pub vault_state: Account<'info, VaultState>,
    pub agent_state: Account<'info, AgentState>,
    #[account(mut)]
    pub owner: Signer<'info>,
    pub system_program: Program<'info, System>,
}

#[derive(Accounts)]
pub struct Deposit<'info> {
    #[account(
        mut,
        seeds = [VAULT_SEED, owner.key().as_ref()],
        bump = vault_state.bump,
        has_one = owner @ VaultError::Unauthorized,
    )]
    pub vault_state: Account<'info, VaultState>,
    #[account(mut)]
    pub owner: Signer<'info>,
    pub system_program: Program<'info, System>,
}

#[derive(Accounts)]
pub struct PartialWithdraw<'info> {
    #[account(
        mut,
        seeds = [VAULT_SEED, owner.key().as_ref()],
        bump = vault_state.bump,
        has_one = owner @ VaultError::Unauthorized,
    )]
    pub vault_state: Account<'info, VaultState>,
    #[account(mut)]
    pub owner: Signer<'info>,
}

#[derive(Accounts)]
pub struct EmergencyWithdraw<'info> {
    #[account(
        mut,
        seeds = [VAULT_SEED, owner.key().as_ref()],
        bump = vault_state.bump,
        has_one = owner @ VaultError::Unauthorized,
    )]
    pub vault_state: Account<'info, VaultState>,
    #[account(mut)]
    pub owner: Signer<'info>,
}

#[derive(Accounts)]
pub struct UpdateVaultConfig<'info> {
    #[account(
        mut,
        seeds = [VAULT_SEED, owner.key().as_ref()],
        bump = vault_state.bump,
        has_one = owner @ VaultError::Unauthorized,
    )]
    pub vault_state: Account<'info, VaultState>,
    pub owner: Signer<'info>,
}

#[derive(Accounts)]
pub struct ResetCircuitBreaker<'info> {
    #[account(
        mut,
        seeds = [VAULT_SEED, owner.key().as_ref()],
        bump = vault_state.bump,
        has_one = owner @ VaultError::Unauthorized,
    )]
    pub vault_state: Account<'info, VaultState>,
    pub owner: Signer<'info>,
}

#[derive(Accounts)]
pub struct DistributeYield<'info> {
    #[account(
        mut,
        seeds = [VAULT_SEED, owner.key().as_ref()],
        bump = vault_state.bump,
        has_one = owner @ VaultError::Unauthorized,
    )]
    pub vault_state: Account<'info, VaultState>,
    #[account(mut)]
    pub owner: Signer<'info>,
    #[account(
        seeds = [AGENT_SEED],
        bump = agent_state.bump,
    )]
    pub agent_state: Account<'info, AgentState>,
}

#[derive(Accounts)]
pub struct CloseVault<'info> {
    #[account(
        mut,
        close = owner,
        seeds = [VAULT_SEED, owner.key().as_ref()],
        bump = vault_state.bump,
        has_one = owner @ VaultError::Unauthorized,
    )]
    pub vault_state: Account<'info, VaultState>,
    #[account(mut)]
    pub owner: Signer<'info>,
}


pub fn initialize_vault(ctx: Context<InitializeVault>, risk_profile: RiskProfile, drawdown_threshold_bps: u16) -> Result<()> {
    require!(drawdown_threshold_bps >= 500 && drawdown_threshold_bps <= 5000, VaultError::InvalidDrawdownThreshold);
    require!(ctx.accounts.agent_state.is_active, VaultError::AgentNotAuthorized);

    let v = &mut ctx.accounts.vault_state;
    v.owner = ctx.accounts.owner.key();
    v.deposited_amount = 0;
    v.current_value = 0;
    v.peak_value = 0;
    v.risk_profile = risk_profile;
    v.drawdown_threshold_bps = drawdown_threshold_bps;
    v.is_active = false;
    v.is_circuit_broken = false;
    v.safe_mode = false;
    v.last_decision_slot = 0;
    v.total_decisions = 0;
    v.staking_allocation_bps = 7000;
    v.lending_allocation_bps = 2000;
    v.trading_allocation_bps = 1000;
    v.created_at = Clock::get()?.unix_timestamp;
    v.bump = ctx.bumps.vault_state;
    // ── New fields for performance fee, auto-compound, multi-vault ──
    v.performance_fee_bps = DEFAULT_PERFORMANCE_FEE_BPS;
    v.total_fees_paid = 0;
    v.auto_compound = true;  // auto-compound enabled by default
    v.last_compound_slot = 0;
    v.vault_index = 0;  // first vault for this user
    v.cumulative_yield = 0;
    v.first_deposit_ts = 0;
    Ok(())
}

pub fn deposit(ctx: Context<Deposit>, amount_lamports: u64) -> Result<()> {
    require!(amount_lamports >= 1_000_000, VaultError::DepositTooSmall);
    require!(!ctx.accounts.vault_state.is_circuit_broken, VaultError::CircuitBreakerActive);

    anchor_lang::solana_program::program::invoke(
        &anchor_lang::solana_program::system_instruction::transfer(
            &ctx.accounts.owner.key(),
            &ctx.accounts.vault_state.key(),
            amount_lamports,
        ),
        &[
            ctx.accounts.owner.to_account_info(),
            ctx.accounts.vault_state.to_account_info(),
            ctx.accounts.system_program.to_account_info(),
        ],
    )?;

    let v = &mut ctx.accounts.vault_state;
    v.deposited_amount = v.deposited_amount.checked_add(amount_lamports).ok_or(VaultError::Overflow)?;
    v.current_value = v.current_value.checked_add(amount_lamports).ok_or(VaultError::Overflow)?;
    if v.current_value > v.peak_value {
        v.peak_value = v.current_value;
    }
    if !v.is_active {
        // First deposit: record timestamp for APY calculation
        v.first_deposit_ts = Clock::get()?.unix_timestamp;
    }
    v.is_active = true;

    emit!(DepositEvent {
        vault: v.key(),
        owner: ctx.accounts.owner.key(),
        amount: amount_lamports,
        total_value: v.current_value,
        timestamp: Clock::get()?.unix_timestamp,
    });
    Ok(())
}

pub fn partial_withdraw(ctx: Context<PartialWithdraw>, amount_lamports: u64) -> Result<()> {
    require!(amount_lamports > 0, VaultError::InsufficientFunds);
    let vault_info = ctx.accounts.vault_state.to_account_info();
    let rent = Rent::get()?;
    let rent_exempt_min = rent.minimum_balance(vault_info.data_len());

    let vault_lamports = vault_info.lamports();
    let withdrawable = vault_lamports.checked_sub(rent_exempt_min).ok_or(VaultError::InsufficientFunds)?;
    require!(amount_lamports <= withdrawable, VaultError::InsufficientFunds);

    **vault_info.try_borrow_mut_lamports()? -= amount_lamports;
    **ctx.accounts.owner.try_borrow_mut_lamports()? += amount_lamports;

    let v = &mut ctx.accounts.vault_state;
    // On-chain reality sync
    v.current_value = v.current_value.saturating_sub(amount_lamports);
    v.deposited_amount = v.deposited_amount.saturating_sub(amount_lamports);
    // L-5 FIX: Set peak_value = current_value after withdrawal instead of subtracting
    // the withdrawal amount. This prevents gaming the circuit breaker by repeatedly
    // depositing/withdrawing to artificially lower peak_value.
    v.peak_value = v.current_value;

    if v.current_value == 0 {
        v.is_active = false;
    }

    emit!(WithdrawEvent {
        vault: v.key(),
        owner: ctx.accounts.owner.key(),
        amount: amount_lamports,
        timestamp: Clock::get()?.unix_timestamp,
    });
    Ok(())
}

pub fn emergency_withdraw(ctx: Context<EmergencyWithdraw>) -> Result<()> {
    let vault_info = ctx.accounts.vault_state.to_account_info();
    let rent = Rent::get()?;
    let rent_exempt_min = rent.minimum_balance(vault_info.data_len());

    let vault_lamports = vault_info.lamports();
    let withdrawable = vault_lamports.checked_sub(rent_exempt_min).ok_or(VaultError::InsufficientFunds)?;
    require!(withdrawable > 0, VaultError::InsufficientFunds);

    **vault_info.try_borrow_mut_lamports()? -= withdrawable;
    **ctx.accounts.owner.try_borrow_mut_lamports()? += withdrawable;

    let v = &mut ctx.accounts.vault_state;
    v.current_value = 0;
    v.deposited_amount = 0;
    v.is_active = false;

    emit!(WithdrawEvent {
        vault: v.key(),
        owner: ctx.accounts.owner.key(),
        amount: withdrawable,
        timestamp: Clock::get()?.unix_timestamp,
    });
    Ok(())
}

pub fn update_vault_config(ctx: Context<UpdateVaultConfig>, risk_profile: RiskProfile, drawdown_threshold_bps: u16) -> Result<()> {
    require!(drawdown_threshold_bps >= 500 && drawdown_threshold_bps <= 5000, VaultError::InvalidDrawdownThreshold);
    let v = &mut ctx.accounts.vault_state;
    v.risk_profile = risk_profile;
    v.drawdown_threshold_bps = drawdown_threshold_bps;
    Ok(())
}

pub fn reset_circuit_breaker(ctx: Context<ResetCircuitBreaker>) -> Result<()> {
    let v = &mut ctx.accounts.vault_state;
    require!(v.is_circuit_broken, VaultError::CircuitBreakerNotActive);
    v.is_circuit_broken = false;
    v.safe_mode = false;
    v.peak_value = v.current_value;
    Ok(())
}

pub fn close_vault(ctx: Context<CloseVault>) -> Result<()> {
    let v = &ctx.accounts.vault_state;
    require!(v.current_value == 0, VaultError::VaultNotEmpty);
    require!(v.deposited_amount == 0, VaultError::VaultNotEmpty);
    require!(!v.is_active, VaultError::VaultNotEmpty);
    Ok(())
}

pub fn distribute_yield(ctx: Context<DistributeYield>) -> Result<()> {
    let v = &mut ctx.accounts.vault_state;

    require!(v.is_active, VaultError::VaultNotActive);
    require!(!v.is_circuit_broken, VaultError::CircuitBreakerActive);
    require!(ctx.accounts.agent_state.is_active, VaultError::AgentNotAuthorized);

    let vault_info = ctx.accounts.vault_state.to_account_info();
    let rent_exempt_min = Rent::get()?.minimum_balance(vault_info.data_len());
    let vault_lamports = vault_info.lamports();
    let liquid = vault_lamports.saturating_sub(rent_exempt_min);
    let safe_current_value = liquid;
    
    require!(safe_current_value > v.deposited_amount, VaultError::NoYieldToDistribute);

    let profit = safe_current_value - v.deposited_amount;
    let amount_to_send = profit.min(liquid);
    require!(amount_to_send > 0, VaultError::InsufficientLiquidFunds);

    // Track cumulative yield for APY calculation
    v.cumulative_yield = v.cumulative_yield
        .checked_add(amount_to_send)
        .ok_or(VaultError::Overflow)?;

    **vault_info.try_borrow_mut_lamports()? -= amount_to_send;
    **ctx.accounts.owner.try_borrow_mut_lamports()? += amount_to_send;

    v.current_value = v.current_value.saturating_sub(amount_to_send);
    v.peak_value = v.current_value;

    emit!(YieldDistributedEvent {
        vault: v.key(),
        owner: ctx.accounts.owner.key(),
        amount: amount_to_send,
        timestamp: Clock::get()?.unix_timestamp,
    });

    Ok(())
}

// ── Set Auto-Compound ───────────────────────────────────────────────

#[derive(Accounts)]
pub struct SetAutoCompound<'info> {
    #[account(
        mut,
        seeds = [VAULT_SEED, owner.key().as_ref()],
        bump = vault_state.bump,
        has_one = owner @ VaultError::Unauthorized,
    )]
    pub vault_state: Account<'info, VaultState>,
    pub owner: Signer<'info>,
}

pub fn set_auto_compound(ctx: Context<SetAutoCompound>, enabled: bool) -> Result<()> {
    let v = &mut ctx.accounts.vault_state;
    v.auto_compound = enabled;
    msg!("Auto-compound set to {} for vault {}", enabled, v.owner);
    Ok(())
}

// ── Compound Yield (Agent-callable) ──────────────────────────────────
// Called by the AI agent when auto_compound is enabled.
// Re-invests profit back into the vault after deducting performance fee to treasury.
// Unlike distribute_yield (owner-initiated, sends profit to owner),
// this keeps the profit working in the vault.

#[derive(Accounts)]
pub struct CompoundYield<'info> {
    #[account(
        mut,
        seeds = [VAULT_SEED, vault_state.owner.as_ref()],
        bump = vault_state.bump,
    )]
    pub vault_state: Account<'info, VaultState>,

    #[account(
        mut,
        seeds = [TREASURY_SEED],
        bump = treasury_state.bump,
    )]
    pub treasury_state: Account<'info, TreasuryState>,

    #[account(
        seeds = [AGENT_SEED],
        bump = agent_state.bump,
        constraint = agent_state.is_active @ VaultError::AgentNotAuthorized,
        constraint = agent_state.agent_pubkey == agent.key() @ VaultError::AgentNotAuthorized,
    )]
    pub agent_state: Account<'info, AgentState>,

    #[account(mut)]
    pub agent: Signer<'info>,

    pub system_program: Program<'info, System>,
}

pub fn compound_yield(ctx: Context<CompoundYield>) -> Result<()> {
    let vault = &mut ctx.accounts.vault_state;
    let treasury = &mut ctx.accounts.treasury_state;

    require!(vault.is_active, VaultError::VaultNotActive);
    require!(!vault.is_circuit_broken, VaultError::CircuitBreakerActive);
    require!(vault.auto_compound, VaultError::AutoCompoundDisabled);

    // Calculate profit
    require!(vault.current_value > vault.deposited_amount, VaultError::NoProfitToCompound);
    let profit = vault.current_value
        .checked_sub(vault.deposited_amount)
        .ok_or(VaultError::Overflow)?;

    require!(profit >= MIN_PROFIT_FOR_FEE, VaultError::NoProfitToCompound);

    // Calculate and deduct performance fee
    let fee_bps = vault.performance_fee_bps as u64;
    let fee_amount = profit
        .checked_mul(fee_bps)
        .ok_or(VaultError::Overflow)?
        .checked_div(10_000)
        .ok_or(VaultError::Overflow)?;

    // Transfer fee from vault PDA to treasury PDA
    if fee_amount > 0 {
        let vault_info = vault.to_account_info();
        let treasury_info = treasury.to_account_info();

        **vault_info.try_borrow_mut_lamports()? -= fee_amount;
        **treasury_info.try_borrow_mut_lamports()? += fee_amount;

        vault.total_fees_paid = vault.total_fees_paid
            .checked_add(fee_amount)
            .ok_or(VaultError::Overflow)?;
        vault.current_value = vault.current_value
            .checked_sub(fee_amount)
            .ok_or(VaultError::Overflow)?;
        treasury.total_fees_collected = treasury.total_fees_collected
            .checked_add(fee_amount)
            .ok_or(VaultError::Overflow)?;

        emit!(FeeCollectedEvent {
            vault: vault.key(),
            fee_amount,
            profit,
            fee_bps: vault.performance_fee_bps,
            timestamp: Clock::get()?.unix_timestamp,
        });
    }

    // Compound: increase deposited_amount to match current_value (profit is now "principal")
    let compounded_amount = vault.current_value.saturating_sub(vault.deposited_amount);
    vault.deposited_amount = vault.current_value;
    vault.cumulative_yield = vault.cumulative_yield
        .checked_add(compounded_amount)
        .ok_or(VaultError::Overflow)?;

    // Update peak for circuit breaker reference
    if vault.current_value > vault.peak_value {
        vault.peak_value = vault.current_value;
    }
    vault.last_compound_slot = Clock::get()?.slot;

    emit!(AutoCompoundEvent {
        vault: vault.key(),
        yield_amount: compounded_amount,
        new_value: vault.current_value,
        timestamp: Clock::get()?.unix_timestamp,
    });

    msg!(
        "Yield compounded: {} lamports (fee: {} lamports) for vault {}",
        compounded_amount,
        fee_amount,
        vault.owner
    );

    Ok(())
}
