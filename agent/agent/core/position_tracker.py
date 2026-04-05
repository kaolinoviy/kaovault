"""
Position tracker for DeFi allocations per vault.
Knows how much SOL is currently allocated to each strategy (staking, lending, trading)
and calculates the deltas needed to reach the new target allocation.

PERSISTENCE: Positions are saved to PostgreSQL (PositionState table) after every
CPI operation and loaded on startup. This prevents double-staking after container restarts.

Flow:
1. On startup: load from DB, then reconcile with on-chain state
2. On each cycle: calculate delta = target - current, execute only the delta
3. After CPI success: update in-memory tracking + save to DB
4. Periodically: reconcile with on-chain state to catch drift
"""
import structlog
from dataclasses import dataclass, field
from typing import Dict, Optional

log = structlog.get_logger()


@dataclass
class VaultPosition:
    """Current DeFi allocation state for a single vault."""

    vault_pubkey: str
    vault_owner: str

    # Current allocations in lamports (tracked by us)
    staking_lamports: int = 0      # SOL staked via Marinade (as mSOL)
    lending_lamports: int = 0      # SOL deposited in marginfi/Kamino
    trading_lamports: int = 0      # SOL swapped via Jupiter (USDC position)

    # Available SOL in vault PDA (not yet allocated)
    free_lamports: int = 0

    # Total value = free + staking + lending + trading
    @property
    def total_lamports(self) -> int:
        return self.free_lamports + self.staking_lamports + self.lending_lamports + self.trading_lamports

    # Latest decision sequence that was used for CPI
    last_cpi_decision_sequence: int = -1


@dataclass
class RebalanceOrder:
    """Delta operations needed to reach target allocation."""

    # Negative = withdraw from protocol, Positive = deposit into protocol
    staking_delta: int = 0
    lending_delta: int = 0
    trading_delta: int = 0

    # Ordered operations: withdrawals first, then deposits
    @property
    def withdrawals(self) -> list[tuple[str, int]]:
        """Operations that free up SOL (must execute first)."""
        ops = []
        if self.staking_delta < 0:
            ops.append(("unstake_marinade", abs(self.staking_delta)))
        if self.lending_delta < 0:
            ops.append(("withdraw_marginfi", abs(self.lending_delta)))
        if self.trading_delta < 0:
            ops.append(("swap_usdc_to_sol", abs(self.trading_delta)))
        return ops

    @property
    def deposits(self) -> list[tuple[str, int]]:
        """Operations that allocate SOL (execute after withdrawals)."""
        ops = []
        if self.staking_delta > 0:
            ops.append(("stake_marinade", self.staking_delta))
        if self.lending_delta > 0:
            ops.append(("deposit_marginfi", self.lending_delta))
        if self.trading_delta > 0:
            ops.append(("swap_sol_to_usdc", self.trading_delta))
        return ops

    @property
    def has_work(self) -> bool:
        return bool(self.withdrawals or self.deposits)


class PositionTracker:
    """
    Tracks and reconciles DeFi positions across all vaults.
    Persists to PostgreSQL (PositionState table) on every mutation,
    and loads from DB on startup to survive container restarts.
    """

    def __init__(self):
        self._positions: Dict[str, VaultPosition] = {}
        self._db_loaded = False

    async def load_from_db(self):
        """Load all persisted positions from PostgreSQL on startup."""
        if self._db_loaded:
            return
        try:
            from agent.db.engine import AsyncSessionLocal
            from agent.db.models import PositionState
            from sqlalchemy import select

            async with AsyncSessionLocal() as session:
                result = await session.execute(select(PositionState))
                rows = result.scalars().all()
                for row in rows:
                    pos = VaultPosition(
                        vault_pubkey=row.vault_pubkey,
                        vault_owner=row.vault_owner,
                        staking_lamports=row.staking_lamports or 0,
                        lending_lamports=row.lending_lamports or 0,
                        trading_lamports=row.trading_lamports or 0,
                        free_lamports=row.free_lamports or 0,
                        last_cpi_decision_sequence=row.last_cpi_decision_sequence or -1,
                    )
                    self._positions[row.vault_pubkey] = pos
                    log.info(
                        "position.loaded_from_db",
                        vault=row.vault_pubkey[:16],
                        staking=pos.staking_lamports,
                        lending=pos.lending_lamports,
                        trading=pos.trading_lamports,
                        free=pos.free_lamports,
                    )
            self._db_loaded = True
            log.info("position.db_load_complete", count=len(self._positions))
        except Exception as e:
            log.error("position.db_load_failed", error=str(e))
            self._db_loaded = True  # Don't retry on every call

    async def _persist_position(self, vault_pubkey: str):
        """Save a single position to PostgreSQL."""
        pos = self._positions.get(vault_pubkey)
        if not pos:
            return
        try:
            from agent.db.engine import AsyncSessionLocal
            from agent.db.models import PositionState
            from sqlalchemy import select

            async with AsyncSessionLocal() as session:
                result = await session.execute(
                    select(PositionState).where(PositionState.vault_pubkey == vault_pubkey)
                )
                existing = result.scalar_one_or_none()

                if existing:
                    existing.vault_owner = pos.vault_owner
                    existing.staking_lamports = pos.staking_lamports
                    existing.lending_lamports = pos.lending_lamports
                    existing.trading_lamports = pos.trading_lamports
                    existing.free_lamports = pos.free_lamports
                    existing.last_cpi_decision_sequence = pos.last_cpi_decision_sequence
                else:
                    new_row = PositionState(
                        vault_pubkey=vault_pubkey,
                        vault_owner=pos.vault_owner,
                        staking_lamports=pos.staking_lamports,
                        lending_lamports=pos.lending_lamports,
                        trading_lamports=pos.trading_lamports,
                        free_lamports=pos.free_lamports,
                        last_cpi_decision_sequence=pos.last_cpi_decision_sequence,
                    )
                    session.add(new_row)

                await session.commit()
        except Exception as e:
            log.warning("position.persist_failed", vault=vault_pubkey[:16], error=str(e))

    def get_position(self, vault_pubkey: str) -> VaultPosition:
        """Get (or create) position record for a vault."""
        if vault_pubkey not in self._positions:
            self._positions[vault_pubkey] = VaultPosition(
                vault_pubkey=vault_pubkey,
                vault_owner="",
            )
        return self._positions[vault_pubkey]

    def init_position(self, vault_pubkey: str, vault_owner: str, current_value: int) -> VaultPosition:
        """
        Initialize position from on-chain vault state.
        Called when we first see a vault or after reconciliation.
        If no prior tracking exists, assume all funds are free (unallocated).
        """
        pos = self.get_position(vault_pubkey)
        pos.vault_owner = vault_owner

        if pos.total_lamports == 0 and current_value > 0:
            # First time: assume everything is free (unallocated)
            pos.free_lamports = current_value
            log.info(
                "position.init",
                vault=vault_pubkey[:16],
                free=current_value,
            )
        return pos

    def calculate_rebalance(
        self,
        vault_pubkey: str,
        total_value: int,
        target_staking_bps: int,
        target_lending_bps: int,
        target_trading_bps: int,
        min_trade_lamports: int = 10_000_000,
        threshold_bps: int = 500,
    ) -> RebalanceOrder:
        """
        Calculate the rebalance orders needed to reach target allocation.

        Returns a RebalanceOrder with deltas in lamports:
        - Positive delta = deposit more into protocol
        - Negative delta = withdraw from protocol

        Args:
            vault_pubkey: Vault to rebalance
            total_value: Total vault value in lamports (from on-chain)
            target_staking_bps: Target staking allocation in BPS
            target_lending_bps: Target lending allocation in BPS
            target_trading_bps: Target trading allocation in BPS
            min_trade_lamports: Minimum lamports per operation
            threshold_bps: Minimum drift in BPS before rebalancing
        """
        pos = self.get_position(vault_pubkey)

        # Target allocations in lamports
        target_staking = int(total_value * target_staking_bps / 10_000)
        target_lending = int(total_value * target_lending_bps / 10_000)
        target_trading = int(total_value * target_trading_bps / 10_000)

        # Deltas
        staking_delta = target_staking - pos.staking_lamports
        lending_delta = target_lending - pos.lending_lamports
        trading_delta = target_trading - pos.trading_lamports

        # Check if drift exceeds threshold
        if total_value > 0:
            staking_drift_bps = abs(staking_delta) * 10_000 // total_value
            lending_drift_bps = abs(lending_delta) * 10_000 // total_value
            trading_drift_bps = abs(trading_delta) * 10_000 // total_value
            max_drift = max(staking_drift_bps, lending_drift_bps, trading_drift_bps)
        else:
            max_drift = 0

        if max_drift < threshold_bps:
            log.info(
                "position.no_rebalance",
                vault=vault_pubkey[:16],
                max_drift_bps=max_drift,
                threshold=threshold_bps,
            )
            return RebalanceOrder()

        # Zero out deltas below minimum trade size, but track cumulative suppressed drift.
        suppressed = []
        if abs(staking_delta) < min_trade_lamports:
            suppressed.append(("staking", abs(staking_delta)))
            staking_delta = 0
        if abs(lending_delta) < min_trade_lamports:
            suppressed.append(("lending", abs(lending_delta)))
            lending_delta = 0
        if abs(trading_delta) < min_trade_lamports:
            suppressed.append(("trading", abs(trading_delta)))
            trading_delta = 0

        cumulative_suppressed = sum(amt for _, amt in suppressed)
        if cumulative_suppressed >= 2 * min_trade_lamports and suppressed:
            # Force-rebalance the largest suppressed delta
            suppressed.sort(key=lambda x: x[1], reverse=True)
            largest_strategy, _ = suppressed[0]
            if largest_strategy == "staking":
                staking_delta = target_staking - pos.staking_lamports
            elif largest_strategy == "lending":
                lending_delta = target_lending - pos.lending_lamports
            else:
                trading_delta = target_trading - pos.trading_lamports
            log.info(
                "position.forced_rebalance",
                vault=vault_pubkey[:16],
                strategy=largest_strategy,
                cumulative_suppressed=cumulative_suppressed,
            )

        order = RebalanceOrder(
            staking_delta=staking_delta,
            lending_delta=lending_delta,
            trading_delta=trading_delta,
        )

        log.info(
            "position.rebalance.calculated",
            vault=vault_pubkey[:16],
            staking_delta=staking_delta,
            lending_delta=lending_delta,
            trading_delta=trading_delta,
            current_staking=pos.staking_lamports,
            current_lending=pos.lending_lamports,
            current_trading=pos.trading_lamports,
        )

        return order

    async def record_staking_deposit(self, vault_pubkey: str, amount_lamports: int):
        """Record successful Marinade staking."""
        pos = self.get_position(vault_pubkey)
        pos.staking_lamports += amount_lamports
        pos.free_lamports = max(0, pos.free_lamports - amount_lamports)
        log.info("position.staking.deposited", vault=vault_pubkey[:16], amount=amount_lamports)
        await self._persist_position(vault_pubkey)

    async def record_staking_withdraw(self, vault_pubkey: str, amount_lamports: int):
        """Record Marinade unstake."""
        pos = self.get_position(vault_pubkey)
        pos.staking_lamports = max(0, pos.staking_lamports - amount_lamports)
        pos.free_lamports += amount_lamports
        log.info("position.staking.withdrawn", vault=vault_pubkey[:16], amount=amount_lamports)
        await self._persist_position(vault_pubkey)

    async def record_lending_deposit(self, vault_pubkey: str, amount_lamports: int):
        """Record marginfi lending deposit."""
        pos = self.get_position(vault_pubkey)
        pos.lending_lamports += amount_lamports
        pos.free_lamports = max(0, pos.free_lamports - amount_lamports)
        log.info("position.lending.deposited", vault=vault_pubkey[:16], amount=amount_lamports)
        await self._persist_position(vault_pubkey)

    async def record_lending_withdraw(self, vault_pubkey: str, amount_lamports: int):
        """Record marginfi lending withdrawal."""
        pos = self.get_position(vault_pubkey)
        pos.lending_lamports = max(0, pos.lending_lamports - amount_lamports)
        pos.free_lamports += amount_lamports
        log.info("position.lending.withdrawn", vault=vault_pubkey[:16], amount=amount_lamports)
        await self._persist_position(vault_pubkey)

    async def record_trading_entry(self, vault_pubkey: str, amount_lamports: int):
        """Record Jupiter SOL→USDC swap (enter trading position)."""
        pos = self.get_position(vault_pubkey)
        pos.trading_lamports += amount_lamports
        pos.free_lamports = max(0, pos.free_lamports - amount_lamports)
        log.info("position.trading.entered", vault=vault_pubkey[:16], amount=amount_lamports)
        await self._persist_position(vault_pubkey)

    async def record_trading_exit(self, vault_pubkey: str, amount_lamports: int):
        """Record Jupiter USDC→SOL swap (exit trading position)."""
        pos = self.get_position(vault_pubkey)
        pos.trading_lamports = max(0, pos.trading_lamports - amount_lamports)
        pos.free_lamports += amount_lamports
        log.info("position.trading.exited", vault=vault_pubkey[:16], amount=amount_lamports)
        await self._persist_position(vault_pubkey)

    def reconcile_from_chain(
        self,
        vault_pubkey: str,
        vault_pda_balance: int,
        msol_balance_lamports: int = 0,
        marginfi_deposit_lamports: int = 0,
        usdc_balance_lamports: int = 0,
    ):
        """
        Reconcile tracked positions with on-chain reality.
        Called periodically to catch drift from failed/partial CPI execution.

        Args:
            vault_pubkey: Vault to reconcile
            vault_pda_balance: Raw SOL lamports in the vault PDA
            msol_balance_lamports: SOL-equivalent of mSOL in vault's mSOL ATA
            marginfi_deposit_lamports: SOL deposited in marginfi
            usdc_balance_lamports: SOL-equivalent of USDC in vault's USDC ATA
        """
        pos = self.get_position(vault_pubkey)
        old_total = pos.total_lamports

        pos.free_lamports = vault_pda_balance
        pos.staking_lamports = msol_balance_lamports
        pos.lending_lamports = marginfi_deposit_lamports
        pos.trading_lamports = usdc_balance_lamports

        new_total = pos.total_lamports
        drift = abs(new_total - old_total)

        log.info(
            "position.reconciled",
            vault=vault_pubkey[:16],
            free=vault_pda_balance,
            staking=msol_balance_lamports,
            lending=marginfi_deposit_lamports,
            trading=usdc_balance_lamports,
            total=new_total,
            drift=drift,
        )

    def get_summary(self, vault_pubkey: str) -> dict:
        """Return a summary dict for logging / API response."""
        pos = self.get_position(vault_pubkey)
        total = pos.total_lamports
        return {
            "vault": vault_pubkey[:16],
            "free_lamports": pos.free_lamports,
            "staking_lamports": pos.staking_lamports,
            "lending_lamports": pos.lending_lamports,
            "trading_lamports": pos.trading_lamports,
            "total_lamports": total,
            "staking_pct": round(pos.staking_lamports / total * 100, 1) if total else 0,
            "lending_pct": round(pos.lending_lamports / total * 100, 1) if total else 0,
            "trading_pct": round(pos.trading_lamports / total * 100, 1) if total else 0,
        }
