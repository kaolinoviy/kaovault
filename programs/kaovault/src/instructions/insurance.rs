use anchor_lang::prelude::*;
use anchor_spl::token::{self, Token, TokenAccount, Mint, Transfer};

use crate::state::*;
use crate::constants::*;
use crate::errors::*;
use crate::events::*;

#[derive(Accounts)]
pub struct InitializeInsuranceFund<'info> {
    #[account(
        init,
        payer = authority,
        space = 8 + std::mem::size_of::<InsuranceFund>(),
        seeds = [INSURANCE_SEED],
        bump
    )]
    pub insurance_fund: Account<'info, InsuranceFund>,
    
    #[account(
        init,
        payer = authority,
        space = 0,
        seeds = [INSURANCE_VAULT_SEED],
        bump
    )]
    // pda for sol insurance payouts
    pub insurance_vault: AccountInfo<'info>,
    
    #[account(
        init,
        payer = authority,
        mint::decimals = 9,
        mint::authority = insurance_fund,
        seeds = [INSURANCE_TOKEN_SEED],
        bump
    )]
    pub insurance_token_mint: Account<'info, Mint>,
    
    #[account(
        init,
        payer = authority,
        token::mint = insurance_token_mint,
        token::authority = insurance_fund,
        seeds = [INSURANCE_TOKEN_ACCOUNT_SEED],
        bump
    )]
    pub insurance_token_account: Account<'info, TokenAccount>,
    
    #[account(mut)]
    pub authority: Signer<'info>,
    pub token_program: Program<'info, Token>,
    pub system_program: Program<'info, System>,
    pub rent: Sysvar<'info, Rent>,
}

#[derive(Accounts)]
pub struct DepositToInsurance<'info> {
    #[account(
        mut,
        seeds = [INSURANCE_SEED],
        bump = insurance_fund.bump,
    )]
    pub insurance_fund: Account<'info, InsuranceFund>,
    
    #[account(
        mut,
        seeds = [INSURANCE_VAULT_SEED],
        bump = insurance_fund.vault_bump,
    )]
    pub insurance_vault: AccountInfo<'info>,
    
    #[account(
        mut,
        seeds = [TREASURY_SEED],
        bump = treasury.bump,
        has_one = authority @ VaultError::Unauthorized,
    )]
    pub treasury: Account<'info, TreasuryState>,
    
    #[account(mut)]
    pub authority: Signer<'info>,
    pub system_program: Program<'info, System>,
}

#[derive(Accounts)]
pub struct SubmitInsuranceClaim<'info> {
    #[account(
        mut,
        seeds = [INSURANCE_SEED],
        bump = insurance_fund.bump,
    )]
    pub insurance_fund: Account<'info, InsuranceFund>,
    
    #[account(
        init,
        payer = claimant,
        // 8 discriminator + fixed fields + description string (max 500 bytes)
        space = 8 + 32 + 32 + 32 + 1 + (4 + 500) + 8 + 32 + 1 + 1 + 1 + 8 + 8 + 1 + 8 + 1,
        seeds = [CLAIM_SEED, insurance_fund.claim_count.to_le_bytes().as_ref()],
        bump
    )]
    pub claim: Account<'info, InsuranceClaim>,
    
    #[account(
        mut,
        seeds = [VAULT_SEED, vault.owner.as_ref(), &[vault.vault_index]],
        bump = vault.bump,
        constraint = vault.owner == claimant.key() @ VaultError::Unauthorized,
    )]
    pub vault: Account<'info, VaultState>,
    
    #[account(mut)]
    pub claimant: Signer<'info>,
    pub system_program: Program<'info, System>,
}

#[derive(Accounts)]
pub struct ReviewInsuranceClaim<'info> {
    #[account(
        mut,
        seeds = [INSURANCE_SEED],
        bump = insurance_fund.bump,
    )]
    pub insurance_fund: Account<'info, InsuranceFund>,
    
    #[account(
        mut,
        constraint = claim.insurance_fund == insurance_fund.key() @ VaultError::InvalidDecision,
    )]
    pub claim: Account<'info, InsuranceClaim>,
    
    // insurance council member
    #[account(
        constraint = insurance_fund.is_council_member(&reviewer.key()) @ VaultError::Unauthorized,
    )]
    pub reviewer: Signer<'info>,
}

#[derive(Accounts)]
pub struct PayoutInsuranceClaim<'info> {
    #[account(
        mut,
        seeds = [INSURANCE_SEED],
        bump = insurance_fund.bump,
        constraint = insurance_fund.can_execute_payout() @ VaultError::Unauthorized,
    )]
    pub insurance_fund: Account<'info, InsuranceFund>,
    
    #[account(
        mut,
        constraint = claim.insurance_fund == insurance_fund.key() @ VaultError::InvalidDecision,
        constraint = claim.status == ClaimStatus::Approved @ VaultError::Unauthorized,
        constraint = claim.is_paid == false @ VaultError::AlreadyExecuted,
    )]
    pub claim: Account<'info, InsuranceClaim>,
    
    #[account(
        mut,
        seeds = [INSURANCE_VAULT_SEED],
        bump = insurance_fund.vault_bump,
    )]
    // pda for sol insurance payouts
    pub insurance_vault: AccountInfo<'info>,
    
    // recipient of insurance payout
    #[account(mut)]
    pub claimant: AccountInfo<'info>,
    
    pub system_program: Program<'info, System>,
}

pub fn initialize_insurance_fund(
    ctx: Context<InitializeInsuranceFund>,
    council_members: [Pubkey; 5],
) -> Result<()> {
    let fund = &mut ctx.accounts.insurance_fund;
    
    fund.authority = ctx.accounts.authority.key();
    fund.insurance_vault = ctx.accounts.insurance_vault.key();
    fund.insurance_token_mint = ctx.accounts.insurance_token_mint.key();
    fund.total_capital = 0;
    fund.total_paid_out = 0;
    fund.active_claims = 0;
    fund.claim_count = 0;
    fund.council_members = council_members;
    fund.min_council_approvals = 3; // 3-of-5 council
    fund.premium_rate_bps = 50; // 0.5% of deposits
    fund.performance_fee_contribution_bps = 500; // 5% of performance fees
    fund.max_payout_bps = 5000; // Max 50% of fund per claim
    fund.bump = ctx.bumps.insurance_fund;
    fund.vault_bump = ctx.bumps.insurance_vault;
    fund.is_active = true;
    
    emit!(InsuranceFundInitializedEvent {
        insurance_vault: fund.insurance_vault,
        council_members,
        timestamp: Clock::get()?.unix_timestamp,
    });
    
    Ok(())
}

pub fn deposit_to_insurance(
    ctx: Context<DepositToInsurance>,
    amount_lamports: u64,
) -> Result<()> {
    let fund = &mut ctx.accounts.insurance_fund;
    
    require!(fund.is_active, VaultError::InsuranceFundInactive);
    
    let cpi_context = CpiContext::new(
        ctx.accounts.system_program.to_account_info(),
        anchor_lang::system_program::Transfer {
            from: ctx.accounts.authority.to_account_info(),
            to: ctx.accounts.insurance_vault.to_account_info(),
        },
    );
    anchor_lang::system_program::transfer(cpi_context, amount_lamports)?;
    
    fund.total_capital = fund.total_capital.checked_add(amount_lamports).unwrap();
    
    emit!(InsuranceDepositEvent {
        depositor: ctx.accounts.authority.key(),
        amount: amount_lamports,
        total_capital: fund.total_capital,
        timestamp: Clock::get()?.unix_timestamp,
    });
    
    Ok(())
}

pub fn submit_insurance_claim(
    ctx: Context<SubmitInsuranceClaim>,
    claim_type: ClaimType,
    description: String,
    claimed_amount: u64,
    evidence_hash: [u8; 32],
) -> Result<()> {
    let fund = &mut ctx.accounts.insurance_fund;
    let claim = &mut ctx.accounts.claim;
    let vault = &ctx.accounts.vault;
    
    require!(fund.is_active, VaultError::InsuranceFundInactive);
    require!(description.len() <= 500, VaultError::InvalidProposalDescription);

    let max_payout = (fund.total_capital * fund.max_payout_bps as u64) / 10000;
    require!(claimed_amount <= max_payout, VaultError::ClaimExceedsMaxPayout);
    require!(vault.deposited_amount > 0, VaultError::VaultNotActive);
    
    let clock = Clock::get()?;
    
    claim.insurance_fund = fund.key();
    claim.claimant = ctx.accounts.claimant.key();
    claim.vault = vault.key();
    claim.claim_type = claim_type;
    claim.description = description;
    claim.claimed_amount = claimed_amount;
    claim.evidence_hash = evidence_hash;
    claim.status = ClaimStatus::Pending;
    claim.council_approvals = 0;
    claim.council_rejections = 0;
    claim.submitted_at = clock.unix_timestamp;
    claim.reviewed_at = 0;
    claim.is_paid = false;
    claim.bump = ctx.bumps.claim;
    
    fund.claim_count += 1;
    fund.active_claims += 1;
    
    emit!(InsuranceClaimSubmittedEvent {
        claim_id: fund.claim_count - 1,
        claimant: claim.claimant,
        vault: claim.vault,
        claim_type: claim.claim_type.clone(),
        claimed_amount,
        timestamp: clock.unix_timestamp,
    });
    
    Ok(())
}

pub fn review_insurance_claim(
    ctx: Context<ReviewInsuranceClaim>,
    approved: bool,
) -> Result<()> {
    let fund = &ctx.accounts.insurance_fund;
    let claim = &mut ctx.accounts.claim;
    let reviewer = ctx.accounts.reviewer.key();
    
    require!(claim.status == ClaimStatus::Pending, VaultError::ClaimNotPending);
    
    if approved {
        claim.council_approvals += 1;
    } else {
        claim.council_rejections += 1;
    }
    
    let total_votes = claim.council_approvals + claim.council_rejections;
    
    if claim.council_approvals >= fund.min_council_approvals {
        claim.status = ClaimStatus::Approved;
        claim.reviewed_at = Clock::get()?.unix_timestamp;
    } else if claim.council_rejections > (5 - fund.min_council_approvals) {
        claim.status = ClaimStatus::Rejected;
        claim.reviewed_at = Clock::get()?.unix_timestamp;
        fund.active_claims -= 1;
    }
    
    emit!(InsuranceClaimReviewedEvent {
        claim: claim.key(),
        reviewer,
        approved,
        current_approvals: claim.council_approvals,
        current_rejections: claim.council_rejections,
        timestamp: Clock::get()?.unix_timestamp,
    });
    
    Ok(())
}

pub fn payout_insurance_claim(ctx: Context<PayoutInsuranceClaim>) -> Result<()> {
    let fund = &mut ctx.accounts.insurance_fund;
    let claim = &mut ctx.accounts.claim;
    
    require!(fund.is_active, VaultError::InsuranceFundInactive);
    require!(
        claim.claimed_amount <= fund.total_capital,
        VaultError::InsufficientInsuranceFunds
    );
    
    let clock = Clock::get()?;
    
    let insurance_vault_seeds = &[
        INSURANCE_VAULT_SEED,
        &[fund.vault_bump],
    ];
    let signer_seeds = &[&insurance_vault_seeds[..]];
    
    let transfer_ix = anchor_lang::solana_program::system_instruction::transfer(
        &fund.insurance_vault,
        &claim.claimant,
        claim.claimed_amount,
    );
    
    anchor_lang::solana_program::program::invoke_signed(
        &transfer_ix,
        &[
            ctx.accounts.insurance_vault.to_account_info(),
            ctx.accounts.claimant.to_account_info(),
        ],
        signer_seeds,
    )?;
    
    fund.total_capital -= claim.claimed_amount;
    fund.total_paid_out += claim.claimed_amount;
    fund.active_claims -= 1;
    claim.is_paid = true;
    claim.paid_at = clock.unix_timestamp;
    
    emit!(InsuranceClaimPaidEvent {
        claim: claim.key(),
        claimant: claim.claimant,
        amount: claim.claimed_amount,
        remaining_capital: fund.total_capital,
        timestamp: clock.unix_timestamp,
    });
    
    Ok(())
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
