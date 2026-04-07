# insurance fund integration
# monitors balance, tracks premiums, processes claims, assesses risk
import asyncio
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal
from typing import Optional, List, Dict, Any
from enum import Enum

import structlog
from solders.pubkey import Pubkey

from agent.config import settings
from agent.core.solana_client import SolanaAgentClient
from agent.db.database import AsyncSessionLocal

log = structlog.get_logger()


class ClaimStatus(Enum):
    PENDING = "pending"
    UNDER_REVIEW = "under_review"
    APPROVED = "approved"
    REJECTED = "rejected"
    PAID = "paid"


class ClaimType(Enum):
    SMART_CONTRACT_EXPLOIT = "smart_contract_exploit"
    PROTOCOL_INSOLVENCY = "protocol_insolvency"
    FLASH_LOAN_ATTACK = "flash_loan_attack"
    PRICE_ORACLE_MANIPULATION = "price_oracle_manipulation"
    OTHER = "other"


@dataclass
class InsuranceClaim:
    # insurance claim data structure
    claim_id: str
    claimant: str
    vault_pubkey: str
    claim_type: ClaimType
    description: str
    claimed_amount: int  # in lamports
    status: ClaimStatus
    evidence_hash: str  # IPFS hash of evidence
    council_approvals: int
    submitted_at: datetime
    resolved_at: Optional[datetime] = None
    payout_amount: Optional[int] = None


@dataclass
class InsuranceFundState:
    # current state of insurance fund
    total_capital: int  # in lamports
    total_paid_out: int
    active_claims: int
    claim_count: int
    council_members: List[str]
    min_council_approvals: int
    premium_rate_bps: int  # Basis points (0.5% = 50 bps)
    is_active: bool
    last_updated: datetime


class InsuranceModule:
    # insurance fund integration for ai agent
    # monitors insurance fund health and adjusts agent behavior:
    # - reduces risk exposure if insurance fund is undercapitalized
    # - tracks claims and payouts
    # - ensures user protection is maintained
    
    # Minimum fund size as percentage of total TVL (1%)
    MIN_FUND_TVL_RATIO_BPS = 100  # 1%
    
    # Critical threshold - stop new deposits if below
    CRITICAL_FUND_TVL_RATIO_BPS = 50  # 0.5%
    
    # Target fund size (2% of TVL)
    TARGET_FUND_TVL_RATIO_BPS = 200  # 2%
    
    def __init__(self, solana_client: SolanaAgentClient):
        self.solana = solana_client
        self._fund_state: Optional[InsuranceFundState] = None
        self._last_update: Optional[datetime] = None
        self._claims_history: List[InsuranceClaim] = []
        
    async def initialize(self) -> bool:
        """Initialize insurance module and fetch current state"""
        try:
            await self.refresh_fund_state()
            log.info("insurance.initialized", 
                    total_capital=self._fund_state.total_capital if self._fund_state else 0,
                    is_active=self._fund_state.is_active if self._fund_state else False)
            return True
        except Exception as e:
            log.error("insurance.init_failed", error=str(e))
            return False
    
    async def refresh_fund_state(self) -> Optional[InsuranceFundState]:
        """Fetch latest insurance fund state from chain"""
        try:
            # Get insurance fund PDA
            from agent.core.solana_client import find_insurance_pda
            insurance_pda = find_insurance_pda(self.solana.program_id)
            
            # Fetch account data
            account_info = await self.solana._client.get_account_info(insurance_pda)
            if not account_info or not account_info.value:
                log.warning("insurance.fund_not_found")
                return None
            
            # Parse insurance fund state (simplified - real impl needs Anchor IDL)
            # Skip 8-byte discriminator and parse fields
            data = account_info.value.data
            
            # This is a placeholder - real implementation needs proper deserialization
            # Based on InsuranceFund struct in state.rs
            self._fund_state = InsuranceFundState(
                total_capital=0,  # Parse from data
                total_paid_out=0,
                active_claims=0,
                claim_count=0,
                council_members=[],
                min_council_approvals=2,
                premium_rate_bps=50,  # 0.5%
                is_active=True,
                last_updated=datetime.now(timezone.utc)
            )
            
            self._last_update = datetime.now(timezone.utc)
            return self._fund_state
            
        except Exception as e:
            log.error("insurance.refresh_failed", error=str(e))
            return None
    
    async def assess_insurance_health(self, total_tvl_lamports: int) -> Dict[str, Any]:
        """
        Assess insurance fund health relative to TVL.
        
        Returns health metrics and recommendations for agent behavior.
        """
        await self.refresh_fund_state()
        
        if not self._fund_state or not self._fund_state.is_active:
            return {
                "healthy": False,
                "status": "not_active",
                "recommendation": "pause_new_deposits",
                "reason": "Insurance fund not active",
            }
        
        fund_balance = self._fund_state.total_capital
        
        if total_tvl_lamports == 0:
            ratio_bps = 0
        else:
            ratio_bps = (fund_balance / total_tvl_lamports) * 10000
        
        # Determine health status
        if ratio_bps < self.CRITICAL_FUND_TVL_RATIO_BPS:
            status = "critical"
            healthy = False
            recommendation = "emergency_mode"
        elif ratio_bps < self.MIN_FUND_TVL_RATIO_BPS:
            status = "undercapitalized"
            healthy = False
            recommendation = "reduce_risk_exposure"
        elif ratio_bps < self.TARGET_FUND_TVL_RATIO_BPS:
            status = "adequate"
            healthy = True
            recommendation = "maintain_current"
        else:
            status = "strong"
            healthy = True
            recommendation = "normal_operations"
        
        return {
            "healthy": healthy,
            "status": status,
            "fund_balance_sol": fund_balance / 1e9,
            "total_tvl_sol": total_tvl_lamports / 1e9,
            "coverage_ratio_bps": ratio_bps,
            "coverage_ratio_pct": ratio_bps / 100,
            "target_ratio_bps": self.TARGET_FUND_TVL_RATIO_BPS,
            "recommendation": recommendation,
            "active_claims": self._fund_state.active_claims,
        }
    
    def adjust_allocation_for_insurance_risk(
        self,
        staking_bps: int,
        lending_bps: int,
        trading_bps: int,
        insurance_health: Dict[str, Any]
    ) -> tuple[int, int, int]:
        """
        Adjust AI allocation to account for insurance fund health.
        
        If insurance is undercapitalized, reduce risky allocations.
        """
        recommendation = insurance_health.get("recommendation", "normal_operations")
        
        if recommendation == "normal_operations":
            return staking_bps, lending_bps, trading_bps
        
        elif recommendation == "maintain_current":
            # Slight reduction in trading (riskiest)
            new_trading = int(trading_bps * 0.9)
            diff = trading_bps - new_trading
            # Add difference to staking (safest)
            new_staking = staking_bps + diff
            return new_staking, lending_bps, new_trading
        
        elif recommendation == "reduce_risk_exposure":
            # Significant reduction in trading and lending
            new_trading = int(trading_bps * 0.5)
            new_lending = int(lending_bps * 0.8)
            # Increase staking (staking via Marinade is safest)
            new_staking = 10000 - new_trading - new_lending
            
            log.warning(
                "insurance.risk_reduction_applied",
                reason="Insurance fund undercapitalized",
                original=f"{staking_bps}/{lending_bps}/{trading_bps}",
                adjusted=f"{new_staking}/{new_lending}/{new_trading}",
            )
            return new_staking, new_lending, new_trading
        
        elif recommendation == "emergency_mode":
            # Emergency: 100% in staking only
            log.error(
                "insurance.emergency_mode",
                reason="Insurance fund at critical levels",
                action="All allocations moved to staking"
            )
            return 10000, 0, 0  # 100% staking
        
        return staking_bps, lending_bps, trading_bps
    
    async def submit_claim(
        self,
        vault_pubkey: str,
        claim_type: ClaimType,
        description: str,
        claimed_amount: int,
        evidence_ipfs_hash: str
    ) -> Optional[str]:
        """
        Submit insurance claim on behalf of vault owner.
        
        This would be called when a vault suffers a loss.
        """
        try:
            log.info(
                "insurance.claim.submitting",
                vault=vault_pubkey,
                claim_type=claim_type.value,
                amount=claimed_amount,
            )
            
            # Call on-chain instruction to submit claim
            # This is a placeholder - real implementation needs CPI call
            
            return None  # Return claim ID
            
        except Exception as e:
            log.error("insurance.claim.submit_failed", error=str(e))
            return None
    
    async def get_claims_for_vault(self, vault_pubkey: str) -> List[InsuranceClaim]:
        """Get all claims for a specific vault"""
        # Query from database or chain
        return [c for c in self._claims_history if c.vault_pubkey == vault_pubkey]
    
    async def calculate_premium(self, deposit_amount: int) -> int:
        """
        Calculate insurance premium for a deposit.
        
        Premium is 0.5% of deposit (50 bps).
        """
        if not self._fund_state:
            await self.refresh_fund_state()
        
        if not self._fund_state:
            return 0
        
        premium_bps = self._fund_state.premium_rate_bps
        premium = (deposit_amount * premium_bps) // 10000
        
        return premium
    
    async def track_premium_collection(self, vault_pubkey: str, premium_amount: int):
        """Track collected premium for analytics"""
        log.info(
            "insurance.premium.collected",
            vault=vault_pubkey,
            amount_lamports=premium_amount,
            amount_sol=premium_amount / 1e9,
        )
    
    async def should_halt_for_claim(self, vault_pubkey: str) -> bool:
        """
        Check if vault operations should be halted due to pending claim.
        
        Returns True if there's an active claim that should pause rebalancing.
        """
        claims = await self.get_claims_for_vault(vault_pubkey)
        
        for claim in claims:
            if claim.status in [ClaimStatus.PENDING, ClaimStatus.UNDER_REVIEW]:
                return True
        
        return False
    
    async def health_check(self) -> Dict[str, Any]:
        """Return insurance module health status"""
        return {
            "initialized": self._fund_state is not None,
            "fund_active": self._fund_state.is_active if self._fund_state else False,
            "total_capital_sol": (self._fund_state.total_capital / 1e9) if self._fund_state else 0,
            "active_claims": self._fund_state.active_claims if self._fund_state else 0,
            "last_update": self._last_update.isoformat() if self._last_update else None,
        }


# Global instance
_insurance_module: Optional[InsuranceModule] = None


async def init_insurance_module(solana_client: SolanaAgentClient) -> InsuranceModule:
    """Initialize global insurance module"""
    global _insurance_module
    _insurance_module = InsuranceModule(solana_client)
    await _insurance_module.initialize()
    return _insurance_module


def get_insurance_module() -> Optional[InsuranceModule]:
    """Get global insurance module instance"""
    return _insurance_module
