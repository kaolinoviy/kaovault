use anchor_lang::prelude::*;
use anchor_lang::solana_program::{instruction::Instruction, program::invoke_signed};
use crate::state::*;
use crate::constants::*;
use crate::errors::*;
use crate::events::*;

pub const VERIFIED_TOKEN_WHITELIST: &[&str] = &[
    "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v", // USDC
    "Es9vMFrzaCERmJfrF4H2FYD4KCoNkY11McCe8BenwNYB", // USDT
    "DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263", // BONK
    "mSoLzYCxHdYgdzU16g5QSh3i5K3z3KZK7ytfqcJm7So",  // mSOL
    "J1toso1uCk3RLmjorhTtrVwY9HJ7X8V9yYac6Y7kGCP",  // JitoSOL
    "7Q2afV64in6N6SeZsAAB81TJzwbsDWHcs52t4hvEi4xa", // bSOL
    "JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbAbdMdghWbA",  // JUP
    "HZ1JovRuGqEziPh17CgaZPE39XvGbnA1U9U4zR8cT5N",  // PYTH
    "jtojtomepa8beP8AuQc6eXt5FriJwfFMwQx2rs2WMSS",  // JTO
    "4k3Dyjzvzp8eMZWUXbBCjEvwSkkk59S5iCNLY3QrkX6R",  // RAY
    "SRMuApVNdxXokk5GT7XD5cUUgXMBCoAz2LHe1qxJyP",  // SRM
    "RAYNyyMyw6DtZhodCpsM4rDmbhReG3QbAbC4CMArqTu",  // STEP
    "SLNDpmoWTV78g3AzZ7Pbcvs5DfyK74p9A6UaQpS7KjP", // SLND
    "orcaEKTdK7LKz57vaAYr9Q2uBwb9g7o3a1n7g8PJL6w", // ORCA
    "whirLbMiicVdio4qvUqM7k32cVUe9oJdNY84WtYL7mE", // WHIRL
    "MNDEFzGvMt87ueuHvVU9VcTqsAP5b3fTGPsHuuPA5ey",  // MNDE
    "So11111111111111111111111111111111111111112",  // wSOL
    "7vfCXTUXx5WJV5J5dRNCWVe8fPz6xAqRRX4VAmjHNSu9", // wETH
    "3NZ9JMVBmGAqocybic2c3LjcT3DFvs5QK",            // wBTC
    "METAewgxtiPia6HfRR99g5jKjhSPsEqM9t8hN3T1i6t",  // MPLX
    "ATLASXmbPQxBUYbxPsV97usA3fPQXEqjT37E9gS6xKWT", // ATLAS
    "poLisWXoNRBp16fJKiNxP1Yku1Xy5yuMA",            // POLIS
];

pub const MAX_ACCEPTABLE_PRICE_IMPACT_BPS: u16 = 100;
pub const MAX_ACCEPTABLE_SLIPPAGE_BPS: u16 = 50;

#[derive(Accounts)]
pub struct ExecuteCpi<'info> {
    #[account(
        mut,
        seeds = [VAULT_SEED, vault_state.owner.as_ref(), &[vault_state.vault_index]],
        bump = vault_state.bump,
    )]
    pub vault_state: Account<'info, VaultState>,

    // derive vault state pda
    pub owner: AccountInfo<'info>,

    #[account(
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
        constraint = decision_record.executed @ VaultError::DecisionNotExecuted,
    )]
    pub decision_record: Account<'info, DecisionRecord>,

    #[account(
        mut,
        constraint = agent.key() == agent_state.agent_pubkey @ VaultError::AgentNotAuthorized
    )]
    pub agent: Signer<'info>,

    pub target_program: AccountInfo<'info>,
    
    pub pyth_oracle: AccountInfo<'info>,
}

pub fn is_verified_token(mint: &Pubkey) -> bool {
    VERIFIED_TOKEN_WHITELIST.iter().any(|&whitelisted| {
        whitelisted.parse::<Pubkey>().map(|p| p == *mint).unwrap_or(false)
    })
}

// validate jupiter swap min output
// first 8 bytes = discriminator, min_out at offset 16-24
pub fn validate_jupiter_swap(data: &[u8], vault_value: u64) -> Result<()> {
    if data.len() < 24 {
        return Ok(());
    }
    
    let min_out_bytes = &data[16..24];
    let min_out = u64::from_le_bytes([
        min_out_bytes[0], min_out_bytes[1], min_out_bytes[2], min_out_bytes[3],
        min_out_bytes[4], min_out_bytes[5], min_out_bytes[6], min_out_bytes[7],
    ]);
    
    // reject if min_out below 99% of vault value
    let expected_min = vault_value.saturating_mul(9900).saturating_div(10000);
    require!(
        min_out >= expected_min || min_out == 0,
        VaultError::MevProtectionTriggered
    );
    
    Ok(())
}

pub fn execute_cpi<'info>(ctx: Context<'_, '_, 'info, 'info, ExecuteCpi<'info>>, data: Vec<u8>) -> Result<()> {
    let vault = &ctx.accounts.vault_state;
    require!(vault.is_active, VaultError::VaultNotActive);
    require!(!vault.is_circuit_broken, VaultError::CircuitBreakerActive);
    require!(ctx.accounts.agent_state.is_active, VaultError::AgentNotAuthorized);
    require!(!ctx.accounts.agent_state.is_emergency_paused, VaultError::EmergencyPauseActive);

    let decision = &ctx.accounts.decision_record;
    require!(decision.sequence == vault.total_decisions.saturating_sub(1), VaultError::StaleDecision);
    require!(decision.cpi_executions < MAX_CPI_PER_DECISION, VaultError::CpiLimitExceeded);

    let target_key = ctx.accounts.target_program.key();
    let jup_key = JUPITER_PROGRAM_ID.parse::<Pubkey>().unwrap();
    let mar_key = MARINADE_PROGRAM_ID.parse::<Pubkey>().unwrap();
    let mfi_key = MARGINFI_PROGRAM_ID.parse::<Pubkey>().unwrap();
    let kam_key = KAMINO_LEND_PROGRAM_ID.parse::<Pubkey>().unwrap();
    
    require!(
        target_key == jup_key || target_key == mar_key || target_key == mfi_key || target_key == kam_key,
        VaultError::UntrustedCPI
    );
    
    if target_key == jup_key {
        let vault_info = ctx.accounts.vault_state.to_account_info();
        let rent_exempt = Rent::get()?.minimum_balance(vault_info.data_len());
        let real_value = vault_info.lamports().saturating_sub(rent_exempt);
        validate_jupiter_swap(&data, real_value)?;
    }

    let vault_info = ctx.accounts.vault_state.to_account_info();
    let lamports_before = vault_info.lamports();

    let owner_key = vault.owner;
    let bump = vault.bump;
    let vidx = vault.vault_index;
    let seeds = &[VAULT_SEED, owner_key.as_ref(), &[vidx], &[bump]];
    let signer_seeds = &[&seeds[..]];

    let vault_key = vault.key();
    let mut accounts = Vec::new();
    let spl_token_id = anchor_spl::token::ID;
    let spl_token_2022_id = anchor_spl::token_interface::spl_token_2022::id();

    for acc in ctx.remaining_accounts {
        let is_signer = acc.is_signer || acc.key() == vault_key;
        accounts.push(if acc.is_writable {
            AccountMeta::new(acc.key(), is_signer)
        } else {
            AccountMeta::new_readonly(acc.key(), is_signer)
        });

        if acc.is_writable && (*acc.owner == spl_token_id || *acc.owner == spl_token_2022_id) {
            let token_acc = Account::<anchor_spl::token::TokenAccount>::try_from(acc)
                .map_err(|_| error!(VaultError::UntrustedTokenDestination))?;
            let wallet_owner = token_acc.owner;
            let mint = token_acc.mint;
            
            // reject tokens not on whitelist
            require!(
                is_verified_token(&mint),
                VaultError::UntrustedTokenDestination
            );

            if wallet_owner != vault_key {
                let is_off_curve = !wallet_owner.is_on_curve();
                require!(is_off_curve, VaultError::UntrustedTokenDestination);

                let owner_pda_belongs_to_target = ctx
                    .remaining_accounts
                    .iter()
                    .any(|candidate| candidate.key() == wallet_owner && *candidate.owner == target_key);
                require!(owner_pda_belongs_to_target, VaultError::UntrustedTokenDestination);
            }
        }
    }

    let ix = Instruction {
        program_id: ctx.accounts.target_program.key(),
        accounts,
        data,
    };

    let mut all_infos = ctx.remaining_accounts.to_vec();
    all_infos.push(ctx.accounts.vault_state.to_account_info());

    invoke_signed(&ix, &all_infos, signer_seeds).map_err(|_| VaultError::CpiFailed)?;

    let vault_info_post = ctx.accounts.vault_state.to_account_info();
    let lamports_after = vault_info_post.lamports();
    let outflow = lamports_before.saturating_sub(lamports_after);

    if outflow > 0 {
        require!(outflow <= MAX_CPI_LAMPORTS_PER_IX, VaultError::CpiOutflowExceeded);

        // use on-chain lamports to prevent inflation attacks
        let rent_exempt_min = Rent::get()?.minimum_balance(vault_info_post.data_len());
        let real_value = lamports_before.saturating_sub(rent_exempt_min);

        let max_allowed = if target_key == mar_key {
            (real_value as u128).checked_mul(vault.staking_allocation_bps as u128).unwrap_or(0) / 10_000
        } else if target_key == mfi_key || target_key == kam_key {
            (real_value as u128).checked_mul(vault.lending_allocation_bps as u128).unwrap_or(0) / 10_000
        } else {
            (real_value as u128).checked_mul(vault.trading_allocation_bps as u128).unwrap_or(0) / 10_000
        };
        require!(outflow as u128 <= max_allowed, VaultError::CpiOutflowExceeded);
    }

    let decision_mut = &mut ctx.accounts.decision_record;
    decision_mut.cpi_executions = decision_mut.cpi_executions.checked_add(1).unwrap_or(MAX_CPI_PER_DECISION);

    emit!(CpiExecutedEvent {
        vault: vault_key,
        target_program: target_key,
        outflow_lamports: outflow,
        cpi_index: decision_mut.cpi_executions,
        decision_sequence: decision_mut.sequence,
    });

    Ok(())
}
