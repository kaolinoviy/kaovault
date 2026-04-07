# runs every 15 minutes
# fetch yields -> fetch vaults -> analyze -> submit decision -> execute -> log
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
from agent.core.ml_model_v2 import ProductionPredictor, get_predictor
from agent.core.nlp_sentiment import fetch_sentiment_features
from agent.core.solana_client import SolanaAgentClient, build_decision_hash
from agent.core.position_tracker import PositionTracker
from agent.core.yield_fetcher import YieldFetcher
from agent.core.cex_integration import CexArbitrageAnalyzer, FiatRampClient
from agent.core.rwa_integration import rwa_integration, RWAAsset, RealEstateProperty, EnergyContract
from agent.core.tradfi_integration import tradfi_integration, TradFiYield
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
        self.cex_analyzer = CexArbitrageAnalyzer()
        self.fiat_ramp = FiatRampClient()
        self.rwa = rwa_integration
        self.tradfi = tradfi_integration
        self.ml_predictor = get_predictor()
        self._running = False
        self._max_workers = max(1, int(settings.MAX_CONCURRENT_VAULTS))
        self._latest_yields = None
        self._latest_cex_data = None
        self._latest_rwa_data = None
        self._latest_tradfi_data = None
        self._latest_sentiment = None
        self._positions_loaded = False

    async def close(self):
        await self.analyzer.close()
        await self.solana.close()
        await self.yield_fetcher.close()
        await self.cex_analyzer.close()
        await self.fiat_ramp.close()

    async def run_cycle(self):
        """Single decision cycle across all active vaults."""

        cycle_start = time.time()
        log.info("agent.cycle.start", ts=cycle_start)

        if not self._positions_loaded:
            await self.position_tracker.load_from_db()
            self._positions_loaded = True

        try:
            await self._backfill_ml_target()
        except Exception as e:
            log.warning("ml.backfill.cycle_error", error=str(e))

        try:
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

            try:
                from decimal import Decimal
                defi_price = Decimal(str(self._latest_yields.sol_price_usd)) if self._latest_yields else Decimal("0")
                arb_opportunities = await self.cex_analyzer.find_arbitrage_opportunities(
                    defi_price=defi_price,
                    defi_source="jupiter",
                )
                
                self._latest_cex_data = {
                    "arbitrage_opportunities": arb_opportunities,
                    "timestamp": time.time(),
                }
                
                if arb_opportunities:
                    log.info(
                        "agent.cycle.cex_arbitrage",
                        opportunities_count=len(arb_opportunities),
                        best_spread=round(float(arb_opportunities[0].net_profit_pct), 4),
                    )
                    
                    if arb_opportunities[0].net_profit_pct > Decimal("0.5"):
                        log.warning(
                            "cex.arbitrage.high_profit",
                            spread=f"{arb_opportunities[0].net_profit_pct}%",
                            buy_exchange=arb_opportunities[0].buy_exchange,
                            sell_exchange=arb_opportunities[0].sell_exchange,
                        )
                else:
                    log.info("agent.cycle.cex_no_arbitrage")
                    
            except Exception as e:
                log.warning("agent.cycle.cex_failed", error=str(e))
                self._latest_cex_data = None

            if settings.ENABLE_RWA:
                try:
                    rwa_opportunities = await self.rwa.get_all_rwa_opportunities()
                    self._latest_rwa_data = rwa_opportunities
                    
                    total_rwa = sum(len(v) for v in rwa_opportunities.values())
                    log.info(
                        "agent.cycle.rwa_fetched",
                        total_opportunities=total_rwa,
                        treasuries=len(rwa_opportunities.get("treasuries", [])),
                        real_estate=len(rwa_opportunities.get("real_estate", [])),
                        energy=len(rwa_opportunities.get("energy", [])),
                    )
                except Exception as e:
                    log.warning("agent.cycle.rwa_failed", error=str(e))
                    self._latest_rwa_data = None

            if settings.ENABLE_TRADFI:
                try:
                    tradfi_yields = await self.tradfi.get_tradfi_yield_opportunities()
                    self._latest_tradfi_data = {
                        "yields": tradfi_yields,
                        "best_savings_apy": max(
                            (y.yield_apy for y in tradfi_yields if y.instrument == "savings"),
                            default=Decimal("0")
                        ),
                        "timestamp": time.time(),
                    }
                    log.info(
                        "agent.cycle.tradfi_fetched",
                        opportunities=len(tradfi_yields),
                        best_savings=str(self._latest_tradfi_data["best_savings_apy"]),
                    )
                except Exception as e:
                    log.warning("agent.cycle.tradfi_failed", error=str(e))
                    self._latest_tradfi_data = None

            try:
                sentiment_features = await fetch_sentiment_features()
                self._latest_sentiment = sentiment_features
                log.info(
                    "agent.cycle.sentiment_fetched",
                    twitter_sentiment=round(sentiment_features.get("twitter_sol_sentiment", 0), 2),
                    news_sentiment=round(sentiment_features.get("news_sentiment", 0), 2),
                    reddit_sentiment=round(sentiment_features.get("reddit_crypto_sentiment", 0), 2),
                    fear_greed_social=round(sentiment_features.get("fear_greed_social", 0), 1),
                )
            except Exception as e:
                log.warning("agent.cycle.sentiment_failed", error=str(e))
                self._latest_sentiment = None

            vaults = await self.solana.fetch_all_active_vaults()
            if not vaults:
                log.info("agent.cycle.no_vaults")
                ACTIVE_VAULTS.set(0)
                return

            ACTIVE_VAULTS.set(len(vaults))
            log.info("agent.cycle.vaults_found", count=len(vaults))

        # combine yields, sentiment, rwa, tradfi into single feature dict
            yields_dict = asdict(self._latest_yields) if self._latest_yields else {}
            sentiment_dict = self._latest_sentiment or {}
            
            rwa_features = {}
            if self._latest_rwa_data:
                treasuries = self._latest_rwa_data.get("treasuries", [])
                if treasuries:
                    rwa_features["ondo_treasury_yield"] = max(
                        (t.get("yield_apy", 0) for t in treasuries), default=0
                    )
                real_estate = self._latest_rwa_data.get("real_estate", [])
                if real_estate:
                    rwa_features["realt_avg_yield"] = sum(
                        p.get("rental_yield_apy", 0) for p in real_estate
                    ) / max(len(real_estate), 1)
            
            tradfi_features = {}
            if self._latest_tradfi_data and self._latest_tradfi_data.get("yields"):
                yields = self._latest_tradfi_data["yields"]
                savings_yields = [y.yield_apy for y in yields if y.instrument == "savings"]
                tradfi_features["tradfi_savings_yield"] = max(savings_yields, default=0) if savings_yields else 0
            
            ml_features = {
                **yields_dict,
                **sentiment_dict,
                **rwa_features,
                **tradfi_features,
                "cex_arbitrage_spread": max(
                    (opp.net_profit_pct for opp in self._latest_cex_data.get("arbitrage_opportunities", [])),
                    default=0,
                ) if self._latest_cex_data else 0,
            }

            profile_cache = {}
            distinct_profiles = set()
            for vault in vaults:
                profile_raw = vault.get("risk_profile", "RiskProfile.Balanced")
                profile = RISK_PROFILE_MAP.get(profile_raw, "balanced")
                distinct_profiles.add(profile)

            for profile in distinct_profiles:
                try:
                    prediction = self.ml_predictor.predict(ml_features)
                    from agent.core.market_analyzer import AllocationSignal, MarketSnapshot, MacroSignals
                    base_staking = 7000
                    base_lending = 2000
                    base_trading = 1000
                    
                    if prediction.confidence < 60:
                        base_staking = 9000
                        base_lending = 800
                        base_trading = 200
                        safe_mode = True
                    else:
                        staking_yield = prediction.staking_yield
                        lending_yield = prediction.lending_yield
                        trading_yield = prediction.trading_yield
                        total_yield = max(1, staking_yield + lending_yield + abs(trading_yield))
                        base_staking = int((staking_yield / total_yield) * 10000)
                        base_lending = int((lending_yield / total_yield) * 10000)
                        base_trading = 10000 - base_staking - base_lending
                        base_trading = max(0, min(5000, base_trading))
                        safe_mode = False
                    
                    if profile == "conservative":
                        staking_bps = min(9000, base_staking + 2000)
                        lending_bps = max(500, base_lending)
                        trading_bps = max(0, 10000 - staking_bps - lending_bps)
                    elif profile == "aggressive":
                        staking_bps = max(1000, base_staking - 3000)
                        lending_bps = base_lending
                        trading_bps = max(2000, min(7000, 10000 - staking_bps - lending_bps))
                    else:  # balanced
                        staking_bps = base_staking
                        lending_bps = base_lending
                        trading_bps = base_trading
                    
                    total = staking_bps + lending_bps + trading_bps
                    if total != 10000:
                        staking_bps += (10000 - total)
                    
                    signal = AllocationSignal(
                        staking_bps=staking_bps,
                        lending_bps=lending_bps,
                        trading_bps=trading_bps,
                        confidence=int(prediction.confidence),
                        volatility=min(100, int(100 - prediction.confidence)),
                        expected_return=prediction.staking_yield * 0.6 + prediction.lending_yield * 0.3,
                        sharpe_ratio=prediction.confidence / 100,
                        portfolio_std=prediction.staking_uncertainty,
                        safe_mode=safe_mode,
                        reasoning=f"ML ensemble prediction: staking={prediction.staking_yield:.2f}%, "
                                  f"lending={prediction.lending_yield:.2f}%, "
                                  f"trading={prediction.trading_yield:.2f}% "
                                  f"(confidence={prediction.confidence:.1f})",
                        target_mint="EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v",  # USDC default
                        snapshot_hash=prediction.model_version,
                    )
                    
                    # build snapshot for logging
                    snapshot = MarketSnapshot(
                        sol_price_usd=yields_dict.get("sol_price", 0),
                        sol_price_change_1h=0,
                        sol_price_change_24h=yields_dict.get("price_change_24h", 0),
                        sol_volume_24h_usd=yields_dict.get("volume_usd", 0),
                        btc_price_usd=0,
                        btc_price_change_24h=0,
                        realized_volatility_24h=yields_dict.get("volatility", 60),
                        fear_greed_proxy=sentiment_dict.get("fear_greed_social", 50),
                        timestamp=int(time.time()),
                        macro=MacroSignals(
                            fed_funds_rate=yields_dict.get("fed_funds_rate", 5.0),
                            dxy_index=yields_dict.get("dxy_index", 100),
                            sol_dominance_pct=yields_dict.get("sol_dominance_pct", 3),
                        ),
                    )
                    
                    profile_cache[profile] = (snapshot, signal)
                    
                    log.info(
                        "ml_prediction",
                        profile=profile,
                        allocation=f"{signal.staking_bps}/{signal.lending_bps}/{signal.trading_bps}",
                        confidence=prediction.confidence,
                        uncertainty=f"{prediction.staking_uncertainty:.2f}",
                    )
                    
                except Exception as e:
                    log.error("ml_prediction.failed", profile=profile, error=str(e))
                    try:
                        snapshot, signal = await self.analyzer.analyse(
                            risk_profile=profile,
                            protocol_yields=yields_dict,
                        )
                        profile_cache[profile] = (snapshot, signal)
                    except Exception as e2:
                        log.error("fallback_analyzer.failed", profile=profile, error=str(e2))

            if not profile_cache:
                log.error("agent.cycle.no_analysis", reason="all profiles failed")
                return

            import random
            jitter = random.uniform(2.0, 15.0)
            log.info("agent.cycle.jitter", delay=round(jitter, 2))
            await asyncio.sleep(jitter)

            queue = asyncio.Queue()
            for vault in vaults:
                queue.put_nowait(vault)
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
        vault_index = vault.get("vault_index", 0)

        pending_result = await self.solana.try_execute_pending_decision(vault_owner, vault_index=vault_index)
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

        if profile not in profile_cache:
            yields_dict = asdict(self._latest_yields) if self._latest_yields else None
            snapshot, signal = await self.analyzer.analyse(risk_profile=profile, protocol_yields=yields_dict)
            profile_cache[profile] = (snapshot, signal)
        else:
            snapshot, signal = profile_cache[profile]

        sequence = await self.solana.get_current_total_decisions(
            vault_owner=vault_owner,
            fallback=int(vault.get("total_decisions", 0)),
            vault_index=vault_index,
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
        
        from agent.core.ipfs_pinner import pin_audit_log
        log_payload = {
            "version": "1.0",
            "timestamp": ts,
            "vault": vault_pubkey,
            "sequence": sequence,
            "inputs": {
                "sol_price_usd": snapshot.sol_price_usd,
                "volatility": snapshot.realized_volatility_24h,
                "momentum": snapshot.fear_greed_proxy,
                "macro": asdict(snapshot.macro),
            },
            "signal": asdict(signal),
            "decision_hash": hash_hex
        }
        ipfs_cid = await pin_audit_log(log_payload)

        log.info(
            "vault.decision",
            vault=vault_pubkey,
            seq=sequence,
            alloc=f"{signal.staking_bps}/{signal.lending_bps}/{signal.trading_bps}",
            confidence=signal.confidence,
            safe_mode=signal.safe_mode,
            hash=hash_hex[:16] + "...",
        )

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

        # submit decision on-chain with retry
        submit_sig = None
        for attempt in range(3):
            try:
                submit_sig = await self.solana.submit_decision_tx(
                    vault_owner=vault_owner,
                    decision_hash=decision_hash,
                    ipfs_cid=ipfs_cid,
                    vault_index=vault_index,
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

        execute_sig = None
        is_timelocked = signal.trading_bps >= 5000
        
        if submit_sig:
            try:
                await self.solana.wait_for_confirmation(submit_sig)
            except Exception as e:
                log.warning("submit.confirm.timeout", vault=vault_pubkey, error=str(e))

            if is_timelocked:
                log.info("decision.timelocked.awaiting_unlock", vault=vault_pubkey, seq=sequence)
                from agent.bot import broadcast_timelock_alert
                asyncio.create_task(broadcast_timelock_alert(
                    vault_owner=vault_owner,
                    sequence=sequence,
                    trading_bps=signal.trading_bps,
                    reasoning=signal.reasoning or "High risk trading allocation. Please review.",
                ))
            else:
                for attempt in range(3):
                    try:
                        execute_sig = await self.solana.execute_allocation_tx(
                            vault_owner=vault_owner,
                            sequence=sequence,
                            vault_index=vault_index,
                        )
                        break
                    except Exception as e:
                        log.error("execute.failed", vault=vault_pubkey, attempt=attempt + 1, error=str(e))
                        TX_ERRORS.labels(stage="execute").inc()
                        if attempt < 2:
                            await asyncio.sleep(2 ** attempt)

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

        if execute_sig:
            try:
                await self._try_auto_compound(vault_owner, vault, vault_index=vault_index)
            except Exception as e:
                log.warning("auto_compound.failed", vault=vault_pubkey, error=str(e))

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
                    vault_index=vault_index,
                )
            except Exception as e:
                log.error("defi.execution.failed", vault=vault_pubkey, error=str(e))
                TX_ERRORS.labels(stage="defi_cpi").inc()

        try:
            refreshed = await self.solana.get_vault_state(vault_owner, vault_index=vault_index)
            if refreshed and refreshed.get("is_circuit_broken") and not vault.get("is_circuit_broken"):
                drawdown_pct = 0.0
                peak = refreshed.get("peak_value", 0)
                current = refreshed.get("current_value", 0)
                if peak > 0:
                    drawdown_pct = (peak - current) / peak * 100

                log.warning(
                    "circuit_breaker.detected",
                    vault=vault_pubkey,
                    drawdown_pct=round(drawdown_pct, 2),
                )

                from agent.bot import broadcast_circuit_breaker_alert
                asyncio.create_task(broadcast_circuit_breaker_alert(vault_owner, drawdown_pct))

                from agent.core.webhook_dispatcher import dispatch_webhook
                asyncio.create_task(dispatch_webhook(
                    vault_pubkey=vault_pubkey,
                    event_type="circuit_breaker",
                    payload={
                        "vault_owner": vault_owner,
                        "drawdown_pct": round(drawdown_pct, 2),
                        "peak_value": peak,
                        "current_value": current,
                    },
                ))

                vault = refreshed
        except Exception as e:
            log.warning("circuit_breaker.check.failed", error=str(e))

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
        vault_index: int = 0,
    ):
        vault_pubkey = vault.get("pubkey", "")
        current_value = vault.get("current_value", 0)
        if current_value < settings.MIN_TRADE_LAMPORTS:
            log.info("defi.skip.low_balance", value=current_value)
            return

        raw_sequence = self.solana.get_latest_decision_sequence(vault)
        decision_sequence = max(0, raw_sequence - 1)
        if raw_sequence <= 0:
            log.warning("defi.skip.no_decisions", vault=vault_pubkey[:16])
            return

        self.position_tracker.init_position(vault_pubkey, vault_owner, current_value)

        try:
            from agent.core.protocols.marinade import MSOL_MINT
            from agent.core.protocols.jupiter import USDC_MINT
            from solders.pubkey import Pubkey
            
            vpda = Pubkey.from_string(vault_pubkey)
            real_sol = await self.solana.get_vault_pda_balance(vault_owner, vault_index=vault_index)
            real_msol = await self.solana.get_token_balance(vpda, Pubkey.from_string(MSOL_MINT))
            real_usdc = 0
            from agent.core.market_analyzer import MarketAnalyzer
            for symbol, mint_str in MarketAnalyzer.AVAILABLE_TRADING_MINTS.items():
                bal = await self.solana.get_token_balance(vpda, Pubkey.from_string(mint_str))
                if bal > real_usdc:
                    real_usdc = bal
            
            
            msol_exchange_rate = 1.0
            if self._latest_yields and hasattr(self._latest_yields, 'marinade_msol_price') and self._latest_yields.marinade_msol_price > 0:
                msol_exchange_rate = self._latest_yields.marinade_msol_price
            else:
                try:
                    fresh_yields = await self.yield_fetcher.fetch_all_yields()
                    if fresh_yields.marinade_msol_price > 0:
                        msol_exchange_rate = fresh_yields.marinade_msol_price
                except Exception:
                    msol_exchange_rate = 1.0  # Safe fallback: 1 mSOL >= 1 SOL
            msol_sol_estimated = int(real_msol * msol_exchange_rate)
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

        # calculate rebalance orders (delta-based)
        order = self.position_tracker.calculate_rebalance(
            vault_pubkey=vault_pubkey,
            total_value=current_value,
            target_staking_bps=staking_bps,
            target_lending_bps=lending_bps,
            target_trading_bps=trading_bps,
            min_trade_lamports=settings.MIN_TRADE_LAMPORTS,
            threshold_bps=settings.REBALANCE_THRESHOLD_BPS,
        )

        # choose best lending protocol dynamically based on live yields
        if self._latest_yields:
            best_lend_proto, best_lend_apy = self.yield_fetcher.get_best_lending_rate(self._latest_yields)
            order.lending_protocol = best_lend_proto
            log.info("defi.lending_protocol_selected", protocol=best_lend_proto, apy=best_lend_apy)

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

        # phase 1: execute withdrawals first (free up sol)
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
                        vault_index=vault_index,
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
                        vault_index=vault_index,
                    )
                    if sig:
                        await self.position_tracker.record_staking_withdraw(vault_pubkey, amount)
                        log.info("defi.withdraw.marinade.swap_ok", tx=sig, amount=amount)

                elif op_name == "withdraw_marginfi":
                    sig = await self.solana.execute_marginfi_withdraw(
                        vault_owner=vault_owner,
                        amount_lamports=amount,
                        decision_sequence=decision_sequence,
                        vault_index=vault_index,
                    )
                    if sig:
                        await self.position_tracker.record_lending_withdraw(vault_pubkey, amount)
                        log.info("defi.withdraw.marginfi.ok", tx=sig, amount=amount)

                elif op_name == "withdraw_kamino":
                    sig = await self.solana.execute_kamino_withdraw(
                        vault_owner=vault_owner,
                        amount_lamports=amount,
                        decision_sequence=decision_sequence,
                        vault_index=vault_index,
                    )
                    if sig:
                        await self.position_tracker.record_lending_withdraw(vault_pubkey, amount)
                        log.info("defi.withdraw.kamino.ok", tx=sig, amount=amount)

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
                        vault_index=vault_index,
                    )
                    if sig:
                        await self.position_tracker.record_staking_deposit(vault_pubkey, amount)
                        log.info("defi.deposit.marinade.ok", tx=sig, amount=amount)

                elif op_name == "deposit_marginfi":
                    sig = await self.solana.execute_marginfi_deposit(
                        vault_owner=vault_owner,
                        amount_lamports=amount,
                        decision_sequence=decision_sequence,
                        vault_index=vault_index,
                    )
                    if sig:
                        await self.position_tracker.record_lending_deposit(vault_pubkey, amount)
                        log.info("defi.deposit.marginfi.ok", tx=sig, amount=amount)

                elif op_name == "deposit_kamino":
                    sig = await self.solana.execute_kamino_deposit(
                        vault_owner=vault_owner,
                        amount_lamports=amount,
                        decision_sequence=decision_sequence,
                        vault_index=vault_index,
                    )
                    if sig:
                        await self.position_tracker.record_lending_deposit(vault_pubkey, amount)
                        log.info("defi.deposit.kamino.ok", tx=sig, amount=amount)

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
                        vault_index=vault_index,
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

    async def _try_auto_compound(self, vault_owner: str, vault: dict, vault_index: int = 0):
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
        vault_state = await self.solana.get_vault_state(vault_owner, vault_index=vault_index)
        if not vault_state:
            return

        # Check auto_compound flag — if it's in the vault state dict
        # this field comes from on-chain VaultState
        auto_compound_raw = vault_state.get("auto_compound", True)
        if not auto_compound_raw:
            log.info("auto_compound.disabled", vault_owner=vault_owner)
            return

        try:
            sig = await self.solana.compound_yield_tx(vault_owner, vault_index=vault_index)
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
        Compute actual vault yield from the previous cycle and feed it to the ML model.
        Uses on-chain vault value change (current_value delta between snapshots) rather
        than SOL/USD price change, because vault returns come from staking APY + lending
        APY + trading P&L — not from SOL price movement.
        Averages across all vaults so the model receives one representative signal per cycle.
        """
        async with AsyncSessionLocal() as session:
            # Get distinct vault pubkeys that have recent snapshots
            vaults_result = await session.execute(
                select(distinct(VaultSnapshot.vault_pubkey))
            )
            vault_pubkeys = [r[0] for r in vaults_result.all()]

            if not vault_pubkeys:
                return

            returns = []
            for vpk in vault_pubkeys:
                result = await session.execute(
                    select(VaultSnapshot)
                    .where(VaultSnapshot.vault_pubkey == vpk)
                    .order_by(desc(VaultSnapshot.recorded_at))
                    .limit(2)
                )
                rows = result.scalars().all()
                if len(rows) < 2:
                    continue

                latest_snap = rows[0]
                previous_snap = rows[1]

                prev_value = previous_snap.value_lamports
                curr_value = latest_snap.value_lamports

                # Skip if previous value is zero or if a deposit/withdrawal occurred
                # (detect large jumps that are not organic yield)
                if prev_value <= 0:
                    continue

                prev_deposited = previous_snap.deposited_lamports or prev_value
                curr_deposited = latest_snap.deposited_lamports or curr_value

                # If deposited_amount changed, a deposit or withdrawal happened —
                # adjust value change to exclude the deposit/withdrawal delta
                deposit_delta = curr_deposited - prev_deposited
                organic_change = (curr_value - prev_value) - deposit_delta

                # Convert to percentage return
                ret = (organic_change / prev_value) * 100.0

                # Clamp to reasonable range to filter outliers (±10% per cycle max)
                ret = max(-10.0, min(10.0, ret))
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
