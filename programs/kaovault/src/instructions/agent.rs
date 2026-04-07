use anchor_lang::prelude::*;
use crate::state::*;
use crate::constants::*;
use crate::errors::*;
use crate::events::*;

#[derive(Accounts)]
pub struct RegisterAgent<'info> {
    #[account(
        init,
        payer = authority,
        space = 8 + std::mem::size_of::<AgentState>() + 64, // extra space for multisig
        seeds = [AGENT_SEED],
        bump
    )]
    pub agent_state: Account<'info, AgentState>,
    #[account(mut)]
    pub authority: Signer<'info>,
    pub system_program: Program<'info, System>,
}

#[derive(Accounts)]
pub struct DeactivateAgent<'info> {
    #[account(
        mut,
        seeds = [AGENT_SEED],
        bump = agent_state.bump,
        constraint = (
            agent_state.multisig_enabled == false || 
            (agent_state.is_multisig_approved(&[ctx.accounts.signer1.key(), ctx.accounts.signer2.key()]) && 
             agent_state.is_multisig_approved(&[ctx.accounts.signer1.key(), ctx.accounts.signer3.key()]))
        ) @ VaultError::MultisigNotSatisfied,
    )]
    pub agent_state: Account<'info, AgentState>,
    #[account(mut)]
    pub authority: Signer<'info>,
        pub signer1: Option<AccountInfo<'info>>,
        pub signer2: Option<AccountInfo<'info>>,
        pub signer3: Option<AccountInfo<'info>>,
}

#[derive(Accounts)]
pub struct UpdateAgentKeypair<'info> {
    #[account(
        mut,
        seeds = [AGENT_SEED],
        bump = agent_state.bump,
        has_one = authority @ VaultError::Unauthorized,
    )]
    pub agent_state: Account<'info, AgentState>,
    pub authority: Signer<'info>,
}

#[derive(Accounts)]
pub struct InitializeMultisig<'info> {
    #[account(
        mut,
        seeds = [AGENT_SEED],
        bump = agent_state.bump,
        has_one = authority @ VaultError::Unauthorized,
    )]
    pub agent_state: Account<'info, AgentState>,
    pub authority: Signer<'info>,
}

#[derive(Accounts)]
pub struct EmergencyPause<'info> {
    #[account(
        mut,
        seeds = [AGENT_SEED],
        bump = agent_state.bump,
                constraint = (
            agent_state.authority == ctx.accounts.caller.key() ||
            agent_state.is_emergency_council(&ctx.accounts.caller.key()) ||
            (agent_state.multisig_enabled && agent_state.is_multisig_signer(&ctx.accounts.caller.key()))
        ) @ VaultError::Unauthorized,
    )]
    pub agent_state: Account<'info, AgentState>,
    pub caller: Signer<'info>,
}

pub fn register_agent(
    ctx: Context<RegisterAgent>,
    agent_pubkey: Pubkey,
    pyth_sol_feed: Pubkey,
) -> Result<()> {
    let s = &mut ctx.accounts.agent_state;
    s.authority = ctx.accounts.authority.key();
    s.agent_pubkey = agent_pubkey;
    s.pyth_sol_feed = pyth_sol_feed;
    s.is_active = true;
    s.decisions_executed = 0;
    s.registered_at = Clock::get()?.unix_timestamp;
    s.bump = ctx.bumps.agent_state;
        s.multisig_enabled = false;
    s.multisig_threshold = 2;
    s.multisig_signers = [Pubkey::default(); 5];
    s.emergency_council = [Pubkey::default(); 3];
    s.is_emergency_paused = false;
    s.emergency_pause_timestamp = 0;
    Ok(())
}

pub fn initialize_multisig(
    ctx: Context<InitializeMultisig>,
    signers: [Pubkey; 5],
    threshold: u8,
    emergency_council: [Pubkey; 3],
) -> Result<()> {
    let s = &mut ctx.accounts.agent_state;
    require!(!s.multisig_enabled, VaultError::MultisigAlreadyEnabled);
    require!(threshold >= 2 && threshold <= 5, VaultError::InvalidMultisigThreshold);
    
    s.multisig_enabled = true;
    s.multisig_threshold = threshold;
    s.multisig_signers = signers;
    s.emergency_council = emergency_council;
    
    emit!(MultisigInitializedEvent {
        authority: s.authority,
        signers,
        threshold,
        emergency_council,
        timestamp: Clock::get()?.unix_timestamp,
    });
    Ok(())
}

pub fn deactivate_agent(ctx: Context<DeactivateAgent>) -> Result<()> {
    let s = &mut ctx.accounts.agent_state;
    require!(s.is_active, VaultError::AgentNotAuthorized);
    require!(!s.is_emergency_paused, VaultError::EmergencyPauseActive);
    s.is_active = false;
    Ok(())
}

pub fn emergency_pause(ctx: Context<EmergencyPause>) -> Result<()> {
    let s = &mut ctx.accounts.agent_state;
    require!(!s.is_emergency_paused, VaultError::AlreadyPaused);
    
    s.is_emergency_paused = true;
    s.emergency_pause_timestamp = Clock::get()?.unix_timestamp;
    
        s.is_active = false;
    
    emit!(EmergencyPauseEvent {
        caller: ctx.accounts.caller.key(),
        authority: s.authority,
        timestamp: s.emergency_pause_timestamp,
        reason: "Emergency pause triggered by authorized party",
    });
    Ok(())
}

pub fn emergency_unpause(ctx: Context<EmergencyPause>) -> Result<()> {
    let s = &mut ctx.accounts.agent_state;
    require!(s.is_emergency_paused, VaultError::NotPaused);
    
        let current_time = Clock::get()?.unix_timestamp;
    let time_since_pause = current_time.saturating_sub(s.emergency_pause_timestamp);
    require!(time_since_pause >= 86400, VaultError::TimelockActive); // 24 hours
    
    s.is_emergency_paused = false;
    s.emergency_pause_timestamp = 0;
        
    emit!(EmergencyUnpauseEvent {
        caller: ctx.accounts.caller.key(),
        authority: s.authority,
        timestamp: current_time,
    });
    Ok(())
}

pub fn update_agent_keypair(ctx: Context<UpdateAgentKeypair>, new_agent_pubkey: Pubkey) -> Result<()> {
    let s = &mut ctx.accounts.agent_state;
    require!(!s.is_emergency_paused, VaultError::EmergencyPauseActive);
    
    let old_agent = s.agent_pubkey;
    s.agent_pubkey = new_agent_pubkey;
    s.is_active = false; 
    emit!(AgentKeypairRotatedEvent {
        old_agent,
        new_agent: new_agent_pubkey,
        authority: ctx.accounts.authority.key(),
        timestamp: Clock::get()?.unix_timestamp,
    });
    Ok(())
}

pub fn reactivate_agent(ctx: Context<DeactivateAgent>) -> Result<()> {
    let s = &mut ctx.accounts.agent_state;
    require!(!s.is_active, VaultError::AgentAlreadyActive);
    require!(!s.is_emergency_paused, VaultError::EmergencyPauseActive);
    
    if s.multisig_enabled {
        let signer_count = ctx.accounts.signer1.as_ref().map(|_| 1).unwrap_or(0)
            + ctx.accounts.signer2.as_ref().map(|_| 1).unwrap_or(0)
            + ctx.accounts.signer3.as_ref().map(|_| 1).unwrap_or(0);
        require!(
            signer_count >= s.multisig_threshold as usize,
            VaultError::MultisigNotSatisfied
        );
    }
    
    s.is_active = true;
    
    emit!(AgentReactivatedEvent {
        authority: ctx.accounts.authority.key(),
        timestamp: Clock::get()?.unix_timestamp,
        multisig_approved: s.multisig_enabled,
    });
    Ok(())
}
