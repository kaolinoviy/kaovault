use anchor_lang::prelude::*;
use anchor_spl::token::{self, Mint, MintTo, Burn, Token, TokenAccount};
use anchor_spl::associated_token::AssociatedToken;
use crate::state::*;
use crate::constants::*;
use crate::errors::*;
use crate::events::*;

#[derive(Accounts)]
#[instruction(risk_profile: RiskProfile, drawdown_threshold_bps: u16, vault_index: u8)]
pub struct InitializeVault<'info> {
    #[account(
        init,
        payer = owner,
        space = 8 + std::mem::size_of::<VaultState>() + 32,
        seeds = [VAULT_SEED, owner.key().as_ref(), &[vault_index]],
        bump
    )]
    pub vault_state: Account<'info, VaultState>,
    #[account(
        seeds = [AGENT_SEED],
        bump = agent_state.bump,
    )]
    pub agent_state: Account<'info, AgentState>,
    // lp share token mint — one per vault, vault pda is the mint authority
    #[account(
        init,
        payer = owner,
        mint::decimals = 9,
        mint::authority = vault_state,
        seeds = [LP_MINT_SEED, owner.key().as_ref(), &[vault_index]],
        bump
    )]
    pub lp_mint: Account<'info, Mint>,
    #[account(mut)]
    pub owner: Signer<'info>,
    pub token_program: Program<'info, Token>,
    pub system_program: Program<'info, System>,
    pub rent: Sysvar<'info, Rent>,
}

#[derive(Accounts)]
pub struct Deposit<'info> {
    #[account(
        mut,
        seeds = [VAULT_SEED, owner.key().as_ref(), &[vault_state.vault_index]],
        bump = vault_state.bump,
        has_one = owner @ VaultError::Unauthorized,
    )]
    pub vault_state: Account<'info, VaultState>,
    // lp mint for this vault — tokens minted proportionally to deposit
    #[account(
        mut,
        seeds = [LP_MINT_SEED, owner.key().as_ref(), &[vault_state.vault_index]],
        bump,
        constraint = lp_mint.key() == vault_state.lp_mint @ VaultError::Unauthorized,
    )]
    pub lp_mint: Account<'info, Mint>,
    // user's lp token account — created on first deposit if absent
    #[account(
        init_if_needed,
        payer = owner,
        associated_token::mint = lp_mint,
        associated_token::authority = owner,
    )]
    pub user_lp_account: Account<'info, TokenAccount>,
    #[account(mut)]
    pub owner: Signer<'info>,
    pub token_program: Program<'info, Token>,
    pub associated_token_program: Program<'info, AssociatedToken>,
    pub system_program: Program<'info, System>,
    pub rent: Sysvar<'info, Rent>,
}

#[derive(Accounts)]
pub struct PartialWithdraw<'info> {
    #[account(
        mut,
        seeds = [VAULT_SEED, owner.key().as_ref(), &[vault_state.vault_index]],
        bump = vault_state.bump,
        has_one = owner @ VaultError::Unauthorized,
    )]
    pub vault_state: Account<'info, VaultState>,
    // lp mint — burned proportionally on partial withdrawal
    #[account(
        mut,
        seeds = [LP_MINT_SEED, owner.key().as_ref(), &[vault_state.vault_index]],
        bump,
        constraint = lp_mint.key() == vault_state.lp_mint @ VaultError::Unauthorized,
    )]
    pub lp_mint: Account<'info, Mint>,
    #[account(
        mut,
        associated_token::mint = lp_mint,
        associated_token::authority = owner,
    )]
    pub user_lp_account: Account<'info, TokenAccount>,
    #[account(mut)]
    pub owner: Signer<'info>,
    pub token_program: Program<'info, Token>,
    pub associated_token_program: Program<'info, AssociatedToken>,
}

#[derive(Accounts)]
pub struct EmergencyWithdraw<'info> {
    #[account(
        mut,
        seeds = [VAULT_SEED, owner.key().as_ref(), &[vault_state.vault_index]],
        bump = vault_state.bump,
        has_one = owner @ VaultError::Unauthorized,
    )]
    pub vault_state: Account<'info, VaultState>,
    // burns all remaining lp tokens on full emergency exit
    #[account(
        mut,
        seeds = [LP_MINT_SEED, owner.key().as_ref(), &[vault_state.vault_index]],
        bump,
        constraint = lp_mint.key() == vault_state.lp_mint @ VaultError::Unauthorized,
    )]
    pub lp_mint: Account<'info, Mint>,
    #[account(
        mut,
        associated_token::mint = lp_mint,
        associated_token::authority = owner,
    )]
    pub user_lp_account: Account<'info, TokenAccount>,
    #[account(mut)]
    pub owner: Signer<'info>,
    pub token_program: Program<'info, Token>,
    pub associated_token_program: Program<'info, AssociatedToken>,
}

#[derive(Accounts)]
pub struct UpdateVaultConfig<'info> {
    #[account(
        mut,
        seeds = [VAULT_SEED, owner.key().as_ref(), &[vault_state.vault_index]],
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
        seeds = [VAULT_SEED, owner.key().as_ref(), &[vault_state.vault_index]],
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
        seeds = [VAULT_SEED, owner.key().as_ref(), &[vault_state.vault_index]],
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
    #[account(
        mut,
        seeds = [TREASURY_SEED],
        bump = treasury_state.bump,
    )]
    pub treasury_state: Account<'info, TreasuryState>,
}

#[derive(Accounts)]
pub struct CloseVault<'info> {
    #[account(
        mut,
        close = owner,
        seeds = [VAULT_SEED, owner.key().as_ref(), &[vault_state.vault_index]],
        bump = vault_state.bump,
        has_one = owner @ VaultError::Unauthorized,
    )]
    pub vault_state: Account<'info, VaultState>,
    #[account(mut)]
    pub owner: Signer<'info>,
}


pub fn initialize_vault(ctx: Context<InitializeVault>, risk_profile: RiskProfile, drawdown_threshold_bps: u16, vault_index: u8) -> Result<()> {
    require!(vault_index < MAX_VAULTS_PER_USER, VaultError::InvalidVaultIndex);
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
    v.performance_fee_bps = DEFAULT_PERFORMANCE_FEE_BPS;
    v.total_fees_paid = 0;
    v.auto_compound = true;
    v.last_compound_slot = 0;
    v.vault_index = vault_index;
    v.cumulative_yield = 0;
    v.first_deposit_ts = 0;
    v.lp_mint = ctx.accounts.lp_mint.key();
    v.total_lp_supply = 0;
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

    // 1:1 on first deposit, proportional thereafter
    let current_value = ctx.accounts.vault_state.current_value;
    let total_supply = ctx.accounts.vault_state.total_lp_supply;
    let lp_to_mint: u64 = if total_supply == 0 || current_value == 0 {
        amount_lamports
    } else {
        (amount_lamports as u128)
            .checked_mul(total_supply as u128)
            .and_then(|x| x.checked_div(current_value as u128))
            .unwrap_or(amount_lamports as u128) as u64
    };

    // vault pda signs the mint_to cpi
    let vault_bump = ctx.accounts.vault_state.bump;
    let vault_owner = ctx.accounts.vault_state.owner;
    let vault_index = ctx.accounts.vault_state.vault_index;
    let seeds: &[&[u8]] = &[VAULT_SEED, vault_owner.as_ref(), &[vault_index], &[vault_bump]];
    let signer = &[seeds];

    if lp_to_mint > 0 {
        token::mint_to(
            CpiContext::new_with_signer(
                ctx.accounts.token_program.to_account_info(),
                MintTo {
                    mint: ctx.accounts.lp_mint.to_account_info(),
                    to: ctx.accounts.user_lp_account.to_account_info(),
                    authority: ctx.accounts.vault_state.to_account_info(),
                },
                signer,
            ),
            lp_to_mint,
        )?;
    }

    let v = &mut ctx.accounts.vault_state;
    v.deposited_amount = v.deposited_amount.checked_add(amount_lamports).ok_or(VaultError::Overflow)?;
    v.current_value = v.current_value.checked_add(amount_lamports).ok_or(VaultError::Overflow)?;
    if v.current_value > v.peak_value {
        v.peak_value = v.current_value;
    }
    if v.first_deposit_ts == 0 {
        v.first_deposit_ts = Clock::get()?.unix_timestamp;
    }
    v.is_active = true;
    v.total_lp_supply = v.total_lp_supply.checked_add(lp_to_mint).ok_or(VaultError::Overflow)?;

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

    // lp tokens to burn: proportional to the fraction being withdrawn
    let current_value = ctx.accounts.vault_state.current_value;
    let total_supply = ctx.accounts.vault_state.total_lp_supply;
    let lp_to_burn: u64 = if total_supply == 0 || current_value == 0 {
        0
    } else {
        ((amount_lamports as u128)
            .checked_mul(total_supply as u128)
            .and_then(|x| x.checked_div(current_value as u128))
            .unwrap_or(0)) as u64
    };

    if lp_to_burn > 0 && ctx.accounts.user_lp_account.amount >= lp_to_burn {
        token::burn(
            CpiContext::new(
                ctx.accounts.token_program.to_account_info(),
                Burn {
                    mint: ctx.accounts.lp_mint.to_account_info(),
                    from: ctx.accounts.user_lp_account.to_account_info(),
                    authority: ctx.accounts.owner.to_account_info(),
                },
            ),
            lp_to_burn,
        )?;
    }

    **vault_info.try_borrow_mut_lamports()? -= amount_lamports;
    **ctx.accounts.owner.try_borrow_mut_lamports()? += amount_lamports;

    let v = &mut ctx.accounts.vault_state;
    v.current_value = v.current_value.saturating_sub(amount_lamports);
    v.deposited_amount = v.deposited_amount.saturating_sub(amount_lamports);
    v.peak_value = v.current_value;
    v.total_lp_supply = v.total_lp_supply.saturating_sub(lp_to_burn);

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

    // burn all remaining lp tokens on full exit
    let user_lp_balance = ctx.accounts.user_lp_account.amount;
    if user_lp_balance > 0 {
        token::burn(
            CpiContext::new(
                ctx.accounts.token_program.to_account_info(),
                Burn {
                    mint: ctx.accounts.lp_mint.to_account_info(),
                    from: ctx.accounts.user_lp_account.to_account_info(),
                    authority: ctx.accounts.owner.to_account_info(),
                },
            ),
            user_lp_balance,
        )?;
    }

    **vault_info.try_borrow_mut_lamports()? -= withdrawable;
    **ctx.accounts.owner.try_borrow_mut_lamports()? += withdrawable;

    let v = &mut ctx.accounts.vault_state;
    v.current_value = 0;
    v.deposited_amount = 0;
    v.is_active = false;
    v.total_lp_supply = v.total_lp_supply.saturating_sub(user_lp_balance);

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
    require!(ctx.accounts.vault_state.is_active, VaultError::VaultNotActive);
    require!(!ctx.accounts.vault_state.is_circuit_broken, VaultError::CircuitBreakerActive);
    require!(ctx.accounts.agent_state.is_active, VaultError::AgentNotAuthorized);

    let vault_info = ctx.accounts.vault_state.to_account_info();
    let rent_exempt_min = Rent::get()?.minimum_balance(vault_info.data_len());
    let vault_lamports = vault_info.lamports();
    let liquid = vault_lamports.saturating_sub(rent_exempt_min);
    
    let deposited_amount = ctx.accounts.vault_state.deposited_amount;
    let performance_fee_bps = ctx.accounts.vault_state.performance_fee_bps;
    
    require!(liquid > deposited_amount, VaultError::NoYieldToDistribute);

    let profit = liquid - deposited_amount;
    require!(profit > 0, VaultError::InsufficientLiquidFunds);

    let fee = (profit as u128)
        .checked_mul(performance_fee_bps as u128)
        .ok_or(VaultError::Overflow)? / 10_000;

    let owner_amount = profit.checked_sub(fee as u64).ok_or(VaultError::Overflow)?;
    let amount_to_send = owner_amount.min(liquid);
    require!(amount_to_send > 0, VaultError::InsufficientLiquidFunds);

    let vault_key = ctx.accounts.vault_state.key();
    let owner_key = ctx.accounts.owner.key();

    if fee > 0 {
        let treasury_info = ctx.accounts.treasury_state.to_account_info();
        **vault_info.try_borrow_mut_lamports()? -= fee as u64;
        **treasury_info.try_borrow_mut_lamports()? += fee as u64;

        let v = &mut ctx.accounts.vault_state;
        v.total_fees_paid = v.total_fees_paid
            .checked_add(fee as u64)
            .ok_or(VaultError::Overflow)?;
        
        let treasury = &mut ctx.accounts.treasury_state;
        treasury.total_fees_collected = treasury.total_fees_collected
            .checked_add(fee as u64)
            .ok_or(VaultError::Overflow)?;

        emit!(FeeCollectedEvent {
            vault: vault_key,
            fee_amount: fee as u64,
            profit,
            fee_bps: performance_fee_bps,
            timestamp: Clock::get()?.unix_timestamp,
        });
    }

    **vault_info.try_borrow_mut_lamports()? -= amount_to_send;
    **ctx.accounts.owner.try_borrow_mut_lamports()? += amount_to_send;

    let v = &mut ctx.accounts.vault_state;
    v.cumulative_yield = v.cumulative_yield
        .checked_add(profit)
        .ok_or(VaultError::Overflow)?;

    v.current_value = v.current_value.saturating_sub(amount_to_send + fee as u64);
    v.peak_value = v.current_value;

    emit!(YieldDistributedEvent {
        vault: vault_key,
        owner: owner_key,
        amount: amount_to_send,
        timestamp: Clock::get()?.unix_timestamp,
    });

    Ok(())
}

#[derive(Accounts)]
pub struct SetAutoCompound<'info> {
    #[account(
        mut,
        seeds = [VAULT_SEED, owner.key().as_ref(), &[vault_state.vault_index]],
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

#[derive(Accounts)]
pub struct CompoundYield<'info> {
    #[account(
        mut,
        seeds = [VAULT_SEED, vault_state.owner.as_ref(), &[vault_state.vault_index]],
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

    let profit = vault.current_value.saturating_sub(vault.deposited_amount);
    require!(profit >= MIN_PROFIT_FOR_FEE, VaultError::NoProfitToCompound);

    let fee_bps = vault.performance_fee_bps as u64;
    let fee = (profit as u128)
        .checked_mul(fee_bps)
        .ok_or(VaultError::Overflow)? / 10_000;

    if fee > 0 {
        let vault_info = vault.to_account_info();
        let treasury_info = treasury.to_account_info();

        **vault_info.try_borrow_mut_lamports()? -= fee as u64;
        **treasury_info.try_borrow_mut_lamports()? += fee as u64;

        vault.total_fees_paid = vault.total_fees_paid
            .checked_add(fee as u64)
            .ok_or(VaultError::Overflow)?;
        vault.current_value = vault.current_value
            .checked_sub(fee as u64)
            .ok_or(VaultError::Overflow)?;
        treasury.total_fees_collected = treasury.total_fees_collected
            .checked_add(fee as u64)
            .ok_or(VaultError::Overflow)?;

        emit!(FeeCollectedEvent {
            vault: vault.key(),
            fee_amount: fee as u64,
            profit,
            fee_bps: vault.performance_fee_bps,
            timestamp: Clock::get()?.unix_timestamp,
        });
    }

    vault.deposited_amount = vault.current_value;
    vault.cumulative_yield = vault.cumulative_yield
        .checked_add(profit)
        .ok_or(VaultError::Overflow)?;

    if vault.peak_value == 0 {
        vault.peak_value = vault.current_value;
    }
    vault.last_compound_slot = Clock::get()?.slot;

    emit!(AutoCompoundEvent {
        vault: vault.key(),
        yield_amount: profit,
        new_value: vault.current_value,
        timestamp: Clock::get()?.unix_timestamp,
    });

    msg!(
        "yield compounded: {} lamports (fee: {} lamports) for vault {}",
        profit,
        fee as u64,
        vault.owner
    );

    Ok(())
}
