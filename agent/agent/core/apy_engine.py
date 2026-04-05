"""
APY Calculation Engine.

Computes trailing 7d, 30d, and all-time annualized APY from vault snapshots.
Also provides USD-denominated values using latest SOL price.
"""
import math
from datetime import datetime, timedelta, timezone
from typing import Optional

import structlog

log = structlog.get_logger()


def calculate_apy(
    snapshots: list[dict],
    deposited_lamports: int,
    current_value: int,
    first_deposit_ts: Optional[int] = None,
) -> dict:
    """
    Calculate trailing APYs from vault snapshot history.

    Args:
        snapshots: List of {'value_lamports': int, 'recorded_at': str} dicts, sorted oldest→newest
        deposited_lamports: Total deposited (cost basis)
        current_value: Current vault value in lamports
        first_deposit_ts: Unix timestamp of first deposit (for all-time APY)

    Returns:
        {
            "apy_7d": float,       # annualized return over last 7 days
            "apy_30d": float,      # annualized return over last 30 days
            "apy_all_time": float, # annualized return since first deposit
            "daily_return_7d": float,  # average daily return (last 7d)
            "total_return_pct": float, # total return percentage
        }
    """
    result = {
        "apy_7d": 0.0,
        "apy_30d": 0.0,
        "apy_all_time": 0.0,
        "daily_return_7d": 0.0,
        "total_return_pct": 0.0,
    }

    if not snapshots or deposited_lamports == 0:
        return result

    # Total return %
    if deposited_lamports > 0:
        result["total_return_pct"] = (
            (current_value - deposited_lamports) / deposited_lamports
        ) * 100

    now = datetime.now(timezone.utc)

    # Parse snapshot timestamps
    parsed = []
    for s in snapshots:
        ts_str = s.get("recorded_at", "")
        value = s.get("value_lamports", 0)
        if not ts_str or value == 0:
            continue
        try:
            if isinstance(ts_str, str):
                # Handle both ISO and common Postgres formats
                ts = datetime.fromisoformat(ts_str.replace("Z", "+00:00"))
            else:
                ts = ts_str
            if ts.tzinfo is None:
                ts = ts.replace(tzinfo=timezone.utc)
            parsed.append({"ts": ts, "value": value})
        except (ValueError, TypeError):
            continue

    if not parsed:
        return result

    parsed.sort(key=lambda x: x["ts"])

    # 7-day trailing APY
    result["apy_7d"] = _trailing_apy(parsed, current_value, days=7, now=now)
    result["daily_return_7d"] = result["apy_7d"] / 365 if result["apy_7d"] else 0.0

    # 30-day trailing APY
    result["apy_30d"] = _trailing_apy(parsed, current_value, days=30, now=now)

    # All-time APY
    if first_deposit_ts and first_deposit_ts > 0:
        deposit_dt = datetime.fromtimestamp(first_deposit_ts, tz=timezone.utc)
        days_active = max(1, (now - deposit_dt).total_seconds() / 86400)
        if deposited_lamports > 0 and days_active > 0:
            total_return = (current_value / deposited_lamports) - 1.0
            if total_return > -1.0:
                result["apy_all_time"] = (
                    (1 + total_return) ** (365 / days_active) - 1
                ) * 100
    elif len(parsed) >= 2:
        # Fallback: use oldest snapshot
        oldest = parsed[0]
        days = max(1, (now - oldest["ts"]).total_seconds() / 86400)
        if oldest["value"] > 0:
            total_return = (current_value / oldest["value"]) - 1.0
            if total_return > -1.0:
                result["apy_all_time"] = (
                    (1 + total_return) ** (365 / days) - 1
                ) * 100

    return result


def _trailing_apy(
    parsed: list[dict],
    current_value: int,
    days: int,
    now: datetime,
) -> float:
    """Calculate annualized return over the last N days."""
    cutoff = now - timedelta(days=days)
    relevant = [p for p in parsed if p["ts"] >= cutoff]

    if not relevant or relevant[0]["value"] == 0:
        return 0.0

    start_value = relevant[0]["value"]
    actual_days = max(1, (now - relevant[0]["ts"]).total_seconds() / 86400)

    if start_value == 0:
        return 0.0

    period_return = (current_value / start_value) - 1.0
    if period_return <= -1.0:
        return -100.0

    # Annualize
    try:
        apy = ((1 + period_return) ** (365 / actual_days) - 1) * 100
    except (OverflowError, ValueError):
        apy = 0.0

    # Clamp to reasonable range
    return max(-100.0, min(10000.0, apy))


def add_usd_values(data: dict, sol_price_usd: float) -> dict:
    """
    Enrich a data dict with USD-equivalent values.
    Converts any *_lamports fields to *_usd fields.
    """
    lamports_per_sol = 1_000_000_000
    enriched = dict(data)

    for key, value in data.items():
        if key.endswith("_lamports") and isinstance(value, (int, float)):
            usd_key = key.replace("_lamports", "_usd")
            enriched[usd_key] = round(value / lamports_per_sol * sol_price_usd, 2)

    # Also add SOL price for transparency
    enriched["sol_price_usd"] = sol_price_usd

    return enriched
