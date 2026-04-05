use anchor_lang::prelude::*;
use anchor_lang::system_program;

use crate::constants::*;
use crate::errors::VaultError;
use crate::events::*;
use crate::state::*;

// ── Initialize Protocol Treasury ──────────────────────────────────────────

#[derive(Accounts)]
pub struct InitTreasury<'info> {
    #[account(
        init,
        payer = authority,
        space = 8 + 32 + 8 + 8 + 8 + 1,
        seeds = [TREASURY_SEED],
        bump,
    )]
    pub treasury_state: Account<'info, TreasuryState>,

    #[account(mut)]
    pub authority: Signer<'info>,

    pub system_program: Program<'info, System>,
}

pub fn init_treasury(ctx: Context<InitTreasury>) -> Result<()> {
    let treasury = &mut ctx.accounts.treasury_state;
    treasury.authority = ctx.accounts.authority.key();
    treasury.total_fees_collected = 0;
    treasury.total_withdrawals = 0;
    treasury.created_at = Clock::get()?.unix_timestamp;
    treasury.bump = ctx.bumps.treasury_state;

    msg!("Treasury initialized by {}", treasury.authority);
    Ok(())
}

// ── Collect Performance Fee ─────────────────────────────────────────────
// Called by the agent after update_vault_value detects profit.
// Deducts fee from vault profit and transfers to treasury PDA.

#[derive(Accounts)]
pub struct CollectPerformanceFee<'info> {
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

pub fn collect_performance_fee(ctx: Context<CollectPerformanceFee>) -> Result<()> {
    let vault = &mut ctx.accounts.vault_state;
    let treasury = &mut ctx.accounts.treasury_state;

    // Only collect fee if there is realized profit
    require!(vault.current_value > vault.deposited_amount, VaultError::NoProfitToCompound);

    let profit = vault.current_value
        .checked_sub(vault.deposited_amount)
        .ok_or(VaultError::Overflow)?;

    require!(profit >= MIN_PROFIT_FOR_FEE, VaultError::NoProfitToCompound);

    let fee_bps = vault.performance_fee_bps as u64;
    let fee_amount = profit
        .checked_mul(fee_bps)
        .ok_or(VaultError::Overflow)?
        .checked_div(10_000)
        .ok_or(VaultError::Overflow)?;

    if fee_amount == 0 {
        return Ok(());
    }

    // Transfer fee from vault PDA to treasury PDA via system_program
    // Vault PDA signs via seeds
    let owner_key = vault.owner;
    let seeds = &[
        VAULT_SEED,
        owner_key.as_ref(),
        &[vault.bump],
    ];
    let signer_seeds = &[&seeds[..]];

    let vault_info = vault.to_account_info();
    let treasury_info = treasury.to_account_info();

    // Direct lamport transfer from vault PDA
    **vault_info.try_borrow_mut_lamports()? -= fee_amount;
    **treasury_info.try_borrow_mut_lamports()? += fee_amount;

    // Update tracking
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

    msg!(
        "Performance fee collected: {} lamports from vault {}",
        fee_amount,
        vault.owner
    );

    Ok(())
}

// ── Update Fee Config ───────────────────────────────────────────────────
// Vault owner can adjust their performance fee (within limits)

#[derive(Accounts)]
pub struct UpdateFeeConfig<'info> {
    #[account(
        mut,
        has_one = owner,
        seeds = [VAULT_SEED, owner.key().as_ref()],
        bump = vault_state.bump,
    )]
    pub vault_state: Account<'info, VaultState>,

    pub owner: Signer<'info>,
}

pub fn update_fee_config(ctx: Context<UpdateFeeConfig>, new_fee_bps: u16) -> Result<()> {
    require!(new_fee_bps <= MAX_PERFORMANCE_FEE_BPS, VaultError::FeeTooHigh);

    let vault = &mut ctx.accounts.vault_state;
    vault.performance_fee_bps = new_fee_bps;

    msg!(
        "Fee config updated: fee_bps={} for vault {}",
        new_fee_bps,
        vault.owner
    );

    Ok(())
}

// ── Withdraw Treasury ───────────────────────────────────────────────────
// Protocol authority can withdraw accumulated fees

#[derive(Accounts)]
pub struct WithdrawTreasury<'info> {
    #[account(
        mut,
        seeds = [TREASURY_SEED],
        bump = treasury_state.bump,
        has_one = authority,
    )]
    pub treasury_state: Account<'info, TreasuryState>,

    #[account(mut)]
    pub authority: Signer<'info>,

    pub system_program: Program<'info, System>,
}

pub fn withdraw_treasury(ctx: Context<WithdrawTreasury>, amount: u64) -> Result<()> {
    let treasury = &mut ctx.accounts.treasury_state;
    let available = treasury.total_fees_collected
        .checked_sub(treasury.total_withdrawals)
        .ok_or(VaultError::InsufficientFunds)?;

    require!(amount <= available, VaultError::InsufficientFunds);

    // Transfer from treasury PDA to authority
    let treasury_info = treasury.to_account_info();
    let authority_info = ctx.accounts.authority.to_account_info();

    **treasury_info.try_borrow_mut_lamports()? -= amount;
    **authority_info.try_borrow_mut_lamports()? += amount;

    treasury.total_withdrawals = treasury.total_withdrawals
        .checked_add(amount)
        .ok_or(VaultError::Overflow)?;

    emit!(TreasuryWithdrawalEvent {
        authority: ctx.accounts.authority.key(),
        amount,
        remaining: treasury.total_fees_collected.saturating_sub(treasury.total_withdrawals),
        timestamp: Clock::get()?.unix_timestamp,
    });

    msg!("Treasury withdrawal: {} lamports to {}", amount, ctx.accounts.authority.key());

    Ok(())
}
