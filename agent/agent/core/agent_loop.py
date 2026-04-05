"""
Main agent loop. Runs every 15 minutes via APScheduler.
Pipeline: fetch yields → fetch vaults → analyse market → submit decision → execute allocation → execute DeFi CPI → log
"""
import asyncio
import json
import time
from dataclasses import asdict
from datetime import datetime, timezone

import structlog
from sqlalchemy import select, desc, distinct
from sqlalchemy.ext.asyncio import AsyncSession

from agent.config import settings
from agent.core.market_analyzer import MarketAnalyzer
from agent.core.ml_model import predictor_instance
from agent.core.solana_client import SolanaAgentClient, build_decision_hash
from agent.core.position_tracker import PositionTracker
from agent.core.yield_fetcher import YieldFetcher
from agent.db.engine import AsyncSessionLocal
from agent.db.models import DecisionLog, VaultSnapshot
from agent.metrics import DECISIONS_TOTAL, CYCLE_DURATION, ACTIVE_VAULTS, TX_ERRORS
from agent.bot import broadcast_rebalance_notification  # TG Bot

log = structlog.get_logger()


RISK_PROFILE_MAP = {
    "RiskProfile.Conservative": "conservative",
    "RiskProfile.Balanced": "balanced",
    "RiskProfile.Aggressive": "aggressive",
    "{Conservative}": "conservative",
    "{Balanced}": "balanced",
    "{Aggressive}": "aggressive",
}


class AgentLoop:
    def __init__(self):
        self.analyzer = MarketAnalyzer()
        self.solana = SolanaAgentClient()
        self.yield_fetcher = YieldFetcher()
        self.position_tracker = PositionTracker()
        self._running = False
        self._max_workers = max(1, int(settings.MAX_CONCURRENT_VAULTS))
        self._latest_yields = None  # cached per cycle
        self._positions_loaded = False  # DB load guard

    async def close(self):
        await self.analyzer.close()
        await self.solana.close()
        await self.yield_fetcher.close()

    async def run_cycle(self):
        """Single decision cycle across all active vaults."""

        cycle_start = time.time()
        log.info("agent.cycle.start", ts=cycle_start)

        # Load position tracker from DB on first cycle (survives container restarts)
        if not self._positions_loaded:
            await self.position_tracker.load_from_db()
            self._positions_loaded = True

        # Backfill previous cycle's actual return for ML training
        try:
            await self._backfill_ml_target()
        except Exception as e:
            log.warning("ml.backfill.cycle_error", error=str(e))

        try:
            # ── Step 0: Fetch real protocol yields ────────────────────
            try:
                self._latest_yields = await self.yield_fetcher.fetch_all_yields()
                self.yield_fetcher.persist_yields(self._latest_yields)
                log.info(
                    "agent.cycle.yields_fetched",
                    marinade_apy=self._latest_yields.marinade_apy,
                    marginfi_sol=self._latest_yields.marginfi_sol_supply_apy,
                    kamino_sol=self._latest_yields.kamino_sol_supply_apy,
                )
            except Exception as e:
                log.warning("agent.cycle.yields_failed", error=str(e))
                self._latest_yields = None

            vaults = await self.solana.fetch_all_active_vaults()
            if not vaults:
                log.info("agent.cycle.no_vaults")
                ACTIVE_VAULTS.set(0)
                return

            ACTIVE_VAULTS.set(len(vaults))
            log.info("agent.cycle.vaults_found", count=len(vaults))

            # Convert yields to dict for ML model
            yields_dict = asdict(self._latest_yields) if self._latest_yields else None

            # Pre-populate profile cache sequentially to avoid concurrent market API hits
            profile_cache = {}
            distinct_profiles = set()
            for vault in vaults:
                profile_raw = vault.get("risk_profile", "RiskProfile.Balanced")
                profile = RISK_PROFILE_MAP.get(profile_raw, "balanced")
                distinct_profiles.add(profile)

            for profile in distinct_profiles:
                try:
                    snapshot, signal = await self.analyzer.analyse(
                        risk_profile=profile,
                        protocol_yields=yields_dict,
                    )
                    profile_cache[profile] = (snapshot, signal)
                except Exception as e:
                    log.error("market.analyse.failed", profile=profile, error=str(e))

            if not profile_cache:
                log.error("agent.cycle.no_analysis", reason="all profiles failed")
                return

            # Introduce jitter to smooth out API spikes on cycle start
            import random
            jitter = random.uniform(2.0, 15.0)
            log.info("agent.cycle.jitter", delay=round(jitter, 2))
            await asyncio.sleep(jitter)

            # Producer/Consumer Queue Pattern for scalable concurrent execution
            queue = asyncio.Queue()
            
            # Producer: fill the queue with all vaults
            for vault in vaults:
                queue.put_nowait(vault)
                
            # Worker pool to process vaults concurrently without overloading the RPC.
            num_workers = max(1, min(self._max_workers, len(vaults)))
            
            async def worker():
                while True:
                    try:
                        vault = queue.get_nowait()
                    except asyncio.QueueEmpty:
                        break
                        
                    try:
                        await self._process_vault(vault, profile_cache)
                        DECISIONS_TOTAL.labels(status="success").inc()
                    except Exception as e:
                        log.error("vault.process.failed", vault=vault["pubkey"], error=str(e))
                        DECISIONS_TOTAL.labels(status="error").inc()
                    finally:
                        queue.task_done()
            
            # Start consumers and wait for queue to be fully processed
            workers = [asyncio.create_task(worker()) for _ in range(num_workers)]
            await asyncio.gather(*workers)

        except Exception as e:
            log.error("agent.cycle.failed", error=str(e), exc_info=True)
        finally:
            elapsed = time.time() - cycle_start
            CYCLE_DURATION.observe(elapsed)
            log.info("agent.cycle.complete", elapsed_s=round(elapsed, 2))

    async def _process_vault(self, vault: dict, profile_cache: dict):
        profile_raw = vault.get("risk_profile", "RiskProfile.Balanced")
        profile = RISK_PROFILE_MAP.get(profile_raw, "balanced")
        vault_pubkey = vault["pubkey"]
        vault_owner = vault["owner"]

        # If previous cycle submitted a decision but failed to execute it,
        # execute the pending record first and skip creating a new one.
        pending_result = await self.solana.try_execute_pending_decision(vault_owner)
        if pending_result:
            pending_sequence, pending_execute_sig = pending_result
            if pending_execute_sig:
                async with AsyncSessionLocal() as session:
                    result = await session.execute(
                        select(DecisionLog)
                        .where(
                            DecisionLog.vault_pubkey == vault_pubkey,
                            DecisionLog.sequence == pending_sequence,
                        )
                        .order_by(desc(DecisionLog.created_at))
                        .limit(1)
                    )
                    pending_record = result.scalar_one_or_none()
                    if pending_record:
                        pending_record.on_chain_submitted = True
                        pending_record.on_chain_executed = True
                        pending_record.execute_tx_sig = pending_execute_sig
                        pending_record.executed_at = datetime.now(timezone.utc)
                        await session.commit()

                log.warning(
                    "vault.pending_decision.executed",
                    vault=vault_pubkey,
                    sequence=pending_sequence,
                    tx=pending_execute_sig,
                )
            else:
                log.warning(
                    "vault.pending_decision.unresolved",
                    vault=vault_pubkey,
                    sequence=pending_sequence,
                )
            return

        # Reuse market analysis per profile within same cycle
        if profile not in profile_cache:
            yields_dict = asdict(self._latest_yields) if self._latest_yields else None
            snapshot, signal = await self.analyzer.analyse(risk_profile=profile, protocol_yields=yields_dict)
            profile_cache[profile] = (snapshot, signal)
        else:
            snapshot, signal = profile_cache[profile]

        sequence = await self.solana.get_current_total_decisions(
            vault_owner=vault_owner,
            fallback=int(vault.get("total_decisions", 0)),
        )
        ts = int(time.time())
        sol_price_cents = int(snapshot.sol_price_usd * 100)

        decision_hash = build_decision_hash(
            vault=vault_pubkey,
            staking_bps=signal.staking_bps,
            lending_bps=signal.lending_bps,
            trading_bps=signal.trading_bps,
            confidence=signal.confidence,
            volatility=signal.volatility,
            sol_price_cents=sol_price_cents,
            sequence=sequence,
            timestamp=ts,
        )
        hash_hex = decision_hash.hex()

        log.info(
            "vault.decision",
            vault=vault_pubkey,
            seq=sequence,
            alloc=f"{signal.staking_bps}/{signal.lending_bps}/{signal.trading_bps}",
            confidence=signal.confidence,
            safe_mode=signal.safe_mode,
            hash=hash_hex[:16] + "...",
        )

        # Save to DB first (pre-execution record)
        async with AsyncSessionLocal() as session:
            existing_result = await session.execute(
                select(DecisionLog)
                .where(
                    DecisionLog.vault_pubkey == vault_pubkey,
                    DecisionLog.sequence == sequence,
                )
                .order_by(desc(DecisionLog.created_at))
                .limit(1)
            )
            record = existing_result.scalar_one_or_none()

            if record is None:
                record = DecisionLog(vault_pubkey=vault_pubkey, sequence=sequence, decision_hash=hash_hex)
                session.add(record)

            record.decision_hash = hash_hex
            record.staking_bps = signal.staking_bps
            record.lending_bps = signal.lending_bps
            record.trading_bps = signal.trading_bps
            record.confidence_score = signal.confidence
            record.market_volatility = signal.volatility
            record.sol_price_usd = snapshot.sol_price_usd
            record.expected_return = signal.expected_return
            record.sharpe_ratio = signal.sharpe_ratio
            record.portfolio_std = signal.portfolio_std
            record.safe_mode_triggered = signal.safe_mode
            record.on_chain_submitted = False
            record.on_chain_executed = False
            record.submit_tx_sig = None
            record.execute_tx_sig = None
            record.executed_at = None
            record.market_snapshot = {
                "sol_price": snapshot.sol_price_usd,
                "price_change_24h": snapshot.sol_price_change_24h,
                "volatility": snapshot.realized_volatility_24h,
                "fear_greed": snapshot.fear_greed_proxy,
                "reasoning": signal.reasoning,
                "target_mint": signal.target_mint,
                "snapshot_hash": signal.snapshot_hash,
            }

            await session.commit()
            record_id = record.id

        # Submit decision on-chain with retry
        submit_sig = None
        for attempt in range(3):
            try:
                submit_sig = await self.solana.submit_decision_tx(
                    vault_owner=vault_owner,
                    decision_hash=decision_hash,
                    staking_bps=signal.staking_bps,
                    lending_bps=signal.lending_bps,
                    trading_bps=signal.trading_bps,
                    confidence=signal.confidence,
                    volatility=signal.volatility,
                    sequence=sequence,
                )
                break
            except Exception as e:
                log.error("submit.failed", vault=vault_pubkey, attempt=attempt + 1, error=str(e))
                TX_ERRORS.labels(stage="submit").inc()
                if attempt < 2:
                    await asyncio.sleep(2 ** attempt)

        # Wait for on-chain confirmation then execute with retry
        execute_sig = None
        if submit_sig:
            try:
                await self.solana.wait_for_confirmation(submit_sig)
            except Exception as e:
                log.warning("submit.confirm.timeout", vault=vault_pubkey, error=str(e))

            for attempt in range(3):
                try:
                    execute_sig = await self.solana.execute_allocation_tx(
                        vault_owner=vault_owner,
                        sequence=sequence,
                    )
                    break
                except Exception as e:
                    log.error("execute.failed", vault=vault_pubkey, attempt=attempt + 1, error=str(e))
                    TX_ERRORS.labels(stage="execute").inc()
                    if attempt < 2:
                        await asyncio.sleep(2 ** attempt)

        # Update DB record with tx sigs
        async with AsyncSessionLocal() as session:
            result = await session.execute(
                select(DecisionLog).where(DecisionLog.id == record_id)
            )
            rec = result.scalar_one_or_none()
            if rec:
                rec.on_chain_submitted = submit_sig is not None
                rec.on_chain_executed = execute_sig is not None
                rec.submit_tx_sig = submit_sig
                rec.execute_tx_sig = execute_sig
                rec.executed_at = datetime.now(timezone.utc)
                await session.commit()

        # ── Auto-compound: if vault has auto_compound enabled and there's profit,
        # call compound_yield on-chain (agent-callable, unlike distribute_yield).
        if execute_sig:
            try:
                await self._try_auto_compound(vault_owner, vault)

            except Exception as e:
                log.warning("auto_compound.failed", vault=vault_pubkey, error=str(e))

        # ── Execute real DeFi operations via CPI ─────────────────
        if settings.ENABLE_REAL_CPI and execute_sig:
            try:
                await self._execute_defi_operations(
                    vault_owner=vault_owner,
                    vault=vault,
                    staking_bps=signal.staking_bps,
                    lending_bps=signal.lending_bps,
                    trading_bps=signal.trading_bps,
                    target_mint=signal.target_mint,
                    reasoning=signal.reasoning,
                )
            except Exception as e:
                log.error("defi.execution.failed", vault=vault_pubkey, error=str(e))
                TX_ERRORS.labels(stage="defi_cpi").inc()

        # Snapshot current vault state
        await self._snapshot_vault(vault, snapshot.sol_price_usd)

    async def _execute_defi_operations(
        self,
        vault_owner: str,
        vault: dict,
        staking_bps: int,
        lending_bps: int,
        trading_bps: int,
        target_mint: str,
        reasoning: str,
    ):
        """
        Execute real DeFi operations based on the allocation decision.
        Uses delta-based rebalancing via PositionTracker:
        1. Calculate difference between current and target allocations
        2. Execute withdrawals FIRST (free up SOL)
        3. Execute deposits SECOND (allocate SOL)

        This prevents double-staking and ensures sufficient balance for new allocations.
        """
        vault_pubkey = vault.get("pubkey", "")
        current_value = vault.get("current_value", 0)
        if current_value < settings.MIN_TRADE_LAMPORTS:
            log.info("defi.skip.low_balance", value=current_value)
            return

        # Get the latest executed decision sequence (needed for on-chain CPI validation)
        # FIX AGENT-2: On-chain CPI validation checks decision.sequence == vault.total_decisions - 1
        # So we need total_decisions - 1, not total_decisions
        raw_sequence = self.solana.get_latest_decision_sequence(vault)
        decision_sequence = max(0, raw_sequence - 1)
        if raw_sequence <= 0:
            log.warning("defi.skip.no_decisions", vault=vault_pubkey[:16])
            return

        # Initialize position tracking for this vault
        self.position_tracker.init_position(vault_pubkey, vault_owner, current_value)

        # ── State Machine Recovery & Reconciliation ────────────
        # Fetch real on-chain token balances to recover from crashed rebalances
        try:
            from agent.core.protocols.marinade import MSOL_MINT
            from agent.core.protocols.jupiter import USDC_MINT
            from solders.pubkey import Pubkey
            
            vpda = Pubkey.from_string(vault_pubkey)
            real_sol = await self.solana.get_vault_pda_balance(vault_owner)
            real_msol = await self.solana.get_token_balance(vpda, Pubkey.from_string(MSOL_MINT))
            real_usdc = 0
            from agent.core.market_analyzer import MarketAnalyzer
            for symbol, mint_str in MarketAnalyzer.AVAILABLE_TRADING_MINTS.items():
                bal = await self.solana.get_token_balance(vpda, Pubkey.from_string(mint_str))
                if bal > real_usdc:
                    real_usdc = bal
            
            
            # Very rough estimation of equivalent value (USDC -> SOL) just for state recovery
            import asyncio
            from agent.core.ml_model import predictor_instance # for sol price or use generic
            # Assume 1 mSOL = 1.1 SOL, generic
            msol_sol_estimated = int(real_msol * 1.1)
            # Use current_value to infer total, but lending is harder. We will just use the tracked lending or 0.
            # This is a safe recovery mechanism for unstaked funds sitting around
            pos = self.position_tracker.get_position(vault_pubkey)
            self.position_tracker.reconcile_from_chain(
                vault_pubkey=vault_pubkey,
                vault_pda_balance=real_sol,
                msol_balance_lamports=msol_sol_estimated if real_msol > 0 else 0,
                marginfi_deposit_lamports=pos.lending_lamports, # Keep existing lending
                usdc_balance_lamports=pos.trading_lamports if real_usdc > 0 else 0 
            )
        except Exception as e:
            log.warning("defi.reconcile.failed", error=str(e))

        # Calculate rebalance orders (delta-based)
        order = self.position_tracker.calculate_rebalance(
            vault_pubkey=vault_pubkey,
            total_value=current_value,
            target_staking_bps=staking_bps,
            target_lending_bps=lending_bps,
            target_trading_bps=trading_bps,
            min_trade_lamports=settings.MIN_TRADE_LAMPORTS,
            threshold_bps=settings.REBALANCE_THRESHOLD_BPS,
        )

        if not order.has_work:
            log.info("defi.skip.positions_aligned", vault=vault_pubkey[:16])
            return

        log.info(
            "defi.rebalance.start",
            vault_owner=vault_owner,
            staking_delta=order.staking_delta,
            lending_delta=order.lending_delta,
            trading_delta=order.trading_delta,
        )

        # ── Phase 1: Execute WITHDRAWALS first (free up SOL) ────────────
        for op_name, amount in order.withdrawals:
            try:
                if op_name == "swap_usdc_to_sol":
                    # Exit trading: Find which token is actually held
                    from agent.core.protocols.jupiter import SOL_MINT
                    from agent.core.market_analyzer import MarketAnalyzer
                    from solders.pubkey import Pubkey
                    
                    vpda = Pubkey.from_string(vault_pubkey)
                    held_mint = target_mint
                    held_amount = 0
                    for symbol, mint_str in MarketAnalyzer.AVAILABLE_TRADING_MINTS.items():
                        bal = await self.solana.get_token_balance(vpda, Pubkey.from_string(mint_str))
                        if bal > held_amount:
                            held_amount = bal
                            held_mint = mint_str

                    sig = await self.solana.execute_jupiter_swap(
                        vault_owner=vault_owner,
                        input_mint=held_mint,
                        output_mint=SOL_MINT,
                        amount=amount,
                        decision_sequence=decision_sequence,
                        slippage_bps=settings.MAX_SWAP_SLIPPAGE_BPS,
                    )
                    if sig:
                        await self.position_tracker.record_trading_exit(vault_pubkey, amount)
                        log.info("defi.withdraw.jupiter.ok", tx=sig, amount=amount)

                elif op_name == "unstake_marinade":
                    # Instant unstake using Jupiter Swap (mSOL -> SOL)
                    from agent.core.protocols.jupiter import SOL_MINT
                    from agent.core.protocols.marinade import MSOL_MINT
                    sig = await self.solana.execute_jupiter_swap(
                        vault_owner=vault_owner,
                        input_mint=MSOL_MINT,
                        output_mint=SOL_MINT,
                        amount=amount,
                        decision_sequence=decision_sequence,
                        slippage_bps=settings.MAX_SWAP_SLIPPAGE_BPS,
                    )
                    if sig:
                        await self.position_tracker.record_staking_withdraw(vault_pubkey, amount)
                        log.info("defi.withdraw.marinade.swap_ok", tx=sig, amount=amount)

                elif op_name == "withdraw_marginfi":
                    sig = await self.solana.execute_marginfi_withdraw(
                        vault_owner=vault_owner,
                        amount_lamports=amount,
                        decision_sequence=decision_sequence,
                    )
                    if sig:
                        await self.position_tracker.record_lending_withdraw(vault_pubkey, amount)
                        log.info("defi.withdraw.marginfi.ok", tx=sig, amount=amount)

            except Exception as e:
                log.error("defi.withdraw.failed", op=op_name, error=str(e))
                TX_ERRORS.labels(stage=f"withdraw_{op_name}").inc()

        # ── Phase 2: Execute DEPOSITS (allocate SOL) ────────────────────
        for op_name, amount in order.deposits:
            try:
                if op_name == "stake_marinade":
                    sig = await self.solana.execute_marinade_stake(
                        vault_owner=vault_owner,
                        amount_lamports=amount,
                        decision_sequence=decision_sequence,
                    )
                    if sig:
                        await self.position_tracker.record_staking_deposit(vault_pubkey, amount)
                        log.info("defi.deposit.marinade.ok", tx=sig, amount=amount)

                elif op_name == "deposit_marginfi":
                    sig = await self.solana.execute_marginfi_deposit(
                        vault_owner=vault_owner,
                        amount_lamports=amount,
                        decision_sequence=decision_sequence,
                    )
                    if sig:
                        await self.position_tracker.record_lending_deposit(vault_pubkey, amount)
                        log.info("defi.deposit.marginfi.ok", tx=sig, amount=amount)

                elif op_name == "swap_sol_to_usdc":
                    # Enter trading: SOL -> Token via Jupiter
                    from agent.core.protocols.jupiter import SOL_MINT
                    sig = await self.solana.execute_jupiter_swap(
                        vault_owner=vault_owner,
                        input_mint=SOL_MINT,
                        output_mint=target_mint,
                        amount=amount,
                        decision_sequence=decision_sequence,
                        slippage_bps=settings.MAX_SWAP_SLIPPAGE_BPS,
                    )
                    if sig:
                        await self.position_tracker.record_trading_entry(vault_pubkey, amount)
                        log.info("defi.deposit.jupiter.ok", tx=sig, amount=amount)

            except Exception as e:
                log.error("defi.deposit.failed", op=op_name, error=str(e))
                TX_ERRORS.labels(stage=f"deposit_{op_name}").inc()

        # Send Telegram Notification if operation succeeded or drift was large enough to warrant it
        # Try to use any tx sig available as the receipt, or the last one recorded
        last_tx = getattr(self, "_last_sig_for_bot", execute_sig if 'execute_sig' in locals() else "N/A")
        asyncio.create_task(broadcast_rebalance_notification(
            vault_owner=vault_owner,
            tx_sig=last_tx,
            staking_bps=staking_bps,
            lending_bps=lending_bps,
            trading_bps=trading_bps,
            reasoning=reasoning
        ))

        # Dispatch webhooks to external integrations (Slack, Discord, ERPs)
        from agent.core.webhook_dispatcher import dispatch_webhook
        asyncio.create_task(dispatch_webhook(
            vault_pubkey=vault_pubkey,
            event_type="rebalance",
            payload={
                "vault_owner": vault_owner,
                "staking_bps": staking_bps,
                "lending_bps": lending_bps,
                "trading_bps": trading_bps,
                "reasoning": reasoning[:500] if reasoning else None,
                "positions": self.position_tracker.get_summary(vault_pubkey),
            },
        ))

        log.info(
            "defi.rebalance.complete",
            vault_owner=vault_owner,
            positions=self.position_tracker.get_summary(vault_pubkey),
        )

    async def _try_auto_compound(self, vault_owner: str, vault: dict):
        """
        If the vault has auto_compound enabled and there's sufficient profit,
        call compound_yield on-chain. This deducts the performance fee to treasury
        and resets deposited_amount = current_value (profit becomes principal).
        """
        current_value = vault.get("current_value", 0)
        deposited = vault.get("deposited_amount", 0)
        profit = current_value - deposited

        # Skip if no meaningful profit (on-chain MIN_PROFIT_FOR_FEE = 100_000 lamports)
        if profit < 100_000:
            return

        # Re-fetch vault state to check auto_compound flag
        vault_state = await self.solana.get_vault_state(vault_owner)
        if not vault_state:
            return

        # Check auto_compound flag — if it's in the vault state dict
        # Note: This field comes from on-chain VaultState
        auto_compound_raw = vault_state.get("auto_compound", True)
        if not auto_compound_raw:
            log.info("auto_compound.disabled", vault_owner=vault_owner)
            return

        try:
            sig = await self.solana.compound_yield_tx(vault_owner)
            log.info(
                "auto_compound.success",
                vault_owner=vault_owner,
                profit=profit,
                tx=sig,
            )
        except Exception as e:
            # NoProfitToCompound or AutoCompoundDisabled are expected non-errors
            error_str = str(e)
            if "NoProfitToCompound" in error_str or "AutoCompoundDisabled" in error_str:
                log.info("auto_compound.skipped", reason=error_str[:80])
            else:
                raise

    async def _backfill_ml_target(self):
        """
        Compute actual return from the previous cycle and feed it to the ML model.
        Uses SOL price change between the two most recent *per-vault* decision logs
        as the observed yield proxy. Averages across all vaults so the model receives
        one representative signal per cycle.
        """
        async with AsyncSessionLocal() as session:
            # Get distinct vault pubkeys that have executed decisions
            vaults_result = await session.execute(
                select(distinct(DecisionLog.vault_pubkey))
                .where(DecisionLog.on_chain_executed == True)
            )
            vault_pubkeys = [r[0] for r in vaults_result.all()]

            if not vault_pubkeys:
                return

            returns = []
            for vpk in vault_pubkeys:
                result = await session.execute(
                    select(DecisionLog)
                    .where(
                        DecisionLog.vault_pubkey == vpk,
                        DecisionLog.on_chain_executed == True,
                    )
                    .order_by(desc(DecisionLog.created_at))
                    .limit(2)
                )
                rows = result.scalars().all()
                if len(rows) < 2:
                    continue

                latest = rows[0]
                previous = rows[1]
                prev_price = float(previous.sol_price_usd)
                if prev_price <= 0:
                    continue

                ret = ((float(latest.sol_price_usd) - prev_price) / prev_price) * 100.0
                returns.append(ret)

            if not returns:
                return

            actual_return = sum(returns) / len(returns)
            await asyncio.to_thread(predictor_instance.backfill_target, actual_return)
            log.info(
                "ml.backfill.done",
                vaults_sampled=len(returns),
                actual_return=round(actual_return, 4),
            )

    async def _snapshot_vault(self, vault: dict, snapshot_sol_price: float):
        try:
            async with AsyncSessionLocal() as session:
                snap = VaultSnapshot(
                    vault_pubkey=vault["pubkey"],
                    value_lamports=vault.get("current_value", 0),
                    deposited_lamports=vault.get("deposited_amount", 0),
                    pnl_lamports=vault.get("current_value", 0) - vault.get("deposited_amount", 0),
                    staking_bps=vault.get("staking_allocation_bps"),
                    lending_bps=vault.get("lending_allocation_bps"),
                    trading_bps=vault.get("trading_allocation_bps"),
                    safe_mode=vault.get("safe_mode", False),
                    circuit_broken=vault.get("is_circuit_broken", False),
                )
                session.add(snap)
                await session.commit()
        except Exception as e:
            log.warning("snapshot.failed", error=str(e))
