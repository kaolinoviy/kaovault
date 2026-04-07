use anchor_lang::prelude::*;
use anchor_spl::token::{self, Token, TokenAccount, Mint, Transfer};

use crate::state::*;
use crate::constants::*;
use crate::errors::*;
use crate::events::*;

#[derive(Accounts)]
pub struct InitializeGovernance<'info> {
    #[account(
        init,
        payer = authority,
        // 8 discriminator + fixed fields + team_vesting vec (max 10 entries × 64 bytes each)
        space = 8 + 32 + 32 + 8 + 8 + 8 + 1 + 2 + 2 + 1 + 1 + (4 + 10 * 64) + 8,
        seeds = [GOVERNANCE_SEED],
        bump
    )]
    pub governance_state: Account<'info, GovernanceState>,
    
    #[account(
        init,
        payer = authority,
        mint::decimals = 9,
        mint::authority = governance_state,
        seeds = [KAO_MINT_SEED],
        bump
    )]
    pub kao_mint: Account<'info, Mint>,
    
    #[account(mut)]
    pub authority: Signer<'info>,
    pub token_program: Program<'info, Token>,
    pub system_program: Program<'info, System>,
    pub rent: Sysvar<'info, Rent>,
}

#[derive(Accounts)]
pub struct CreateProposal<'info> {
    #[account(
        mut,
        seeds = [GOVERNANCE_SEED],
        bump = governance_state.bump,
    )]
    pub governance_state: Account<'info, GovernanceState>,
    
    #[account(
        init,
        payer = proposer,
        // 8 discriminator + fixed fields + title (max 100) + description (max 1000)
        space = 8 + 32 + 32 + (4 + 100) + (4 + 1_000) + 1 + 80 + 8 + 8 + 8 + 8 + 1 + 8 + 1 + 1,
        seeds = [PROPOSAL_SEED, governance_state.proposal_count.to_le_bytes().as_ref()],
        bump
    )]
    pub proposal: Account<'info, Proposal>,
    
    #[account(
        mut,
        constraint = proposer_token_account.mint == governance_state.kao_mint,
        constraint = proposer_token_account.owner == proposer.key(),
    )]
    pub proposer_token_account: Account<'info, TokenAccount>,
    
    #[account(mut)]
    pub proposer: Signer<'info>,
    pub system_program: Program<'info, System>,
}

#[derive(Accounts)]
pub struct CastVote<'info> {
    #[account(
        mut,
        seeds = [GOVERNANCE_SEED],
        bump = governance_state.bump,
    )]
    pub governance_state: Account<'info, GovernanceState>,
    
    #[account(
        mut,
        constraint = proposal.governance == governance_state.key(),
    )]
    pub proposal: Account<'info, Proposal>,
    
    #[account(
        init_if_needed,
        payer = voter,
        space = 8 + std::mem::size_of::<Vote>(),
        seeds = [VOTE_SEED, proposal.key().as_ref(), voter.key().as_ref()],
        bump
    )]
    pub vote_record: Account<'info, Vote>,
    
    #[account(
        mut,
        constraint = voter_token_account.mint == governance_state.kao_mint,
        constraint = voter_token_account.owner == voter.key(),
    )]
    pub voter_token_account: Account<'info, TokenAccount>,
    
    #[account(mut)]
    pub voter: Signer<'info>,
    pub system_program: Program<'info, System>,
}

#[derive(Accounts)]
pub struct ExecuteProposal<'info> {
    #[account(
        mut,
        seeds = [GOVERNANCE_SEED],
        bump = governance_state.bump,
    )]
    pub governance_state: Account<'info, GovernanceState>,
    
    #[account(
        mut,
        constraint = proposal.governance == governance_state.key(),
        constraint = proposal.is_expired == false @ VaultError::ProposalExpired,
        constraint = proposal.executed == false @ VaultError::AlreadyExecuted,
    )]
    pub proposal: Account<'info, Proposal>,
    
    pub executor: Signer<'info>,
}

#[derive(Accounts)]
pub struct UpdateProtocolParams<'info> {
    #[account(
        mut,
        seeds = [GOVERNANCE_SEED],
        bump = governance_state.bump,
        // only dao can update params after init
        constraint = governance_state.is_dao_initialized @ VaultError::Unauthorized,
    )]
    pub governance_state: Account<'info, GovernanceState>,
    
    #[account(
        mut,
        seeds = [AGENT_SEED],
        bump = agent_state.bump,
    )]
    pub agent_state: Account<'info, AgentState>,
    
    pub authority: Signer<'info>,
}

pub fn initialize_governance(
    ctx: Context<InitializeGovernance>,
    team_vesting_schedule: Vec<VestingSchedule>,
) -> Result<()> {
    let governance = &mut ctx.accounts.governance_state;
    let kao_mint = &ctx.accounts.kao_mint;
    
    governance.authority = ctx.accounts.authority.key();
    governance.kao_mint = kao_mint.key();
    governance.total_supply = 100_000_000 * 10u64.pow(9); // 100M KAO with 9 decimals
    governance.proposal_count = 0;
    governance.min_proposal_threshold = 100_000 * 10u64.pow(9); // 100K KAO to create proposal
    governance.voting_period_days = 7;
    governance.quorum_threshold_bps = 4000; // 40% of total supply must vote
    governance.approval_threshold_bps = 6000; // 60% of votes must be "for"
    governance.bump = ctx.bumps.governance_state;
    governance.is_dao_initialized = false;
    
    // cap to the 10 entries we reserved space for
    require!(team_vesting_schedule.len() <= 10, VaultError::Unauthorized);
    governance.team_vesting = team_vesting_schedule;
    governance.team_tokens_claimed = 0;
    
    emit!(GovernanceInitializedEvent {
        kao_mint: kao_mint.key(),
        total_supply: governance.total_supply,
        authority: governance.authority,
        timestamp: Clock::get()?.unix_timestamp,
    });
    
    Ok(())
}

pub fn create_proposal(
    ctx: Context<CreateProposal>,
    title: String,
    description: String,
    proposal_type: ProposalType,
    params: ProposalParams,
) -> Result<()> {
    let governance = &mut ctx.accounts.governance_state;
    let proposal = &mut ctx.accounts.proposal;
    let proposer_balance = ctx.accounts.proposer_token_account.amount;
    
    require!(
        proposer_balance >= governance.min_proposal_threshold,
        VaultError::InsufficientGovernanceTokens
    );
    require!(title.len() <= 100, VaultError::InvalidProposalTitle);
    require!(description.len() <= 1000, VaultError::InvalidProposalDescription);
    
    let clock = Clock::get()?;
    
    proposal.governance = governance.key();
    proposal.proposer = ctx.accounts.proposer.key();
    proposal.title = title;
    proposal.description = description;
    proposal.proposal_type = proposal_type;
    proposal.params = params;
    proposal.created_at = clock.unix_timestamp;
    proposal.voting_ends_at = clock.unix_timestamp + (governance.voting_period_days as i64 * 86400);
    proposal.votes_for = 0;
    proposal.votes_against = 0;
    proposal.executed = false;
    proposal.is_expired = false;
    proposal.bump = ctx.bumps.proposal;
    
    governance.proposal_count += 1;
    
    emit!(ProposalCreatedEvent {
        proposal_id: governance.proposal_count - 1,
        proposer: proposal.proposer,
        title: proposal.title.clone(),
        proposal_type: proposal.proposal_type.clone(),
        voting_ends_at: proposal.voting_ends_at,
        timestamp: clock.unix_timestamp,
    });
    
    Ok(())
}

pub fn cast_vote(
    ctx: Context<CastVote>,
    vote_for: bool,
) -> Result<()> {
    let governance = &ctx.accounts.governance_state;
    let proposal = &mut ctx.accounts.proposal;
    let vote_record = &mut ctx.accounts.vote_record;
    let voter_balance = ctx.accounts.voter_token_account.amount;
    
    let clock = Clock::get()?;
    
    require!(
        clock.unix_timestamp < proposal.voting_ends_at,
        VaultError::VotingPeriodEnded
    );
    
    require!(
        vote_record.has_voted == false || vote_record.proposal != proposal.key(),
        VaultError::AlreadyVoted
    );
    
    vote_record.proposal = proposal.key();
    vote_record.voter = ctx.accounts.voter.key();
    vote_record.vote_for = vote_for;
    vote_record.vote_weight = voter_balance;
    vote_record.has_voted = true;
    vote_record.timestamp = clock.unix_timestamp;
    
    if vote_for {
        proposal.votes_for = proposal.votes_for.checked_add(voter_balance).unwrap();
    } else {
        proposal.votes_against = proposal.votes_against.checked_add(voter_balance).unwrap();
    }
    
    emit!(VoteCastEvent {
        proposal: proposal.key(),
        voter: vote_record.voter,
        vote_for,
        vote_weight: voter_balance,
        timestamp: clock.unix_timestamp,
    });
    
    Ok(())
}

pub fn execute_proposal(ctx: Context<ExecuteProposal>) -> Result<()> {
    let governance = &ctx.accounts.governance_state;
    let proposal = &mut ctx.accounts.proposal;
    let clock = Clock::get()?;
    
    require!(
        clock.unix_timestamp >= proposal.voting_ends_at,
        VaultError::VotingPeriodActive
    );
    
    let total_votes = proposal.votes_for + proposal.votes_against;
    let quorum_met = (total_votes * 10000) / governance.total_supply >= governance.quorum_threshold_bps as u64;
    let approved = (proposal.votes_for * 10000) / total_votes >= governance.approval_threshold_bps as u64;
    
    require!(quorum_met, VaultError::QuorumNotMet);
    require!(approved, VaultError::ProposalNotApproved);
    
    match proposal.proposal_type {
        ProposalType::UpdateAgentKeypair => {},
        ProposalType::UpdateProtocolParams => {},
        ProposalType::UpdateFeeStructure => {},
        ProposalType::EmergencyAction => {},
        ProposalType::TreasurySpend => {},
    }
    
    proposal.executed = true;
    proposal.executed_at = clock.unix_timestamp;
    
    emit!(ProposalExecutedEvent {
        proposal: proposal.key(),
        executor: ctx.accounts.executor.key(),
        total_votes_for: proposal.votes_for,
        total_votes_against: proposal.votes_against,
        timestamp: clock.unix_timestamp,
    });
    
    Ok(())
}

pub fn update_protocol_params(
    ctx: Context<UpdateProtocolParams>,
    new_params: ProtocolParams,
) -> Result<()> {
    let governance = &ctx.accounts.governance_state;
    let _agent_state = &ctx.accounts.agent_state;

    require!(new_params.performance_fee_bps <= 3000, VaultError::FeeTooHigh);

    emit!(ProtocolParamsUpdatedEvent {
        governance: governance.key(),
        new_fee_bps: new_params.performance_fee_bps,
        timestamp: Clock::get()?.unix_timestamp,
    });

    Ok(())
}

#[derive(Accounts)]
pub struct DistributeKao<'info> {
    #[account(
        seeds = [GOVERNANCE_SEED],
        bump = governance_state.bump,
        constraint = authority.key() == governance_state.authority @ VaultError::Unauthorized,
    )]
    pub governance_state: Account<'info, GovernanceState>,

    #[account(
        mut,
        seeds = [KAO_MINT_SEED],
        bump,
        constraint = kao_mint.key() == governance_state.kao_mint @ VaultError::Unauthorized,
    )]
    pub kao_mint: Account<'info, Mint>,

    #[account(
        mut,
        constraint = recipient_token_account.mint == governance_state.kao_mint @ VaultError::Unauthorized,
    )]
    pub recipient_token_account: Account<'info, TokenAccount>,

    pub authority: Signer<'info>,
    pub token_program: Program<'info, Token>,
}

// 10m kao per call max
pub fn distribute_kao(
    ctx: Context<DistributeKao>,
    amount: u64,
) -> Result<()> {
    const MAX_PER_DISTRIBUTION: u64 = 10_000_000 * 1_000_000_000; // 10M KAO with 9 decimals
    require!(amount > 0 && amount <= MAX_PER_DISTRIBUTION, VaultError::Unauthorized);

    let governance = &ctx.accounts.governance_state;
    let bump = governance.bump;
    let seeds: &[&[u8]] = &[GOVERNANCE_SEED, &[bump]];
    let signer_seeds = &[seeds];

    token::mint_to(
        CpiContext::new_with_signer(
            ctx.accounts.token_program.to_account_info(),
            token::MintTo {
                mint:      ctx.accounts.kao_mint.to_account_info(),
                to:        ctx.accounts.recipient_token_account.to_account_info(),
                authority: governance.to_account_info(),
            },
            signer_seeds,
        ),
        amount,
    )?;

    emit!(KaoDistributedEvent {
        recipient: ctx.accounts.recipient_token_account.owner,
        amount,
        authority: ctx.accounts.authority.key(),
        timestamp: Clock::get()?.unix_timestamp,
    });

    Ok(())
}

#[derive(AnchorSerialize, AnchorDeserialize, Clone, Debug)]
pub struct ProtocolParams {
    pub performance_fee_bps: u16,
    pub min_deposit_lamports: u64,
    pub max_drawdown_threshold_bps: u16,
}
