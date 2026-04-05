"""
FastAPI application. Exposes REST API for the frontend.
The scheduler runs the agent loop internally.

Security: slowapi rate limiting (TZ П.5)
Autonomy: Agent watchdog with heartbeat (TZ П.3)
"""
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

# Rate limiter (TZ П.5: API security)
limiter = Limiter(key_func=get_remote_address, default_limits=["60/minute"])

# ─── Shared state ───────────────────────────────────────────────────────────────────
agent_loop: AgentLoop = None
scheduler: AsyncIOScheduler = None
_cycle_lock = asyncio.Lock()

# ─── Agent Watchdog (TZ П.3: полная автономность) ──────────────────────────────────
_watchdog_state = {
    "last_cycle_start": None,     # timestamp of last cycle start
    "last_cycle_end": None,       # timestamp of last cycle end
    "last_cycle_status": None,    # "success" | "error" | "skipped"
    "consecutive_failures": 0,    # count of consecutive failures
    "total_cycles": 0,            # lifetime cycle count
    "total_errors": 0,            # lifetime error count
    "started_at": time.time(),    # agent startup timestamp
}
_WATCHDOG_MAX_FAILURES = 5        # auto-restart agent loop after N consecutive failures
_WATCHDOG_STALE_THRESHOLD = 1800  # 30 min without cycle = stale (interval is 15 min)

# Base58 character set for pubkey validation
_BASE58_RE = re.compile(r"^[1-9A-HJ-NP-Za-km-z]{32,44}$")


def _is_valid_pubkey(s: str) -> bool:
    """Quick client-side check that a string looks like a Solana pubkey."""
    return bool(_BASE58_RE.match(s))


async def _run_cycle_with_locks():
    """Run one cycle with both local and Postgres advisory locks.
    Includes watchdog heartbeat tracking for TZ П.3 full autonomy."""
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
    """Periodic watchdog: detects stalled agent and auto-restarts if needed (TZ П.3)."""
    global agent_loop

    now = time.time()
    last_end = _watchdog_state.get("last_cycle_end")
    consecutive = _watchdog_state.get("consecutive_failures", 0)

    # Check for stale agent (no cycle completed in 2x the interval)
    if last_end and (now - last_end) > _WATCHDOG_STALE_THRESHOLD:
        log.error(
            "watchdog.agent_stale",
            last_cycle_ago_sec=round(now - last_end),
            threshold=_WATCHDOG_STALE_THRESHOLD,
        )
        # Force re-initialization
        try:
            old_loop = agent_loop
            agent_loop = AgentLoop()
            if old_loop:
                await old_loop.close()
            _watchdog_state["consecutive_failures"] = 0
            log.info("watchdog.agent_restarted")
        except Exception as e:
            log.error("watchdog.restart_failed", error=str(e))

    # Check for too many consecutive failures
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
    """Delete old snapshots and decision logs to prevent unbounded DB growth.
    Uses batched deletes to avoid locking tables for too long."""
    snapshot_cutoff = datetime.now(timezone.utc) - timedelta(days=30)
    decision_cutoff = datetime.now(timezone.utc) - timedelta(days=settings.DECISION_LOG_RETENTION_DAYS)
    batch_size = 5000
    total_snapshot_deleted = 0
    total_decision_deleted = 0
    try:
        async with AsyncSessionLocal() as session:
            # D-2 FIX: Use direct WHERE clause with LIMIT via raw SQL for faster batched deletes.
            # The previous subquery pattern (DELETE WHERE id IN (SELECT id ... LIMIT N))
            # generates inefficient query plans on PostgreSQL for large tables.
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
    """Send daily portfolio summary to all Telegram subscribers."""
    try:
        from agent.bot import broadcast_daily_summary
        from agent.core.solana_client import SolanaAgentClient
        from agent.core.apy_engine import calculate_apy
        from agent.db.models import VaultSnapshot, TelegramLink

        # Get all unique wallet pubkeys with Telegram subscriptions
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

                # Fetch snapshots for APY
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

            except Exception as e:
                log.warning("daily_summary.vault_failed", wallet=wallet[:16], error=str(e))

        await client.close()
        log.info("daily_summary.complete", wallets=len(wallets))
    except Exception as e:
        log.error("daily_summary.failed", error=str(e))


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Modern lifespan handler replacing deprecated on_event."""
    global agent_loop, scheduler
    settings.validate_required()
    await init_db()

    agent_loop = AgentLoop()

    async def _scheduled_cycle():
        """Scheduled wrapper that executes exactly one locked cycle."""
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
    # Watchdog: check agent health every 5 minutes (TZ П.3)
    scheduler.add_job(
        _watchdog_check,
        "interval",
        minutes=5,
        id="agent_watchdog",
        max_instances=1,
    )
    scheduler.start()
    log.info("agent.started", interval=settings.DECISION_INTERVAL_SECONDS)

    # Start Telegram bot in background
    from agent.bot import start_bot as start_tg_bot
    asyncio.create_task(start_tg_bot())

    yield  # app is running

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
    """Detailed health check — verifies DB, RPC, agent status, and watchdog state (TZ П.3)."""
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


@app.get("/vault/{owner_pubkey}")
async def get_vault(owner_pubkey: str, _auth: bool = Depends(verify_api_key)):
    if agent_loop is None:
        raise HTTPException(503, "Agent not initialised")
    if not _is_valid_pubkey(owner_pubkey):
        raise HTTPException(400, "Invalid public key format")
    vault = await agent_loop.solana.get_vault_state(owner_pubkey)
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


if __name__ == "__main__":
    uvicorn.run(
        "agent.main:app",
        host=settings.API_HOST,
        port=settings.API_PORT,
        reload=False,
    )

