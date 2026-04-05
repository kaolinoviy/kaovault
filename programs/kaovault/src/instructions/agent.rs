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
        space = 8 + std::mem::size_of::<AgentState>(),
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
        has_one = authority @ VaultError::Unauthorized,
    )]
    pub agent_state: Account<'info, AgentState>,
    pub authority: Signer<'info>,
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

pub fn register_agent(ctx: Context<RegisterAgent>, agent_pubkey: Pubkey) -> Result<()> {
    let s = &mut ctx.accounts.agent_state;
    s.authority = ctx.accounts.authority.key();
    s.agent_pubkey = agent_pubkey;
    s.is_active = true;
    s.decisions_executed = 0;
    s.registered_at = Clock::get()?.unix_timestamp;
    s.bump = ctx.bumps.agent_state;
    Ok(())
}

pub fn deactivate_agent(ctx: Context<DeactivateAgent>) -> Result<()> {
    let s = &mut ctx.accounts.agent_state;
    require!(s.is_active, VaultError::AgentNotAuthorized);
    s.is_active = false;
    Ok(())
}

pub fn update_agent_keypair(ctx: Context<UpdateAgentKeypair>, new_agent_pubkey: Pubkey) -> Result<()> {
    let s = &mut ctx.accounts.agent_state;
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
    s.is_active = true;
    Ok(())
}
