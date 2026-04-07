# governance integration
# checks dao proposals, applies parameter changes, participates in voting
import asyncio
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal
from typing import Optional, List, Dict, Any
from enum import Enum

import aiohttp
import structlog
from solders.pubkey import Pubkey

from agent.config import settings
from agent.db.database import AsyncSessionLocal
from agent.core.solana_client import SolanaAgentClient, find_governance_pda, find_proposal_pda

log = structlog.get_logger()


class ProposalStatus(Enum):
    ACTIVE = "active"
    PASSED = "passed"
    FAILED = "failed"
    EXECUTED = "executed"
    EXPIRED = "expired"


class ProposalType(Enum):
    PARAMETER_CHANGE = "parameter_change"  # Change agent risk parameters
    UPGRADE = "upgrade"  # Protocol upgrade
    TREASURY = "treasury"  # Treasury spending
    AGENT_CONFIG = "agent_config"  # Change AI agent behavior
    RISK_PROFILE = "risk_profile"  # Modify risk profiles


@dataclass
class GovernanceProposal:
    id: str
    proposal_index: int
    title: str
    description: str
    proposer: str
    proposal_type: ProposalType
    votes_for: int
    votes_against: int
    voting_ends_at: datetime
    executed: bool
    status: ProposalStatus
    params: Dict[str, Any]  # Proposal-specific parameters
    
    @property
    def total_votes(self) -> int:
        return self.votes_for + self.votes_against
    
    @property
    def approval_pct(self) -> float:
        if self.total_votes == 0:
            return 0.0
        return (self.votes_for / self.total_votes) * 100
    
    def is_passed(self, quorum_threshold_bps: int = 5000, approval_threshold_bps: int = 6000) -> bool:
        # check if proposal has passed based on thresholds
        if self.status != ProposalStatus.ACTIVE:
            return self.status == ProposalStatus.PASSED or self.status == ProposalStatus.EXECUTED
        
        # Check quorum (minimum participation)
        # simplified quorum check \u2014 real impl should check against total supply
        if self.total_votes < 1000:  # Minimum votes placeholder
            return False
        
        # Check approval threshold
        approval_bps = int(self.approval_pct * 100)
        return approval_bps >= approval_threshold_bps


@dataclass
class AgentGovernanceConfig:
    # configuration for ai agent controlled by governance
    # Risk parameters
    max_trading_allocation_bps: int = 3000  # 30% max in trading
    max_lending_allocation_bps: int = 5000  # 50% max in lending
    min_staking_allocation_bps: int = 2000  # 20% min in staking
    
    # Decision parameters
    min_confidence_to_trade: int = 60
    max_volatility_to_trade: int = 80
    safe_mode_threshold: int = 30
    
    # Rebalancing parameters
    rebalance_threshold_bps: int = 500  # 5% drift triggers rebalance
    max_rebalance_frequency_hours: int = 24
    
    # Protocol preferences (governance can prefer certain protocols)
    preferred_staking_protocol: str = "marinade"  # marinade, jito, etc.
    preferred_lending_protocol: str = "marginfi"  # marginfi, kamino, solend
    
    # Update timestamp
    last_updated: datetime = None
    
    def __post_init__(self):
        if self.last_updated is None:
            self.last_updated = datetime.now(timezone.utc)


class AgentGovernanceModule:
    """
    Governance integration for AI Agent.
    
    Ensures AI decisions respect community governance:
    - Checks for parameter change proposals before each cycle
    - Applies approved parameter changes automatically
    - Respects risk limits set by DAO
    - Can be paused by emergency governance vote
    """
    
    def __init__(self, solana_client: SolanaAgentClient):
        self.solana = solana_client
        self._config = AgentGovernanceConfig()
        self._active_proposals: List[GovernanceProposal] = []
        self._last_check: Optional[datetime] = None
        self._governance_initialized: bool = False
        
    async def initialize(self) -> bool:
        """Initialize governance module and load current config"""
        try:
            # Check if governance is initialized on-chain
            gov_state = await self._fetch_governance_state()
            if gov_state:
                self._governance_initialized = True
                log.info("governance.initialized", 
                        proposal_count=gov_state.get("proposal_count", 0),
                        is_dao=gov_state.get("is_dao_initialized", False))
                
                # Load current governance config
                await self._load_governance_config()
                return True
            else:
                log.warning("governance.not_initialized", 
                          message="Governance not found on-chain - using default config")
                return False
                
        except Exception as e:
            log.error("governance.init_failed", error=str(e))
            return False
    
    async def check_governance_before_decision(self) -> Dict[str, Any]:
        """
        check governance state before the agent makes a decision.
        returns constraints dict: max_trading_bps, max_lending_bps, min_staking_bps, paused, emergency_mode.
        """
        try:
            # Refresh proposals
            await self._refresh_active_proposals()
            
            # Check for parameter change proposals that should be applied
            applied_changes = await self._apply_approved_changes()
            
            # Check if agent is paused by governance
            is_paused = await self._check_agent_pause()
            
            return {
                "max_trading_bps": self._config.max_trading_allocation_bps,
                "max_lending_bps": self._config.max_lending_allocation_bps,
                "min_staking_bps": self._config.min_staking_allocation_bps,
                "min_confidence": self._config.min_confidence_to_trade,
                "max_volatility": self._config.max_volatility_to_trade,
                "paused": is_paused,
                "emergency_mode": is_paused,  # Pause = emergency
                "applied_changes": applied_changes,
                "active_proposals": len(self._active_proposals),
            }
            
        except Exception as e:
            log.error("governance.check_failed", error=str(e))
            # Fail safe: return restrictive config on error
            return {
                "max_trading_bps": 1000,  # Very conservative
                "max_lending_bps": 3000,
                "min_staking_bps": 4000,
                "min_confidence": 80,
                "max_volatility": 50,
                "paused": False,
                "emergency_mode": False,
                "error": str(e),
            }
    
    async def _fetch_governance_state(self) -> Optional[Dict[str, Any]]:
        """Fetch governance state from on-chain"""
        try:
            # Get governance PDA
            gov_pda = find_governance_pda(self.solana.program_id)
            
            # Fetch account data
            account_info = await self.solana._client.get_account_info(gov_pda)
            if not account_info or not account_info.value:
                return None
            
            # Parse governance state (simplified - real impl needs Anchor IDL parsing)
            data = account_info.value.data
            # Skip 8-byte discriminator
            
            # This is a placeholder - real implementation needs proper deserializtion
            return {
                "proposal_count": 0,  # Parse from data
                "is_dao_initialized": True,
                "total_supply": 100_000_000,
            }
            
        except Exception as e:
            log.warning("governance.fetch_state_failed", error=str(e))
            return None
    
    async def _refresh_active_proposals(self):
        """Fetch active proposals from chain"""
        try:
            # Fetch proposals from API or chain
            # This would iterate through proposal PDAs
            self._active_proposals = []  # Clear old
            
            # Placeholder: real implementation fetches from on-chain
            # For now, mark as not blocking
            
            self._last_check = datetime.now(timezone.utc)
            
        except Exception as e:
            log.warning("governance.refresh_proposals_failed", error=str(e))
    
    async def _apply_approved_changes(self) -> List[str]:
        """
        Check for passed proposals and apply their parameter changes.
        
        Returns list of applied change descriptions.
        """
        applied = []
        
        for proposal in self._active_proposals:
            if proposal.status == ProposalStatus.PASSED and not proposal.executed:
                # Apply parameter changes based on proposal type
                if proposal.proposal_type == ProposalType.PARAMETER_CHANGE:
                    params = proposal.params
                    
                    if "max_trading_allocation_bps" in params:
                        self._config.max_trading_allocation_bps = params["max_trading_allocation_bps"]
                        applied.append(f"max_trading_allocation_bps -> {params['max_trading_allocation_bps']}")
                    
                    if "max_lending_allocation_bps" in params:
                        self._config.max_lending_allocation_bps = params["max_lending_allocation_bps"]
                        applied.append(f"max_lending_allocation_bps -> {params['max_lending_allocation_bps']}")
                    
                    if "min_confidence_to_trade" in params:
                        self._config.min_confidence_to_trade = params["min_confidence_to_trade"]
                        applied.append(f"min_confidence_to_trade -> {params['min_confidence_to_trade']}")
                
                elif proposal.proposal_type == ProposalType.RISK_PROFILE:
                    # Risk profile changes
                    if "safe_mode_threshold" in params:
                        self._config.safe_mode_threshold = params["safe_mode_threshold"]
                        applied.append(f"safe_mode_threshold -> {params['safe_mode_threshold']}")
                
                elif proposal.proposal_type == ProposalType.AGENT_CONFIG:
                    # Agent behavior changes
                    if "rebalance_threshold_bps" in params:
                        self._config.rebalance_threshold_bps = params["rebalance_threshold_bps"]
                        applied.append(f"rebalance_threshold_bps -> {params['rebalance_threshold_bps']}")
                
                if applied:
                    self._config.last_updated = datetime.now(timezone.utc)
                    log.info("governance.applied_changes", 
                            proposal_id=proposal.id,
                            changes=applied)
        
        return applied
    
    async def _check_agent_pause(self) -> bool:
        """Check if agent is paused by governance"""
        try:
            # Check AgentState on-chain for pause status
            # This would check if is_emergency_paused is set by governance
            return False  # Placeholder
        except Exception as e:
            log.warning("governance.pause_check_failed", error=str(e))
            return False
    
    async def _load_governance_config(self):
        """Load governance-controlled config from database or chain"""
        try:
            async with AsyncSessionLocal() as session:
                # Check if we have stored config
                # This would query a governance_config table
                pass
        except Exception as e:
            log.warning("governance.load_config_failed", error=str(e))
    
    def constrain_allocation_signal(
        self,
        staking_bps: int,
        lending_bps: int,
        trading_bps: int
    ) -> tuple[int, int, int]:
        """constrain allocation signal to respect governance limits. returns adjusted bps tuple."""
        # Apply min/max constraints
        constrained_staking = max(self._config.min_staking_allocation_bps, min(staking_bps, 10000))
        constrained_lending = min(lending_bps, self._config.max_lending_allocation_bps)
        constrained_trading = min(trading_bps, self._config.max_trading_allocation_bps)
        
        # Normalize to ensure sum = 10000 bps (100%)
        total = constrained_staking + constrained_lending + constrained_trading
        if total != 10000:
            # Adjust proportionally, respecting constraints
            scale = 10000 / total
            constrained_staking = int(constrained_staking * scale)
            constrained_lending = int(constrained_lending * scale)
            constrained_trading = 10000 - constrained_staking - constrained_lending  # Ensure sum = 10000
        
        # Log if constraints were applied
        if (constrained_staking != staking_bps or 
            constrained_lending != lending_bps or 
            constrained_trading != trading_bps):
            log.info(
                "governance.constraints_applied",
                original=f"{staking_bps}/{lending_bps}/{trading_bps}",
                constrained=f"{constrained_staking}/{constrained_lending}/{constrained_trading}",
                reason="DAO governance limits"
            )
        
        return constrained_staking, constrained_lending, constrained_trading
    
    def get_current_config(self) -> AgentGovernanceConfig:
        """Get current governance-controlled configuration"""
        return self._config
    
    async def health_check(self) -> Dict[str, Any]:
        """Return governance module health status"""
        return {
            "initialized": self._governance_initialized,
            "active_proposals": len(self._active_proposals),
            "last_check": self._last_check.isoformat() if self._last_check else None,
            "config_age_hours": (
                (datetime.now(timezone.utc) - self._config.last_updated).total_seconds() / 3600
            ) if self._config.last_updated else None,
            "current_limits": {
                "max_trading_bps": self._config.max_trading_allocation_bps,
                "max_lending_bps": self._config.max_lending_allocation_bps,
                "min_staking_bps": self._config.min_staking_allocation_bps,
            }
        }


# Global instance (initialized by agent)
_agent_governance: Optional[AgentGovernanceModule] = None


async def init_agent_governance(solana_client: SolanaAgentClient) -> AgentGovernanceModule:
    """Initialize global governance module"""
    global _agent_governance
    _agent_governance = AgentGovernanceModule(solana_client)
    await _agent_governance.initialize()
    return _agent_governance


def get_agent_governance() -> Optional[AgentGovernanceModule]:
    """Get global governance module instance"""
    return _agent_governance
