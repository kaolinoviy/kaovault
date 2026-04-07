# apy calculation engine - computes trailing 7d, 30d, and all-time apy from vault snapshots
# also provides usd-denominated values using latest sol price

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
    # calculate trailing apys from vault snapshot history
    # snapshots: list of {'value_lamports': int, 'recorded_at': str} dicts, sorted oldest->newest
    # deposited_lamports: total deposited (cost basis)
    # current_value: current vault value in lamports
    # first_deposit_ts: unix timestamp of first deposit (for all-time apy)
    
    # returns dict with apy_7d, apy_30d, apy_all_time, daily_return_7d, total_return_pct
    result = {
        "apy_7d": 0.0,
        "apy_30d": 0.0,
        "apy_all_time": 0.0,
        "daily_return_7d": 0.0,
        "total_return_pct": 0.0,
    }

    if not snapshots or deposited_lamports == 0:
        return result

    # total return %
    if deposited_lamports > 0:
        result["total_return_pct"] = (
            (current_value - deposited_lamports) / deposited_lamports
        ) * 100

    now = datetime.now(timezone.utc)

    # parse snapshot timestamps
    parsed = []
    for s in snapshots:
        ts_str = s.get("recorded_at", "")
        value = s.get("value_lamports", 0)
        if not ts_str or value == 0:
            continue
        try:
            if isinstance(ts_str, str):
                # handle both iso and common postgres formats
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

    # 7-day trailing apy
    result["apy_7d"] = _trailing_apy(parsed, current_value, days=7, now=now)
    result["daily_return_7d"] = result["apy_7d"] / 365 if result["apy_7d"] else 0.0

    # 30-day trailing apy
    result["apy_30d"] = _trailing_apy(parsed, current_value, days=30, now=now)

    # all-time apy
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
        # fallback: use oldest snapshot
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
    # calculate annualized return over the last n days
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

    # annualize
    try:
        apy = ((1 + period_return) ** (365 / actual_days) - 1) * 100
    except (OverflowError, ValueError):
        apy = 0.0

    # clamp to reasonable range
    return max(-100.0, min(10000.0, apy))


def add_usd_values(data: dict, sol_price_usd: float) -> dict:
    # enrich a data dict with usd-equivalent values
    # converts any *_lamports fields to *_usd fields
    
    lamports_per_sol = 1_000_000_000
    enriched = dict(data)

    for key, value in data.items():
        if key.endswith("_lamports") and isinstance(value, (int, float)):
            usd_key = key.replace("_lamports", "_usd")
            enriched[usd_key] = round(value / lamports_per_sol * sol_price_usd, 2)

    # also add sol price for transparency
    enriched["sol_price_usd"] = sol_price_usd

    return enriched
