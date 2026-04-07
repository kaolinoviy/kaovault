# fastapi rest api, scheduler, watchdog
import asyncio
import hmac
import logging
import re
import time
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone

import structlog
import uvicorn
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from fastapi import FastAPI, HTTPException, Depends, Query, Security, Header, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import PlainTextResponse
from sqlalchemy import select, desc, delete, func, text
from sqlalchemy.ext.asyncio import AsyncSession
from prometheus_client import generate_latest, CONTENT_TYPE_LATEST
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.util import get_remote_address
from slowapi.errors import RateLimitExceeded

from agent.config import settings
from agent.core.agent_loop import AgentLoop
from agent.db.engine import init_db, get_session, AsyncSessionLocal
from agent.db.models import DecisionLog, VaultSnapshot
from agent.metrics import DECISIONS_TOTAL, CYCLE_DURATION, ACTIVE_VAULTS, TX_ERRORS

# Structured logging setup
structlog.configure(
    processors=[
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.processors.add_log_level,
        structlog.processors.JSONRenderer(),
    ]
)

log = structlog.get_logger()

limiter = Limiter(key_func=get_remote_address, default_limits=["60/minute"])

# Shared state between different parts of the application
agent_loop: AgentLoop = None
scheduler: AsyncIOScheduler = None
_cycle_lock = asyncio.Lock()

# Watchdog state to monitor the agent's health
_watchdog_state = {
    "last_cycle_start": None,     # timestamp of last cycle start
    "last_cycle_end": None,       # timestamp of last cycle end
    "last_cycle_status": None,    # success | error | skipped
    "consecutive_failures": 0,    # count of consecutive failures
    "total_cycles": 0,            # lifetime cycle count
    "total_errors": 0,            # lifetime error count
    "started_at": time.time(),    # agent startup timestamp
}
_WATCHDOG_MAX_FAILURES = 5        # restart after this many consecutive failures
_WATCHDOG_STALE_THRESHOLD = 1800  # 30 min without a cycle = stale

# Base58 character set for pubkey validation
_BASE58_RE = re.compile(r"^[1-9A-HJ-NP-Za-km-z]{32,44}$")


def _is_valid_pubkey(s: str) -> bool:
    return bool(_BASE58_RE.match(s))


async def _run_cycle_with_locks():
    """run one agent cycle, holding both local lock and pg advisory lock"""
    if agent_loop is None:
        return "not_initialized"
    if _cycle_lock.locked():
        log.warning("agent.cycle.skipped", reason="local_lock_held")
        _watchdog_state["last_cycle_status"] = "skipped"
        return "already_running"

    _watchdog_state["last_cycle_start"] = time.time()
    _watchdog_state["total_cycles"] += 1

    async with _cycle_lock:
        async with AsyncSessionLocal() as session:
            acquired = False
            try:
                result = await session.execute(text("SELECT pg_try_advisory_lock(10101)"))
                acquired = bool(result.scalar())
                if not acquired:
                    log.warning("agent.cycle.skipped", reason="db_lock_held_by_other_worker")
                    _watchdog_state["last_cycle_status"] = "skipped"
                    return "already_running"

                await agent_loop.run_cycle()
                _watchdog_state["last_cycle_end"] = time.time()
                _watchdog_state["last_cycle_status"] = "success"
                _watchdog_state["consecutive_failures"] = 0
                return "triggered"
            except Exception as e:
                _watchdog_state["last_cycle_end"] = time.time()
                _watchdog_state["last_cycle_status"] = "error"
                _watchdog_state["consecutive_failures"] += 1
                _watchdog_state["total_errors"] += 1
                log.error("agent.cycle.watchdog_error", error=str(e),
                          consecutive_failures=_watchdog_state["consecutive_failures"])
                raise
            finally:
                if acquired:
                    await session.execute(text("SELECT pg_unlock_advisory_lock(10101)"))
                await session.commit()


async def _watchdog_check():
    global agent_loop

    now = time.time()
    last_end = _watchdog_state.get("last_cycle_end")
    consecutive = _watchdog_state.get("consecutive_failures", 0)

    if last_end and (now - last_end) > _WATCHDOG_STALE_THRESHOLD:
        log.error(
            "watchdog.agent_stale",
            last_cycle_ago_sec=round(now - last_end),
            threshold=_WATCHDOG_STALE_THRESHOLD,
        )
        try:
            old_loop = agent_loop
            agent_loop = AgentLoop()
            if old_loop:
                await old_loop.close()
            _watchdog_state["consecutive_failures"] = 0
            log.info("watchdog.agent_restarted")
        except Exception as e:
            log.error("watchdog.restart_failed", error=str(e))

    elif consecutive >= _WATCHDOG_MAX_FAILURES:
        log.error(
            "watchdog.too_many_failures",
            consecutive=consecutive,
            max=_WATCHDOG_MAX_FAILURES,
        )
        try:
            old_loop = agent_loop
            agent_loop = AgentLoop()
            if old_loop:
                await old_loop.close()
            _watchdog_state["consecutive_failures"] = 0
            log.info("watchdog.agent_restarted_after_failures")
        except Exception as e:
            log.error("watchdog.restart_failed", error=str(e))


async def _cleanup_old_snapshots():
    snapshot_cutoff = datetime.now(timezone.utc) - timedelta(days=30)
    decision_cutoff = datetime.now(timezone.utc) - timedelta(days=settings.DECISION_LOG_RETENTION_DAYS)
    batch_size = 5000
    total_snapshot_deleted = 0
    total_decision_deleted = 0
    try:
        async with AsyncSessionLocal() as session:
            # batched delete - subquery pattern is slow on pg for large tables
            while True:
                result = await session.execute(
                    text(
                        "DELETE FROM vault_snapshot WHERE id = ANY("
                        "  ARRAY(SELECT id FROM vault_snapshot WHERE recorded_at < :cutoff LIMIT :batch)"
                        ")"
                    ),
                    {"cutoff": snapshot_cutoff, "batch": batch_size},
                )
                await session.commit()
                if result.rowcount == 0:
                    break
                total_snapshot_deleted += result.rowcount

            while True:
                result = await session.execute(
                    text(
                        "DELETE FROM decision_log WHERE id = ANY("
                        "  ARRAY(SELECT id FROM decision_log WHERE created_at < :cutoff LIMIT :batch)"
                        ")"
                    ),
                    {"cutoff": decision_cutoff, "batch": batch_size},
                )
                await session.commit()
                if result.rowcount == 0:
                    break
                total_decision_deleted += result.rowcount

            log.info(
                "db.cleanup.done",
                deleted_snapshots=total_snapshot_deleted,
                deleted_decisions=total_decision_deleted,
            )
    except Exception as e:
        log.error("db.cleanup.failed", error=str(e))


async def _send_daily_summaries():
    try:
        from agent.bot import broadcast_daily_summary
        from agent.core.solana_client import SolanaAgentClient
        from agent.core.apy_engine import calculate_apy
        from agent.db.models import VaultSnapshot, TelegramLink

        async with AsyncSessionLocal() as session:
            result = await session.execute(
                select(TelegramLink.wallet_pubkey).distinct()
            )
            wallets = [r[0] for r in result.fetchall()]

        if not wallets:
            return

        client = SolanaAgentClient()
        for wallet in wallets:
            try:
                vault = await client.get_vault_state(wallet)
                if not vault:
                    continue

                async with AsyncSessionLocal() as session:
                    snap_result = await session.execute(
                        select(VaultSnapshot)
                        .where(VaultSnapshot.vault_pubkey == vault["pubkey"])
                        .order_by(VaultSnapshot.recorded_at.asc())
                        .limit(500)
                    )
                    snaps = [
                        {"value_lamports": s.value_lamports, "recorded_at": str(s.recorded_at)}
                        for s in snap_result.scalars().all()
                    ]

                apy = calculate_apy(
                    snaps,
                    vault["deposited_amount"],
                    vault["current_value"],
                )
                value_sol = vault["current_value"] / 1e9
                await broadcast_daily_summary(wallet, apy, value_sol)

                from agent.core.webhook_dispatcher import dispatch_webhook
                await dispatch_webhook(
                    vault_pubkey=vault["pubkey"],
                    event_type="daily_summary",
                    payload={
                        "vault_owner": wallet,
                        "value_sol": value_sol,
                        "apy_7d": apy.get("apy_7d", 0),
                        "apy_30d": apy.get("apy_30d", 0),
                        "apy_all_time": apy.get("apy_all_time", 0),
                        "total_return_pct": apy.get("total_return_pct", 0),
                    },
                )

            except Exception as e:
                log.warning("daily_summary.vault_failed", wallet=wallet[:16], error=str(e))

        await client.close()
        log.info("daily_summary.complete", wallets=len(wallets))
    except Exception as e:
        log.error("daily_summary.failed", error=str(e))


@asynccontextmanager
async def lifespan(app: FastAPI):
    global agent_loop, scheduler
    settings.validate_required()
    await init_db()

    agent_loop = AgentLoop()

    async def _scheduled_cycle():
        await _run_cycle_with_locks()

    scheduler = AsyncIOScheduler()
    scheduler.add_job(
        _scheduled_cycle,
        "interval",
        seconds=settings.DECISION_INTERVAL_SECONDS,
        id="agent_cycle",
        max_instances=1,
        coalesce=True,
    )
    scheduler.add_job(
        _cleanup_old_snapshots,
        "interval",
        hours=24,
        id="db_cleanup",
        max_instances=1,
    )
    scheduler.add_job(
        _send_daily_summaries,
        "cron",
        hour=9,
        minute=0,
        id="daily_summary",
        max_instances=1,
    )
    scheduler.add_job(
        _watchdog_check,
        "interval",
        minutes=5,
        id="agent_watchdog",
        max_instances=1,
    )
    scheduler.start()
    log.info("agent.started", interval=settings.DECISION_INTERVAL_SECONDS)

    from agent.bot import start_bot as start_tg_bot
    asyncio.create_task(start_tg_bot())

    yield

    if scheduler:
        scheduler.shutdown()
    if agent_loop:
        await agent_loop.close()


app = FastAPI(
    title="KaoVault AI Agent API",
    version="1.0.0",
    description="""
**KaoVault** — AI-powered autonomous DeFi vault management on Solana.

## Overview
This API provides:
- **Vault Management**: Create, monitor, and manage DeFi vaults
- **AI Decisions**: View real-time AI decision history with market analysis
- **Activity Feed**: Unified timeline of all vault events (deposits, withdrawals, rebalances)
- **Benchmarks**: Live yield comparison from Marinade, marginfi, Kamino, Jupiter
- **Webhooks**: Register HTTPS endpoints for real-time event notifications
- **CSV Export**: Download activity history for tax/accounting

## Authentication
All endpoints (except `/health`) require an API key via `x-api-key` header.

## Integration Guide
1. Register a webhook: `POST /webhooks?vault_pubkey=...&url=https://your.server/webhook`
2. Monitor activity: `GET /vault/{pubkey}/activity`
3. Export reports: `GET /vault/{pubkey}/activity/csv`
4. Compare yields: `GET /benchmarks`
    """,
    lifespan=lifespan,
    openapi_tags=[
        {"name": "Protocol", "description": "Global protocol statistics and health"},
        {"name": "Vault", "description": "Vault state, APY, and management"},
        {"name": "Activity", "description": "Activity feed, decision history, and CSV export"},
        {"name": "Market Data", "description": "Live benchmarks and yield data from DeFi protocols"},
        {"name": "Webhooks", "description": "Webhook subscriptions for external system integration"},
    ],
    contact={"name": "KaoVault", "url": "https://kaovault.com"},
)

# Rate limiter exception handler
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

# CORS — restricted to configured origins
_allowed_origins = [o.strip() for o in settings.CORS_ORIGINS.split(",") if o.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=_allowed_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type", "x-api-key", "Authorization"],
)


# ─── Auth dependency ──────────────────────────────────────────────────────────
async def verify_api_key(x_api_key: str = Header(default=None)):
    """Verify API key for protected endpoints (timing-safe comparison)."""
    if not settings.API_SECRET_KEY or settings.API_SECRET_KEY == "change-this-in-production":
        raise HTTPException(500, "API_SECRET_KEY not configured on server")
    if not x_api_key or not hmac.compare_digest(x_api_key, settings.API_SECRET_KEY):
        raise HTTPException(401, "Invalid or missing API key")
    return True



# ─── Endpoints ────────────────────────────────────────────────────────────────

@app.get("/health")
async def health(request: Request):
    """detailed health check — verifies db, rpc, agent status, and watchdog state."""
    now = time.time()
    checks = {
        "status": "ok",
        "program_id": settings.PROGRAM_ID,
        "network": settings.SOLANA_NETWORK,
        "enable_real_cpi": settings.ENABLE_REAL_CPI,
        "db": "unknown",
        "rpc": "unknown",
        "agent": "unknown",
        "watchdog": {
            "last_cycle_status": _watchdog_state["last_cycle_status"],
            "last_cycle_ago_sec": round(now - _watchdog_state["last_cycle_end"]) if _watchdog_state["last_cycle_end"] else None,
            "consecutive_failures": _watchdog_state["consecutive_failures"],
            "total_cycles": _watchdog_state["total_cycles"],
            "total_errors": _watchdog_state["total_errors"],
            "uptime_sec": round(now - _watchdog_state["started_at"]),
        },
    }

    # DB check
    try:
        async with AsyncSessionLocal() as session:
            await session.execute(text("SELECT 1"))
        checks["db"] = "ok"
    except Exception as e:
        checks["db"] = f"error: {str(e)[:80]}"
        checks["status"] = "degraded"

    # RPC check
    if agent_loop and agent_loop.solana and agent_loop.solana._client:
        try:
            resp = await agent_loop.solana._client.get_slot()
            checks["rpc"] = f"ok (slot: {resp.value})"
        except Exception as e:
            checks["rpc"] = f"error: {str(e)[:80]}"
            checks["status"] = "degraded"

    # Agent check with watchdog awareness
    if agent_loop is None:
        checks["agent"] = "not_initialized"
        checks["status"] = "degraded"
    elif _watchdog_state["consecutive_failures"] >= _WATCHDOG_MAX_FAILURES:
        checks["agent"] = "unhealthy"
        checks["status"] = "degraded"
    elif _watchdog_state["last_cycle_end"] and (now - _watchdog_state["last_cycle_end"]) > _WATCHDOG_STALE_THRESHOLD:
        checks["agent"] = "stale"
        checks["status"] = "degraded"
    else:
        checks["agent"] = "running"

    return checks


@app.get("/metrics")
async def metrics(_auth: bool = Depends(verify_api_key)):
    """Prometheus metrics endpoint. Requires API key."""
    return PlainTextResponse(generate_latest(), media_type=CONTENT_TYPE_LATEST)


@app.post("/agent/trigger")
async def trigger_cycle(_auth: bool = Depends(verify_api_key)):
    """Manually trigger a decision cycle. Requires API key.
    Uses a lock to prevent overlapping with a scheduled cycle."""
    if agent_loop is None:
        raise HTTPException(503, "Agent not initialised")
    if _cycle_lock.locked():
        return {"status": "already_running"}

    asyncio.create_task(_run_cycle_with_locks())
    return {"status": "triggered"}


@app.get("/vaults/{owner_pubkey}")
async def get_all_vaults(owner_pubkey: str, _auth: bool = Depends(verify_api_key)):
    """Fetch all vaults (up to 3) for a given owner. Returns a list."""
    if agent_loop is None:
        raise HTTPException(503, "Agent not initialised")
    if not _is_valid_pubkey(owner_pubkey):
        raise HTTPException(400, "Invalid public key format")
    vaults = await agent_loop.solana.get_all_vaults_for_owner(owner_pubkey)
    return {"vaults": vaults}


@app.get("/vault/{owner_pubkey}")
async def get_vault(owner_pubkey: str, vault_index: int = 0, _auth: bool = Depends(verify_api_key)):
    if agent_loop is None:
        raise HTTPException(503, "Agent not initialised")
    if not _is_valid_pubkey(owner_pubkey):
        raise HTTPException(400, "Invalid public key format")
    vault = await agent_loop.solana.get_vault_state(owner_pubkey, vault_index=vault_index)
    if not vault:
        raise HTTPException(404, "Vault not found")

    # Enrich with APY data
    from agent.core.apy_engine import calculate_apy, add_usd_values
    async with AsyncSessionLocal() as session:
        result = await session.execute(
            select(VaultSnapshot)
            .where(VaultSnapshot.vault_pubkey == vault["pubkey"])
            .order_by(VaultSnapshot.recorded_at.asc())
            .limit(500)
        )
        snaps = [
            {"value_lamports": s.value_lamports, "recorded_at": str(s.recorded_at)}
            for s in result.scalars().all()
        ]

    apy = calculate_apy(
        snaps,
        vault["deposited_amount"],
        vault["current_value"],
    )
    vault["apy"] = apy

    # Add USD values if we have a recent SOL price
    try:
        from agent.core.market_analyzer import MarketAnalyzer
        analyzer = MarketAnalyzer()
        pyth = await analyzer.fetch_sol_price_pyth()
        sol_price = pyth["price"]
        vault = add_usd_values(vault, sol_price)
        await analyzer.close()
    except Exception:
        pass  # USD values optional

    return vault


@app.get("/vault/{vault_pubkey}/apy")
async def get_vault_apy(
    vault_pubkey: str,
    session: AsyncSession = Depends(get_session),
    _auth: bool = Depends(verify_api_key),
):
    """Dedicated APY endpoint with detailed metrics."""
    if not _is_valid_pubkey(vault_pubkey):
        raise HTTPException(400, "Invalid public key format")

    from agent.core.apy_engine import calculate_apy

    result = await session.execute(
        select(VaultSnapshot)
        .where(VaultSnapshot.vault_pubkey == vault_pubkey)
        .order_by(VaultSnapshot.recorded_at.asc())
        .limit(500)
    )
    snaps = [
        {"value_lamports": s.value_lamports, "recorded_at": str(s.recorded_at)}
        for s in result.scalars().all()
    ]

    if not snaps:
        return {"apy_7d": 0, "apy_30d": 0, "apy_all_time": 0, "total_return_pct": 0, "daily_return_7d": 0}

    # Get deposited and current value from latest snapshot
    latest = snaps[-1]
    deposited = latest.get("deposited_lamports", latest.get("value_lamports", 0))
    current = latest.get("value_lamports", 0)

    return calculate_apy(snaps, deposited, current)


@app.get("/vault/{vault_pubkey}/decisions")
async def get_decisions(
    vault_pubkey: str,
    limit: int = Query(default=20, le=100),
    offset: int = Query(default=0, ge=0),
    session: AsyncSession = Depends(get_session),
    _auth: bool = Depends(verify_api_key),
):
    if not _is_valid_pubkey(vault_pubkey):
        raise HTTPException(400, "Invalid public key format")
    result = await session.execute(
        select(DecisionLog)
        .where(DecisionLog.vault_pubkey == vault_pubkey)
        .order_by(desc(DecisionLog.created_at))
        .limit(limit)
        .offset(offset)
    )
    rows = result.scalars().all()
    return [
        {
            "id": r.id,
            "sequence": r.sequence,
            "decision_hash": r.decision_hash,
            "staking_bps": r.staking_bps,
            "lending_bps": r.lending_bps,
            "trading_bps": r.trading_bps,
            "confidence_score": r.confidence_score,
            "market_volatility": r.market_volatility,
            "sol_price_usd": float(r.sol_price_usd),
            "expected_return": r.expected_return,
            "sharpe_ratio": r.sharpe_ratio,
            "on_chain_submitted": r.on_chain_submitted,
            "on_chain_executed": r.on_chain_executed,
            "safe_mode_triggered": r.safe_mode_triggered,
            "submit_tx_sig": r.submit_tx_sig,
            "execute_tx_sig": r.execute_tx_sig,
            "market_snapshot": r.market_snapshot,
            "created_at": r.created_at.isoformat() if r.created_at else None,
            "executed_at": r.executed_at.isoformat() if r.executed_at else None,
        }
        for r in rows
    ]


@app.get("/vault/{vault_pubkey}/snapshots")
async def get_snapshots(
    vault_pubkey: str,
    limit: int = Query(default=48, le=500),
    session: AsyncSession = Depends(get_session),
    _auth: bool = Depends(verify_api_key),
):
    if not _is_valid_pubkey(vault_pubkey):
        raise HTTPException(400, "Invalid public key format")
    result = await session.execute(
        select(VaultSnapshot)
        .where(VaultSnapshot.vault_pubkey == vault_pubkey)
        .order_by(desc(VaultSnapshot.recorded_at))
        .limit(limit)
    )
    rows = result.scalars().all()
    return [
        {
            "value_lamports": r.value_lamports,
            "deposited_lamports": r.deposited_lamports,
            "pnl_lamports": r.pnl_lamports,
            "recorded_at": r.recorded_at.isoformat() if r.recorded_at else None,
        }
        for r in rows
    ]


@app.get("/stats", tags=["Protocol"])
async def global_stats(session: AsyncSession = Depends(get_session), _auth: bool = Depends(verify_api_key)):
    """Global protocol statistics across all vaults."""
    total = await session.execute(select(func.count(DecisionLog.id)))
    executed = await session.execute(
        select(func.count(DecisionLog.id)).where(DecisionLog.on_chain_executed == True)
    )
    safe_mode = await session.execute(
        select(func.count(DecisionLog.id)).where(DecisionLog.safe_mode_triggered == True)
    )
    return {
        "total_decisions": total.scalar(),
        "on_chain_executed": executed.scalar(),
        "safe_mode_triggered": safe_mode.scalar(),
        "program_id": settings.PROGRAM_ID,
        "network": settings.SOLANA_NETWORK,
        "enable_real_cpi": settings.ENABLE_REAL_CPI,
    }


# ─── Activity / History ──────────────────────────────────────────────────────

@app.get("/vault/{vault_pubkey}/activity", tags=["Activity"])
async def get_activity(
    vault_pubkey: str,
    limit: int = Query(default=50, le=200),
    offset: int = Query(default=0, ge=0),
    event_type: str = Query(default="all", description="Filter: all, decision, rebalance, deposit, withdraw, fee, compound"),
    session: AsyncSession = Depends(get_session),
    _auth: bool = Depends(verify_api_key),
):
    """
    Unified activity timeline for a vault. Combines decisions, snapshots,
    and on-chain events into a single chronological feed.
    Supports filtering by event type and pagination.
    """
    if not _is_valid_pubkey(vault_pubkey):
        raise HTTPException(400, "Invalid public key format")

    events = []

    # Decision events
    if event_type in ("all", "decision", "rebalance"):
        result = await session.execute(
            select(DecisionLog)
            .where(DecisionLog.vault_pubkey == vault_pubkey)
            .order_by(desc(DecisionLog.created_at))
            .limit(limit)
        )
        for r in result.scalars().all():
            snapshot = r.market_snapshot or {}
            reasoning = snapshot.get("reasoning", "")

            events.append({
                "type": "rebalance" if r.on_chain_executed else "decision",
                "timestamp": r.created_at.isoformat() if r.created_at else None,
                "sequence": r.sequence,
                "staking_bps": r.staking_bps,
                "lending_bps": r.lending_bps,
                "trading_bps": r.trading_bps,
                "confidence": r.confidence_score,
                "volatility": r.market_volatility,
                "sol_price_usd": float(r.sol_price_usd) if r.sol_price_usd else 0,
                "expected_return": r.expected_return,
                "sharpe_ratio": r.sharpe_ratio,
                "safe_mode": r.safe_mode_triggered,
                "on_chain_submitted": r.on_chain_submitted,
                "on_chain_executed": r.on_chain_executed,
                "submit_tx": r.submit_tx_sig,
                "execute_tx": r.execute_tx_sig,
                "reasoning": reasoning[:500] if reasoning else None,
                "executed_at": r.executed_at.isoformat() if r.executed_at else None,
            })

    # Snapshot events (value changes over time)
    if event_type in ("all", "deposit", "withdraw"):
        snap_result = await session.execute(
            select(VaultSnapshot)
            .where(VaultSnapshot.vault_pubkey == vault_pubkey)
            .order_by(desc(VaultSnapshot.recorded_at))
            .limit(limit)
        )
        prev_value = None
        for s in snap_result.scalars().all():
            if prev_value is not None:
                delta = s.value_lamports - prev_value
                if abs(delta) > 1_000_000:  # > 0.001 SOL change
                    events.append({
                        "type": "deposit" if delta > 0 else "withdraw",
                        "timestamp": s.recorded_at.isoformat() if s.recorded_at else None,
                        "amount_lamports": abs(delta),
                        "value_after": s.value_lamports,
                        "pnl_lamports": s.pnl_lamports,
                    })
            prev_value = s.value_lamports

    # Sort by timestamp descending
    events.sort(key=lambda e: e.get("timestamp") or "", reverse=True)

    return {
        "vault_pubkey": vault_pubkey,
        "total": len(events),
        "events": events[offset:offset + limit],
    }


@app.get("/vault/{vault_pubkey}/activity/csv", tags=["Activity"])
async def export_activity_csv(
    vault_pubkey: str,
    session: AsyncSession = Depends(get_session),
    _auth: bool = Depends(verify_api_key),
):
    """Export vault activity as CSV file for accounting/tax reporting."""
    if not _is_valid_pubkey(vault_pubkey):
        raise HTTPException(400, "Invalid public key format")

    import csv
    import io

    result = await session.execute(
        select(DecisionLog)
        .where(DecisionLog.vault_pubkey == vault_pubkey)
        .order_by(DecisionLog.created_at.asc())
    )
    rows = result.scalars().all()

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow([
        "timestamp", "sequence", "type", "staking_bps", "lending_bps", "trading_bps",
        "confidence", "volatility", "sol_price_usd", "expected_return",
        "sharpe_ratio", "safe_mode", "on_chain_executed", "submit_tx", "execute_tx", "reasoning",
    ])
    for r in rows:
        snapshot = r.market_snapshot or {}
        writer.writerow([
            r.created_at.isoformat() if r.created_at else "",
            r.sequence,
            "rebalance" if r.on_chain_executed else "decision",
            r.staking_bps, r.lending_bps, r.trading_bps,
            r.confidence_score, r.market_volatility,
            float(r.sol_price_usd) if r.sol_price_usd else 0,
            r.expected_return, r.sharpe_ratio,
            r.safe_mode_triggered, r.on_chain_executed,
            r.submit_tx_sig or "", r.execute_tx_sig or "",
            (snapshot.get("reasoning") or "")[:200],
        ])

    from fastapi.responses import StreamingResponse
    output.seek(0)
    return StreamingResponse(
        iter([output.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename=kaovault_activity_{vault_pubkey[:8]}.csv"},
    )


# ─── Dynamic Benchmarks ──────────────────────────────────────────────────────

@app.get("/benchmarks", tags=["Market Data"])
async def get_benchmarks(_auth: bool = Depends(verify_api_key)):
    """
    Real-time yield benchmarks from integrated DeFi protocols.
    Returns current APY data from Marinade, marginfi, Kamino, and Jupiter
    for comparison with KaoVault performance.
    """
    from agent.core.yield_fetcher import YieldFetcher
    fetcher = YieldFetcher()
    try:
        yields = await fetcher.fetch_all_yields()
        best_lending = fetcher.get_best_lending_rate(yields)
        return {
            "timestamp": yields.timestamp,
            "protocols": [
                {
                    "name": "Marinade Finance",
                    "strategy": "Liquid Staking",
                    "apy": round(yields.marinade_apy, 2),
                    "tvl_sol": round(yields.marinade_tvl_sol, 0),
                    "token": "mSOL",
                },
                {
                    "name": "marginfi",
                    "strategy": "SOL Lending",
                    "apy": round(yields.marginfi_sol_supply_apy, 2),
                    "utilization": round(yields.marginfi_sol_utilization * 100, 1),
                },
                {
                    "name": "marginfi",
                    "strategy": "USDC Lending",
                    "apy": round(yields.marginfi_usdc_supply_apy, 2),
                },
                {
                    "name": "Kamino Finance",
                    "strategy": "SOL Lending",
                    "apy": round(yields.kamino_sol_supply_apy, 2),
                    "utilization": round(yields.kamino_sol_utilization * 100, 1),
                },
                {
                    "name": "Kamino Finance",
                    "strategy": "USDC Lending",
                    "apy": round(yields.kamino_usdc_supply_apy, 2),
                },
            ],
            "best_lending": {"protocol": best_lending[0], "apy": round(best_lending[1], 2)},
            "jupiter_24h_volume_usd": round(yields.jupiter_24h_volume_usd, 0),
            "jupiter_price_impact_bps": round(yields.jupiter_sol_usdc_price_impact_bps, 2),
        }
    finally:
        await fetcher.close()


# ─── Webhook System ──────────────────────────────────────────────────────────

from agent.db.models import WebhookSubscription

@app.post("/webhooks", tags=["Webhooks"])
async def register_webhook(
    vault_pubkey: str = Query(..., description="Vault to subscribe to"),
    url: str = Query(..., description="HTTPS URL to receive POST notifications"),
    events: str = Query(default="rebalance,circuit_breaker,daily_summary", description="Comma-separated event types"),
    session: AsyncSession = Depends(get_session),
    _auth: bool = Depends(verify_api_key),
):
    """
    Register a webhook URL to receive real-time notifications for vault events.
    Supports integration with external systems (Slack, Discord, ERPs, dashboards).

    Event types: rebalance, circuit_breaker, daily_summary, deposit, withdraw, compound
    """
    if not _is_valid_pubkey(vault_pubkey):
        raise HTTPException(400, "Invalid public key format")
    if not url.startswith("https://"):
        raise HTTPException(400, "Webhook URL must use HTTPS")

    event_list = [e.strip() for e in events.split(",") if e.strip()]
    valid_events = {"rebalance", "circuit_breaker", "daily_summary", "deposit", "withdraw", "compound"}
    invalid = set(event_list) - valid_events
    if invalid:
        raise HTTPException(400, f"Invalid event types: {invalid}")

    from sqlalchemy import and_

    # Check existing
    existing = await session.execute(
        select(WebhookSubscription).where(
            and_(
                WebhookSubscription.vault_pubkey == vault_pubkey,
                WebhookSubscription.url == url,
            )
        )
    )
    row = existing.scalar_one_or_none()
    if row:
        row.events = event_list
        row.is_active = True
    else:
        row = WebhookSubscription(
            vault_pubkey=vault_pubkey,
            url=url,
            events=event_list,
        )
        session.add(row)

    await session.commit()
    return {"status": "registered", "vault_pubkey": vault_pubkey, "url": url, "events": event_list}


@app.delete("/webhooks", tags=["Webhooks"])
async def delete_webhook(
    vault_pubkey: str = Query(...),
    url: str = Query(...),
    session: AsyncSession = Depends(get_session),
    _auth: bool = Depends(verify_api_key),
):
    """Unsubscribe a webhook URL from vault events."""
    from sqlalchemy import and_

    result = await session.execute(
        select(WebhookSubscription).where(
            and_(
                WebhookSubscription.vault_pubkey == vault_pubkey,
                WebhookSubscription.url == url,
            )
        )
    )
    row = result.scalar_one_or_none()
    if not row:
        raise HTTPException(404, "Webhook not found")

    row.is_active = False
    await session.commit()
    return {"status": "unsubscribed"}


@app.get("/webhooks/{vault_pubkey}", tags=["Webhooks"])
async def list_webhooks(
    vault_pubkey: str,
    session: AsyncSession = Depends(get_session),
    _auth: bool = Depends(verify_api_key),
):
    """List all active webhook subscriptions for a vault."""
    if not _is_valid_pubkey(vault_pubkey):
        raise HTTPException(400, "Invalid public key format")
    result = await session.execute(
        select(WebhookSubscription).where(
            WebhookSubscription.vault_pubkey == vault_pubkey,
            WebhookSubscription.is_active == True,
        )
    )
    rows = result.scalars().all()
    return [
        {"url": r.url, "events": r.events, "created_at": r.created_at.isoformat() if r.created_at else None}
        for r in rows
    ]


# ─── Treasury Management ──────────────────────────────────────────────────────

@app.get("/treasury", tags=["Protocol"])
@limiter.limit("30/minute")
async def get_treasury_status(
    request: Request,
    _auth: bool = Depends(verify_api_key),
):
    """
    Get protocol treasury state: total fees collected, withdrawals, and available balance.
    Reads on-chain TreasuryState PDA.
    """
    from agent.core.solana_client import SolanaAgentClient
    from solders.pubkey import Pubkey

    client = SolanaAgentClient()
    try:
        program = await client._get_program()
        TREASURY_SEED = b"treasury_v1"
        program_id = Pubkey.from_string(settings.PROGRAM_ID)
        treasury_pda, _ = Pubkey.find_program_address([TREASURY_SEED], program_id)

        try:
            state = await program.account["TreasuryState"].fetch(treasury_pda)
            available = max(0, state.total_fees_collected - state.total_withdrawals)
            return {
                "pubkey": str(treasury_pda),
                "authority": str(state.authority),
                "total_fees_collected_lamports": state.total_fees_collected,
                "total_withdrawals_lamports": state.total_withdrawals,
                "available_balance_lamports": available,
                "total_fees_collected_sol": round(state.total_fees_collected / 1e9, 6),
                "total_withdrawals_sol": round(state.total_withdrawals / 1e9, 6),
                "available_balance_sol": round(available / 1e9, 6),
                "created_at": state.created_at,
            }
        except Exception:
            raise HTTPException(404, "Treasury not initialized. Call init_treasury on-chain first.")
    finally:
        await client.close()


# ─── CEX Integration ─────────────────────────────────────────────────────────

@app.get("/cex/arbitrage", tags=["CEX Integration"])
async def get_cex_arbitrage_opportunities(
    defi_price: float = Query(default=0, description="Current DeFi SOL price (from Jupiter/Pyth). If 0, fetches automatically"),
    _auth: bool = Depends(verify_api_key),
):
    """
    Find arbitrage opportunities between CEX (Binance, Coinbase) and DeFi.
    Returns opportunities where buying on one venue and selling on another
    yields profit after all fees.
    
    Connects crypto yields to real-world economy via CEX integration.
    """
    if not settings.ENABLE_CEX_ARBITRAGE:
        return {"enabled": False, "message": "CEX arbitrage disabled in configuration"}
    
    from agent.core.cex_integration import arbitrage_analyzer
    from agent.core.market_analyzer import MarketAnalyzer
    
    try:
        # If no DeFi price provided, fetch it
        if defi_price == 0:
            analyzer = MarketAnalyzer()
            try:
                pyth_data = await analyzer.fetch_sol_price_pyth()
                defi_price = pyth_data["price"]
            except Exception:
                return {"error": "Failed to fetch DeFi price"}
            finally:
                await analyzer.close()
        
        # Find arbitrage opportunities
        from decimal import Decimal
        opportunities = await arbitrage_analyzer.find_arbitrage_opportunities(
            Decimal(str(defi_price)),
            defi_source="jupiter/pyth"
        )
        
        return {
            "enabled": True,
            "defi_price": defi_price,
            "opportunities_count": len(opportunities),
            "opportunities": [
                {
                    "symbol": opp.symbol,
                    "buy_exchange": opp.buy_exchange,
                    "sell_exchange": opp.sell_exchange,
                    "buy_price": float(opp.buy_price),
                    "sell_price": float(opp.sell_price),
                    "spread_pct": round(float(opp.spread_pct), 4),
                    "net_profit_pct": round(float(opp.net_profit_pct), 4),
                    "confidence": opp.confidence,
                }
                for opp in opportunities[:5]  # Top 5 opportunities
            ],
        }
    except Exception as e:
        log.error("cex.arbitrage.failed", error=str(e))
        raise HTTPException(500, f"Failed to fetch CEX arbitrage data: {str(e)}")


@app.get("/cex/prices", tags=["CEX Integration"])
async def get_cex_prices(_auth: bool = Depends(verify_api_key)):
    """
    Get current SOL price from major CEXs (Binance, Coinbase).
    Used for price discovery and arbitrage analysis.
    """
    from agent.core.cex_integration import binance_client, coinbase_client
    
    try:
        binance_price = await binance_client.get_sol_price()
        coinbase_price = await coinbase_client.get_sol_price()
        
        return {
            "timestamp": int(time.time()),
            "prices": {
                "binance": {
                    "bid": float(binance_price.bid) if binance_price else None,
                    "ask": float(binance_price.ask) if binance_price else None,
                    "last": float(binance_price.last) if binance_price else None,
                    "volume_24h": float(binance_price.volume_24h) if binance_price else None,
                } if binance_price else None,
                "coinbase": {
                    "bid": float(coinbase_price.bid) if coinbase_price else None,
                    "ask": float(coinbase_price.ask) if coinbase_price else None,
                    "last": float(coinbase_price.last) if coinbase_price else None,
                    "volume_24h": float(coinbase_price.volume_24h) if coinbase_price else None,
                } if coinbase_price else None,
            },
            "sources_configured": {
                "binance": bool(settings.BINANCE_API_KEY),
                "coinbase": bool(settings.COINBASE_API_KEY),
            },
        }
    except Exception as e:
        log.error("cex.prices.failed", error=str(e))
        raise HTTPException(500, f"Failed to fetch CEX prices: {str(e)}")


# ─── Fiat On/Off Ramp ────────────────────────────────────────────────────────

@app.get("/fiat/quote", tags=["Fiat Ramp"])
async def get_fiat_quote(
    fiat_currency: str = Query(default="USD", description="Fiat currency code (USD, EUR, GBP)"),
    crypto_currency: str = Query(default="SOL", description="Crypto to buy (SOL, USDC)"),
    fiat_amount: float = Query(default=100.0, description="Fiat amount to spend"),
    provider: str = Query(default="best", description="Provider: moonpay, transak, or best"),
    _auth: bool = Depends(verify_api_key),
):
    """
    Get fiat on-ramp quote from MoonPay or Transak.
    Returns exchange rate, fees, and expected crypto amount.
    
    Enables real-world economy integration via fiat on/off ramps.
    """
    if not settings.ENABLE_FIAT_RAMP:
        return {"enabled": False, "message": "Fiat ramp disabled in configuration"}
    
    from agent.core.cex_integration import fiat_client
    from decimal import Decimal
    
    try:
        quotes = []
        
        if provider in ("moonpay", "best") and settings.MOONPAY_API_KEY:
            moonpay_quote = await fiat_client.get_moonpay_quote(
                fiat_currency.upper(),
                crypto_currency.upper(),
                Decimal(str(fiat_amount))
            )
            if moonpay_quote:
                quotes.append({
                    "provider": moonpay_quote.provider,
                    "fiat_currency": moonpay_quote.fiat_currency,
                    "crypto_currency": moonpay_quote.crypto_currency,
                    "fiat_amount": float(moonpay_quote.fiat_amount),
                    "crypto_amount": float(moonpay_quote.crypto_amount),
                    "exchange_rate": float(moonpay_quote.exchange_rate),
                    "total_fee": float(moonpay_quote.total_fee),
                    "fee_pct": float(moonpay_quote.fee_pct),
                    "valid_until": moonpay_quote.valid_until,
                })
        
        if provider in ("transak", "best") and settings.TRANSAK_API_KEY:
            transak_quote = await fiat_client.get_transak_quote(
                fiat_currency.upper(),
                crypto_currency.upper(),
                Decimal(str(fiat_amount))
            )
            if transak_quote:
                quotes.append({
                    "provider": transak_quote.provider,
                    "fiat_currency": transak_quote.fiat_currency,
                    "crypto_currency": transak_quote.crypto_currency,
                    "fiat_amount": float(transak_quote.fiat_amount),
                    "crypto_amount": float(transak_quote.crypto_amount),
                    "exchange_rate": float(transak_quote.exchange_rate),
                    "total_fee": float(transak_quote.total_fee),
                    "fee_pct": float(transak_quote.fee_pct),
                    "valid_until": transak_quote.valid_until,
                })
        
        # Sort by best rate (most crypto for your fiat)
        quotes.sort(key=lambda x: x["crypto_amount"], reverse=True)
        
        return {
            "enabled": True,
            "request": {
                "fiat_currency": fiat_currency.upper(),
                "crypto_currency": crypto_currency.upper(),
                "fiat_amount": fiat_amount,
            },
            "quotes": quotes,
            "best_provider": quotes[0]["provider"] if quotes else None,
        }
    except Exception as e:
        log.error("fiat.quote.failed", error=str(e))
        raise HTTPException(500, f"Failed to fetch fiat quote: {str(e)}")


# ─── Social Trading & Leaderboard ─────────────────────────────────────────────

@app.get("/real-world-economy", tags=["Real World Economy"])
async def get_real_world_economy_data(_auth: bool = Depends(verify_api_key)):
    """
    Get real-world economy data including TradFi yields, tokenized RWA, and macro indicators.
    
    Connects DeFi yields to traditional economy for comprehensive
    investment decision making.
    """
    from agent.core.real_world_economy import real_world_connector
    
    try:
        data = await real_world_connector.get_real_world_yield_comparison()
        return data
    except Exception as e:
        log.error("real_world_economy.failed", error=str(e))
        raise HTTPException(500, f"Failed to fetch real-world economy data: {str(e)}")


@app.get("/leaderboard", tags=["Social Trading"])
async def get_leaderboard(
    risk_profile: str = Query(default="all", description="Filter: all, conservative, balanced, aggressive"),
    limit: int = Query(default=20, le=100),
    session: AsyncSession = Depends(get_session),
    _auth: bool = Depends(verify_api_key),
):
    """
    Get leaderboard of top-performing vaults.
    Supports social trading — users can view and copy successful strategies.
    
    Real-world use case of investment tracking and comparison.
    """
    from agent.db.models import StrategyPerformance
    from sqlalchemy import desc
    
    try:
        query = select(StrategyPerformance).where(StrategyPerformance.is_public == True)
        
        if risk_profile != "all":
            query = query.where(StrategyPerformance.risk_profile == risk_profile.lower())
        
        query = query.order_by(desc(StrategyPerformance.rank_score)).limit(limit)
        result = await session.execute(query)
        rows = result.scalars().all()
        
        return {
            "total": len(rows),
            "filter": {"risk_profile": risk_profile},
            "vaults": [
                {
                    "rank": i + 1,
                    "vault_pubkey": r.vault_pubkey[:16] + "...",  # Partial for privacy
                    "risk_profile": r.risk_profile,
                    "total_return_pct": round(r.avg_return_30d or 0, 2),
                    "sharpe_ratio": round(r.sharpe_ratio or 0, 2),
                    "max_drawdown_pct": round(r.max_drawdown_pct or 0, 2),
                    "win_rate_pct": round(r.win_rate_pct or 0, 1),
                    "total_decisions": r.total_decisions,
                    "rank_score": round(r.rank_score, 2),
                }
                for i, r in enumerate(rows)
            ],
        }
    except Exception as e:
        log.error("leaderboard.failed", error=str(e))
        raise HTTPException(500, f"Failed to fetch leaderboard: {str(e)}")


# ─── RWA Integration ─────────────────────────────────────────────────────────

@app.get("/rwa/opportunities", tags=["Real World Assets"])
async def get_rwa_opportunities(
    asset_type: str = Query(default="all", description="Filter: all, treasury, stock, real_estate, credit, energy"),
    risk_profile: str = Query(default="balanced", description="Risk profile: conservative, balanced, aggressive"),
    _auth: bool = Depends(verify_api_key),
):
    """
    Get Real World Assets (RWA) investment opportunities.
    
    Includes:
    - Tokenized US Treasuries (Ondo, Backed)
    - Tokenized stocks (Backed Finance)
    - Real estate (RealT, Lofty)
    - Private credit (Centrifuge, Maple)
    - Energy/ESG projects (Powerledger)
    
    Connects crypto vaults to real-world economy assets.
    """
    if not settings.ENABLE_RWA:
        return {"enabled": False, "message": "RWA integration disabled in configuration"}
    
    from agent.core.rwa_integration import rwa_integration
    
    try:
        opportunities = await rwa_integration.get_all_rwa_opportunities()
        
        # Filter by asset type
        if asset_type != "all":
            filtered = {k: v for k, v in opportunities.items() if k == asset_type}
            opportunities = filtered if filtered else opportunities
        
        # Calculate suitability scores
        scored_opportunities = {}
        for category, items in opportunities.items():
            scored_items = []
            for item in items:
                score = rwa_integration.calculate_rwa_allocation_score(risk_profile, item)
                item_dict = {
                    "symbol": getattr(item, 'symbol', getattr(item, 'property_id', getattr(item, 'contract_id', 'N/A'))),
                    "name": getattr(item, 'name', getattr(item, 'project_name', getattr(item, 'address', 'N/A'))),
                    "asset_type": getattr(item, 'asset_type', getattr(item, 'property_type', getattr(item, 'project_type', category))),
                    "yield_apy": float(getattr(item, 'yield_apy', getattr(item, 'rental_yield_apy', Decimal("0")))),
                    "price_usd": float(getattr(item, 'price_usd', getattr(item, 'token_price_usd', getattr(item, 'total_value_usd', Decimal("0"))))),
                    "issuer": getattr(item, 'issuer', getattr(item, 'platform', 'Unknown')),
                    "suitability_score": round(score, 2),
                    "recommendation": "Strong Buy" if score > 0.8 else "Buy" if score > 0.6 else "Hold" if score > 0.4 else "Avoid",
                }
                scored_items.append(item_dict)
            scored_opportunities[category] = scored_items
        
        return {
            "enabled": True,
            "timestamp": int(time.time()),
            "risk_profile": risk_profile,
            "filter": asset_type,
            "categories": scored_opportunities,
            "summary": {
                "total_opportunities": sum(len(v) for v in scored_opportunities.values()),
                "categories": list(scored_opportunities.keys()),
            }
        }
    except Exception as e:
        log.error("rwa.opportunities.failed", error=str(e))
        raise HTTPException(500, f"Failed to fetch RWA opportunities: {str(e)}")


@app.get("/rwa/treasuries", tags=["Real World Assets"])
async def get_tokenized_treasuries(_auth: bool = Depends(verify_api_key)):
    """
    Get tokenized US Treasury yields from Ondo Finance and other providers.
    
    Government bond integration for conservative allocation.
    """
    if not settings.ENABLE_RWA:
        return {"enabled": False, "message": "RWA integration disabled"}
    
    from agent.core.rwa_integration import rwa_integration
    
    try:
        treasuries = await rwa_integration.fetch_tokenized_treasuries()
        return {
            "enabled": True,
            "timestamp": int(time.time()),
            "treasuries": [
                {
                    "symbol": t.symbol,
                    "name": t.name,
                    "price_usd": float(t.price_usd),
                    "yield_apy": float(t.yield_apy),
                    "issuer": t.issuer,
                    "token_address": t.token_address,
                    "collateral_ratio": float(t.collateral_ratio) if t.collateral_ratio else None,
                    "metadata": t.metadata,
                }
                for t in treasuries
            ],
        }
    except Exception as e:
        log.error("rwa.treasuries.failed", error=str(e))
        raise HTTPException(500, f"Failed to fetch treasuries: {str(e)}")


@app.get("/rwa/real-estate", tags=["Real World Assets"])
async def get_tokenized_real_estate(
    min_yield: float = Query(default=0, description="Minimum rental yield %"),
    max_risk: int = Query(default=10, description="Maximum risk score (1-10)"),
    _auth: bool = Depends(verify_api_key),
):
    """
    Get tokenized real estate properties from RealT and other platforms.
    
    Real estate investment integration.
    """
    if not settings.ENABLE_RWA:
        return {"enabled": False, "message": "RWA integration disabled"}
    
    from agent.core.rwa_integration import rwa_integration
    
    try:
        properties = await rwa_integration.fetch_real_estate()
        
        # Filter by criteria
        filtered = [
            p for p in properties
            if float(p.rental_yield_apy) >= min_yield and p.risk_score <= max_risk
        ]
        
        return {
            "enabled": True,
            "timestamp": int(time.time()),
            "filters": {"min_yield": min_yield, "max_risk": max_risk},
            "total": len(filtered),
            "properties": [
                {
                    "property_id": p.property_id,
                    "address": p.address,
                    "city": p.city,
                    "country": p.country,
                    "type": p.property_type,
                    "total_value_usd": float(p.total_value_usd),
                    "token_price_usd": float(p.token_price_usd),
                    "rental_yield_apy": float(p.rental_yield_apy),
                    "appreciation_5yr": float(p.appreciation_5yr),
                    "occupancy_rate": float(p.occupancy_rate),
                    "tokens_available": p.tokens_available,
                    "risk_score": p.risk_score,
                    "platform": p.platform,
                }
                for p in filtered
            ],
        }
    except Exception as e:
        log.error("rwa.real_estate.failed", error=str(e))
        raise HTTPException(500, f"Failed to fetch real estate: {str(e)}")


@app.get("/rwa/energy", tags=["Real World Assets"])
async def get_energy_projects(
    min_esg: int = Query(default=0, description="Minimum ESG score (0-10)"),
    _auth: bool = Depends(verify_api_key),
):
    """
    Get energy/ESG investment opportunities (solar, wind, battery storage).
    
    ESG and energy sector integration.
    """
    if not settings.ENABLE_RWA:
        return {"enabled": False, "message": "RWA integration disabled"}
    
    from agent.core.rwa_integration import rwa_integration
    
    try:
        projects = await rwa_integration.fetch_energy_projects()
        
        # Filter by ESG score
        filtered = [p for p in projects if p.esg_score >= min_esg]
        
        return {
            "enabled": True,
            "timestamp": int(time.time()),
            "filter": {"min_esg_score": min_esg},
            "total": len(filtered),
            "projects": [
                {
                    "contract_id": p.contract_id,
                    "project_name": p.project_name,
                    "type": p.project_type,
                    "location": p.location,
                    "capacity_mw": float(p.capacity_mw),
                    "energy_price_mwh": float(p.energy_price_per_mwh),
                    "ppa_years": p.ppa_duration_years,
                    "yield_apy": float(p.yield_apy),
                    "esg_score": p.esg_score,
                    "carbon_offset_tons": float(p.carbon_offset_tons),
                    "platform": p.platform,
                }
                for p in filtered
            ],
        }
    except Exception as e:
        log.error("rwa.energy.failed", error=str(e))
        raise HTTPException(500, f"Failed to fetch energy projects: {str(e)}")


# ─── TradFi Integration ──────────────────────────────────────────────────────

@app.get("/tradfi/yields", tags=["Traditional Finance"])
async def get_tradfi_yields(_auth: bool = Depends(verify_api_key)):
    """
    Get traditional finance yield opportunities (savings, CDs, Treasuries).
    
    TradFi yield comparison for investment decisions.
    """
    if not settings.ENABLE_TRADFI:
        return {"enabled": False, "message": "TradFi integration disabled"}
    
    from agent.core.tradfi_integration import tradfi_integration
    
    try:
        yields = await tradfi_integration.get_tradfi_yield_opportunities()
        return {
            "enabled": True,
            "timestamp": int(time.time()),
            "yields": [
                {
                    "instrument": y.instrument,
                    "provider": y.provider,
                    "yield_apy": float(y.yield_apy),
                    "minimum_deposit": float(y.minimum_deposit),
                    "term_months": y.term_months,
                    "fdic_insured": y.fdic_insured,
                    "liquidity": y.liquidity,
                    "risk_level": y.risk_level,
                }
                for y in yields
            ],
        }
    except Exception as e:
        log.error("tradfi.yields.failed", error=str(e))
        raise HTTPException(500, f"Failed to fetch TradFi yields: {str(e)}")


@app.get("/tradfi/comparison", tags=["Traditional Finance"])
async def compare_defi_to_tradfi(
    defi_apy: float = Query(default=0, description="Current DeFi APY to compare"),
    risk_profile: str = Query(default="balanced", description="Risk profile for recommendation"),
    _auth: bool = Depends(verify_api_key),
):
    """
    Compare DeFi yield to TradFi alternatives with risk-adjusted recommendation.
    
    Real-world economy yield comparison.
    """
    if not settings.ENABLE_TRADFI:
        return {"enabled": False, "message": "TradFi integration disabled"}
    
    from agent.core.tradfi_integration import tradfi_integration
    from decimal import Decimal
    
    try:
        comparison = tradfi_integration.compare_yield_to_defi(
            Decimal(str(defi_apy)),
            risk_profile
        )
        return {
            "enabled": True,
            "comparison": comparison,
            "recommendation": comparison["recommendation"],
            "reasoning": comparison["reason"],
        }
    except Exception as e:
        log.error("tradfi.comparison.failed", error=str(e))
        raise HTTPException(500, f"Failed to compare yields: {str(e)}")


@app.post("/tradfi/plaid/link", tags=["Traditional Finance"])
async def create_plaid_link_token(
    client_user_id: str = Query(..., description="Unique user ID for Plaid"),
    _auth: bool = Depends(verify_api_key),
):
    """
    Create Plaid Link token for secure bank account connection.
    
    Bank account integration for fiat on/off ramps.
    """
    if not settings.ENABLE_TRADFI:
        return {"enabled": False, "message": "TradFi integration disabled"}
    
    from agent.core.tradfi_integration import tradfi_integration
    
    try:
        result = await tradfi_integration.plaid_create_link_token(client_user_id)
        return result
    except Exception as e:
        log.error("tradfi.plaid.failed", error=str(e))
        raise HTTPException(500, f"Failed to create Plaid link: {str(e)}")


@app.get("/tradfi/brokerage/positions", tags=["Traditional Finance"])
async def get_brokerage_positions(
    brokerage: str = Query(default="alpaca", description="Brokerage: alpaca, ibkr"),
    _auth: bool = Depends(verify_api_key),
):
    """
    Get stock positions from linked brokerage (Alpaca, Interactive Brokers).
    
    Traditional brokerage integration.
    """
    if not settings.ENABLE_TRADFI:
        return {"enabled": False, "message": "TradFi integration disabled"}
    
    from agent.core.tradfi_integration import tradfi_integration
    
    try:
        if brokerage == "alpaca":
            positions = await tradfi_integration.alpaca_get_positions()
            return {
                "enabled": True,
                "brokerage": "Alpaca",
                "positions": [
                    {
                        "symbol": p.symbol,
                        "name": p.name,
                        "asset_type": p.asset_type,
                        "quantity": float(p.quantity),
                        "average_cost": float(p.average_cost),
                        "current_price": float(p.current_price),
                        "market_value": float(p.market_value),
                        "unrealized_pnl": float(p.unrealized_pnl),
                        "unrealized_pnl_pct": float(p.unrealized_pnl_pct),
                    }
                    for p in positions
                ],
            }
        else:
            return {"enabled": True, "brokerage": brokerage, "positions": [], "message": "Integration pending"}
    except Exception as e:
        log.error("tradfi.brokerage.failed", error=str(e))
        raise HTTPException(500, f"Failed to fetch brokerage positions: {str(e)}")


# --- paper trading & backtesting ---

_paper_trading_instances: Dict[str, Any] = {}

@app.post("/backtest/run", tags=["Backtesting"])
async def run_backtest(
    days: int = Query(default=30, description="Backtest period in days", ge=7, le=365),
    risk_profile: str = Query(default="balanced", description="Risk profile to test"),
    initial_deposit: float = Query(default=100.0, description="Initial deposit in SOL"),
    _auth: bool = Depends(verify_api_key),
):
    """
    Run a backtest simulation on historical data.
    Tests strategy performance without risking real funds.
    
    Validate strategies before live deployment.
    """
    from agent.core.backtesting import BacktestEngine
    
    try:
        engine = BacktestEngine(
            initial_deposit_sol=initial_deposit,
            risk_profile=risk_profile,
        )
        result = engine.run_backtest(days=days)
        
        return {
            "status": "completed",
            "backtest_id": f"bt_{int(time.time())}",
            "parameters": {
                "days": days,
                "risk_profile": risk_profile,
                "initial_deposit_sol": initial_deposit,
            },
            "results": {
                "total_return_pct": round(result.total_return_pct, 2),
                "annualized_return_pct": round(result.annualized_return_pct, 2),
                "sharpe_ratio": round(result.sharpe_ratio, 2),
                "max_drawdown_pct": round(result.max_drawdown_pct, 2),
                "volatility_annualized": round(result.volatility_annualized, 2),
                "num_trades": result.num_trades,
                "total_fees_sol": round(result.total_fees_sol, 6),
                "var_95": round(result.var_95, 2),
                "cvar_95": round(result.cvar_95, 2),
                "final_value_sol": round(result.final_value_sol, 4),
            },
            "period": {
                "start": result.start_date.isoformat(),
                "end": result.end_date.isoformat(),
            },
        }
    except Exception as e:
        log.error("backtest.failed", error=str(e))
        raise HTTPException(500, f"Backtest failed: {str(e)}")


@app.post("/backtest/compare", tags=["Backtesting"])
async def compare_strategies(
    days: int = Query(default=30, description="Backtest period in days"),
    profiles: List[str] = Query(default=["conservative", "balanced", "aggressive"]),
    _auth: bool = Depends(verify_api_key),
):
    """
    Compare multiple risk profiles via backtesting.
    Helps users select optimal strategy for their goals.
    
    Data-driven strategy selection.
    """
    from agent.core.backtesting import run_strategy_comparison
    
    try:
        results = run_strategy_comparison(days=days, profiles=profiles)
        
        return {
            "status": "completed",
            "comparison_id": f"cmp_{int(time.time())}",
            "parameters": {"days": days, "profiles": profiles},
            "results": {
                profile: {
                    "total_return_pct": round(r.total_return_pct, 2),
                    "sharpe_ratio": round(r.sharpe_ratio, 2),
                    "max_drawdown_pct": round(r.max_drawdown_pct, 2),
                    "volatility_annualized": round(r.volatility_annualized, 2),
                    "num_trades": r.num_trades,
                }
                for profile, r in results.items()
            },
            "recommendation": max(
                results.items(),
                key=lambda x: x[1].sharpe_ratio  # Best risk-adjusted return
            )[0],
        }
    except Exception as e:
        log.error("backtest.compare_failed", error=str(e))
        raise HTTPException(500, f"Strategy comparison failed: {str(e)}")


@app.post("/paper-trading/start", tags=["Paper Trading"])
async def start_paper_trading(
    duration_days: int = Query(default=7, description="Paper trading duration", ge=1, le=30),
    initial_deposit: float = Query(default=100.0, description="Initial deposit in SOL"),
    risk_profile: str = Query(default="balanced", description="Risk profile"),
    _auth: bool = Depends(verify_api_key),
):
    """
    Start paper trading mode for live testing without real funds.
    Uses real market data but simulates all transactions.
    
    Test strategies in live environment without risk.
    """
    from agent.core.backtesting import PaperTradingMode
    import uuid
    
    session_id = str(uuid.uuid4())[:8]
    
    try:
        paper_trader = PaperTradingMode(initial_deposit_sol=initial_deposit)
        _paper_trading_instances[session_id] = paper_trader
        
        # Start in background
        asyncio.create_task(paper_trader.start(duration_days=duration_days))
        
        return {
            "status": "started",
            "session_id": session_id,
            "risk_profile": risk_profile,
            "initial_deposit_sol": initial_deposit,
            "duration_days": duration_days,
            "message": f"Paper trading started. Check /paper-trading/{session_id}/status for updates.",
        }
    except Exception as e:
        log.error("paper_trading.start_failed", error=str(e))
        raise HTTPException(500, f"Failed to start paper trading: {str(e)}")


@app.get("/paper-trading/{session_id}/status", tags=["Paper Trading"])
async def get_paper_trading_status(
    session_id: str,
    _auth: bool = Depends(verify_api_key),
):
    """Get status of running paper trading session."""
    if session_id not in _paper_trading_instances:
        raise HTTPException(404, "Paper trading session not found")
    
    paper_trader = _paper_trading_instances[session_id]
    return paper_trader.get_status()


@app.get("/paper-trading/{session_id}/results", tags=["Paper Trading"])
async def get_paper_trading_results(
    session_id: str,
    _auth: bool = Depends(verify_api_key),
):
    """Get final results of completed paper trading session."""
    if session_id not in _paper_trading_instances:
        raise HTTPException(404, "Paper trading session not found")
    
    paper_trader = _paper_trading_instances[session_id]
    
    if not paper_trader.results:
        return {"status": "running", "message": "Paper trading still in progress"}
    
    result = paper_trader.results
    return {
        "status": "completed",
        "results": {
            "total_return_pct": round(result.total_return_pct, 2),
            "final_value_sol": round(result.final_value_sol, 4),
            "sharpe_ratio": round(result.sharpe_ratio, 2),
            "max_drawdown_pct": round(result.max_drawdown_pct, 2),
            "num_trades": result.num_trades,
            "period": {
                "start": result.start_date.isoformat(),
                "end": result.end_date.isoformat(),
            },
        },
    }


@app.delete("/paper-trading/{session_id}", tags=["Paper Trading"])
async def stop_paper_trading(
    session_id: str,
    _auth: bool = Depends(verify_api_key),
):
    """Stop and clean up a paper trading session."""
    if session_id not in _paper_trading_instances:
        raise HTTPException(404, "Paper trading session not found")
    
    paper_trader = _paper_trading_instances[session_id]
    paper_trader.is_running = False
    del _paper_trading_instances[session_id]
    
    return {"status": "stopped", "session_id": session_id}


# ─── NLP Sentiment API ──────────────────────────────────────────────────────

@app.get("/sentiment/current", tags=["NLP Sentiment"])
async def get_current_sentiment(_auth: bool = Depends(verify_api_key)):
    """
    Get current market sentiment from social media and news.
    
    Process unstructured data (Twitter, news, Reddit).
    """
    from agent.core.nlp_sentiment import fetch_sentiment_features
    
    try:
        sentiment = await fetch_sentiment_features()
        return {
            "timestamp": int(time.time()),
            "sentiment": sentiment,
            "interpretation": {
                "twitter": "Bullish" if sentiment.get("twitter_sol_sentiment", 0) > 0.3 else "Bearish" if sentiment.get("twitter_sol_sentiment", 0) < -0.3 else "Neutral",
                "news": "Positive" if sentiment.get("news_sentiment", 0) > 0.3 else "Negative" if sentiment.get("news_sentiment", 0) < -0.3 else "Neutral",
                "overall_social_fear_greed": sentiment.get("fear_greed_social", 50),
            },
        }
    except Exception as e:
        log.error("sentiment.fetch_failed", error=str(e))
        raise HTTPException(500, f"Failed to fetch sentiment: {str(e)}")


# ─── ML Model Insights ──────────────────────────────────────────────────────

@app.get("/ml/insights", tags=["ML Model"])
async def get_ml_insights(_auth: bool = Depends(verify_api_key)):
    """
    Get insights from the production ML model including feature importance.
    
    Explainable AI for transparency.
    """
    from agent.core.ml_model_v2 import get_predictor
    
    try:
        predictor = get_predictor()
        importance = predictor.get_feature_importance()
        
        # Sort by importance
        sorted_features = sorted(
            importance.items(),
            key=lambda x: x[1],
            reverse=True
        )[:20]  # Top 20 features
        
        return {
            "model_version": "v2.0_production",
            "architecture": "LSTM-Transformer Ensemble",
            "ensemble_size": 3,
            "top_features": [
                {"feature": f, "importance": round(i, 4)}
                for f, i in sorted_features
            ],
            "feature_count": len(predictor.FEATURE_COLS),
            "device": predictor.device,
        }
    except Exception as e:
        log.error("ml.insights_failed", error=str(e))
        raise HTTPException(500, f"Failed to get ML insights: {str(e)}")


# ─── Backtest API ───────────────────────────────────────────────────────────

@app.post("/backtest", tags=["Backtest"])
@limiter.limit("5/minute")
async def run_backtest(
    request: Request,
    days: int = Query(default=30, ge=7, le=180, description="Backtest window in days"),
    initial_deposit_sol: float = Query(default=100.0, ge=0.1, le=100_000.0),
    risk_profile: str = Query(default="balanced", pattern="^(conservative|balanced|aggressive)$"),
    decision_interval_hours: int = Query(default=1, ge=1, le=24),
    _auth: bool = Depends(verify_api_key),
):
    """
    Run a historical backtest of the KaoVault AI strategy.

    Simulates AI decisions on synthetic/historical yield data without
    executing any real transactions.

    Returns full performance metrics: return, Sharpe, drawdown, VaR,
    equity curve sample, and allocation history.
    """
    from agent.core.backtesting import BacktestEngine

    try:
        engine = BacktestEngine(
            initial_deposit_sol=initial_deposit_sol,
            risk_profile=risk_profile,
            decision_interval_hours=decision_interval_hours,
        )

        # BacktestEngine.run_backtest is CPU-bound (pandas + numpy loops)
        loop = asyncio.get_event_loop()
        result = await loop.run_in_executor(None, engine.run_backtest, days)

        # Equity curve: downsample to at most 200 points to keep response lean
        equity = result.equity_curve
        step = max(1, len(equity) // 200)
        equity_sample = [
            {"t": ts.isoformat(), "v": round(val, 6)}
            for ts, val in equity[::step]
        ]

        # Allocation history: last 50 entries
        alloc_sample = result.allocation_history[-50:]

        return {
            "params": {
                "days": days,
                "initial_deposit_sol": initial_deposit_sol,
                "risk_profile": risk_profile,
                "decision_interval_hours": decision_interval_hours,
            },
            "metrics": {
                "total_return_pct":       round(result.total_return_pct, 4),
                "annualized_return_pct":  round(result.annualized_return_pct, 4),
                "sharpe_ratio":           round(result.sharpe_ratio, 4),
                "max_drawdown_pct":       round(result.max_drawdown_pct, 4),
                "volatility_annualized":  round(result.volatility_annualized, 4),
                "var_95":                 round(result.var_95, 4),
                "cvar_95":                round(result.cvar_95, 4),
                "win_rate_pct":           round(result.win_rate_pct, 2),
                "num_trades":             result.num_trades,
                "avg_trade_duration_hours": round(result.avg_trade_duration_hours, 2),
                "total_fees_sol":         round(result.total_fees_sol, 6),
                "initial_deposit_sol":    round(result.initial_deposit_sol, 4),
                "final_value_sol":        round(result.final_value_sol, 4),
            },
            "period": {
                "start": result.start_date.isoformat(),
                "end":   result.end_date.isoformat(),
            },
            "equity_curve":       equity_sample,
            "allocation_history": alloc_sample,
        }
    except Exception as e:
        log.error("backtest.failed", error=str(e))
        raise HTTPException(500, f"Backtest failed: {str(e)}")


@app.get("/backtest/compare", tags=["Backtest"])
@limiter.limit("5/minute")
async def compare_risk_profiles(
    request: Request,
    days: int = Query(default=30, ge=7, le=90),
    initial_deposit_sol: float = Query(default=100.0, ge=0.1, le=100_000.0),
    _auth: bool = Depends(verify_api_key),
):
    """
    Run three backtests (conservative / balanced / aggressive) in parallel
    and return a side-by-side comparison for all risk profiles.
    """
    from agent.core.backtesting import BacktestEngine

    async def _run(profile: str):
        engine = BacktestEngine(
            initial_deposit_sol=initial_deposit_sol,
            risk_profile=profile,
            decision_interval_hours=1,
        )
        loop = asyncio.get_event_loop()
        result = await loop.run_in_executor(None, engine.run_backtest, days)
        return profile, result

    try:
        results = await asyncio.gather(
            _run("conservative"),
            _run("balanced"),
            _run("aggressive"),
        )

        comparison = {}
        for profile, result in results:
            comparison[profile] = {
                "total_return_pct":      round(result.total_return_pct, 4),
                "annualized_return_pct": round(result.annualized_return_pct, 4),
                "sharpe_ratio":          round(result.sharpe_ratio, 4),
                "max_drawdown_pct":      round(result.max_drawdown_pct, 4),
                "var_95":                round(result.var_95, 4),
                "final_value_sol":       round(result.final_value_sol, 4),
                "win_rate_pct":          round(result.win_rate_pct, 2),
            }

        return {
            "params": {"days": days, "initial_deposit_sol": initial_deposit_sol},
            "comparison": comparison,
        }
    except Exception as e:
        log.error("backtest.compare_failed", error=str(e))
        raise HTTPException(500, f"Comparison failed: {str(e)}")


if __name__ == "__main__":
    uvicorn.run(
        "agent.main:app",
        host=settings.API_HOST,
        port=settings.API_PORT,
        reload=False,
    )

