use anchor_lang::prelude::*;
use solana_program::{instruction::Instruction, program::invoke_signed};
use crate::state::*;
use crate::constants::*;
use crate::errors::*;
use crate::events::*;

#[derive(Accounts)]
pub struct ExecuteCpi<'info> {
    #[account(
        mut,
        seeds = [VAULT_SEED, vault_state.owner.as_ref()],
        bump = vault_state.bump,
    )]
    pub vault_state: Account<'info, VaultState>,

    /// CHECK: Passed to derive the vault_state PDA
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

    /// CHECK: Target protocol to forward inner instructions
    pub target_program: AccountInfo<'info>,
}

pub fn execute_cpi(ctx: Context<ExecuteCpi>, data: Vec<u8>) -> Result<()> {
    let vault = &ctx.accounts.vault_state;
    require!(vault.is_active, VaultError::VaultNotActive);
    require!(!vault.is_circuit_broken, VaultError::CircuitBreakerActive);
    require!(ctx.accounts.agent_state.is_active, VaultError::AgentNotAuthorized);

    let decision = &ctx.accounts.decision_record;
    
    // Prevent old decisions from authorizing new CPIs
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

    let vault_info = ctx.accounts.vault_state.to_account_info();
    let lamports_before = vault_info.lamports();

    let owner_key = vault.owner;
    let bump = vault.bump;
    let seeds = &[VAULT_SEED, owner_key.as_ref(), &[bump]];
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

        // ENTERPRISE SECURITY: Prevent token theft via malicious SPL token destinations
        if acc.is_writable && (*acc.owner == spl_token_id || *acc.owner == spl_token_2022_id) {
            // S-2 FIX: Reject writable token accounts that fail to parse instead of silently skipping.
            // A malformed or Token-2022 extended account that bypasses parsing could be exploited.
            let token_acc = Account::<anchor_spl::token::TokenAccount>::try_from(acc)
                .map_err(|_| error!(VaultError::UntrustedTokenDestination))?;
            let wallet_owner = token_acc.owner;
            
            // Strict check: if funds are going to a Token Account, it MUST be owned by:
            // 1) The Vault PDA itself (safe)
            // 2) Or it MUST be a verified Program Derived Address (PDA) of a trusted/whitelisted protocol
            // (Using general `is_on_curve` is unsafe since attackers can deploy their own programs).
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

        // S-3 FIX: Use actual on-chain vault lamports (minus rent) instead of agent-reported current_value.
        // This prevents a compromised agent from inflating current_value to authorize larger outflows.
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
