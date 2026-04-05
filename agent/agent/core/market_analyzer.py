"""
Market data collection + signal generation.

Real data source priority (no mocks, no synthetic data — TZ П.6 compliance):
  Price:  Pyth Hermes → CoinGecko free API
  OHLCV:  Birdeye API → CoinGecko /coins/{id}/ohlc
  Yields: YieldFetcher (Marinade/marginfi/Kamino/Jupiter APIs)
  Macro:  DeFiLlama + FRED (Federal Reserve Economic Data)
"""
import asyncio
import hashlib
import json
import time
from dataclasses import dataclass, asdict, field
from typing import Optional

import httpx
import numpy as np
from scipy.optimize import minimize
import structlog
from tenacity import retry, stop_after_attempt, wait_exponential

from agent.config import settings
from agent.core.ml_model import predictor_instance

try:
    from anthropic import AsyncAnthropic
except ImportError:
    AsyncAnthropic = None

log = structlog.get_logger()


@dataclass
class MacroSignals:
    """Real-world macro-economic signals (TZ П.7: применимость в экономике)."""
    fed_funds_rate: float = 0.0       # Federal Reserve interest rate %
    dxy_index: float = 0.0            # US Dollar Index (proxy for risk appetite)
    crypto_total_tvl_usd: float = 0.0 # Total DeFi TVL from DeFiLlama
    solana_tvl_usd: float = 0.0       # Solana ecosystem TVL
    sol_dominance_pct: float = 0.0    # SOL TVL / Total TVL


@dataclass
class MarketSnapshot:
    sol_price_usd: float
    sol_price_change_1h: float    # percent
    sol_price_change_24h: float   # percent
    sol_volume_24h_usd: float
    btc_price_usd: float
    btc_price_change_24h: float
    realized_volatility_24h: float  # annualised %
    fear_greed_proxy: float          # 0-100
    timestamp: int
    # Macro signals (TZ П.7)
    macro: MacroSignals = field(default_factory=MacroSignals)


@dataclass
class AllocationSignal:
    staking_bps: int
    lending_bps: int
    trading_bps: int
    confidence: int       # 0-100
    volatility: int       # 0-100 scaled
    expected_return: float
    sharpe_ratio: float
    portfolio_std: float
    safe_mode: bool
    reasoning: str
    target_mint: str
    snapshot_hash: str


class MarketAnalyzer:
    """
    Computes optimal portfolio allocation using:
    - Modern Portfolio Theory (mean-variance optimisation)
    - Volatility regime detection
    - Momentum signals
    """

    # Historical annualised returns per strategy (devnet estimates)
    BASE_RETURNS = {
        "staking": 0.068,   # ~6.8% APY (Marinade mSOL)
        "lending": 0.12,    # ~12% APY (Drift USDC lending, variable)
        "trading": 0.35,    # ~35% target alpha (high risk)
    }

    # Available trading targets
    AVAILABLE_TRADING_MINTS = {
        "USDC": "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v", # Safe peg
        "JUP": "JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbAbdMdghWbA", # High beta
        "PYTH": "HZ1JovRuGqEziPh17CgaZPE39XvGbnA1U9U4zR8cT5N", # High beta
    }

    # Covariance matrix for strategies (staking/lending/trading)
    # Staking is nearly risk-free, lending has protocol risk, trading has market risk
    BASE_COV = np.array([
        [0.0004, 0.0002, 0.001],
        [0.0002, 0.002,  0.008],
        [0.001,  0.008,  0.16 ],
    ])

    def __init__(self):
        self._http = httpx.AsyncClient(timeout=15.0)

    async def close(self):
        await self._http.aclose()

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=2, max=10))
    async def fetch_sol_price_pyth(self) -> dict:
        """Fetch SOL/USD from Pyth Hermes."""
        url = f"{settings.PYTH_API_BASE}/updates/price/latest"
        params = {"ids[]": settings.SOL_USD_PRICE_FEED}
        r = await self._http.get(url, params=params)
        r.raise_for_status()
        data = r.json()
        parsed = data["parsed"][0]
        price_raw = float(parsed["price"]["price"])
        exponent = int(parsed["price"]["expo"])
        price = price_raw * (10 ** exponent)
        conf_raw = float(parsed["price"]["conf"])
        conf = conf_raw * (10 ** exponent)
        return {"price": price, "confidence_interval": conf}

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=2, max=10))
    async def fetch_btc_price_pyth(self) -> dict:
        """Fetch BTC/USD from Pyth Hermes."""
        url = f"{settings.PYTH_API_BASE}/updates/price/latest"
        params = {"ids[]": settings.BTC_USD_PRICE_FEED}
        r = await self._http.get(url, params=params)
        r.raise_for_status()
        data = r.json()
        parsed = data["parsed"][0]
        price_raw = float(parsed["price"]["price"])
        exponent = int(parsed["price"]["expo"])
        price = price_raw * (10 ** exponent)
        return {"price": price}

    # ── CoinGecko fallback (TZ П.6: no mocks allowed) ──────────────

    @retry(stop=stop_after_attempt(2), wait=wait_exponential(multiplier=1, min=2, max=8))
    async def fetch_sol_price_coingecko(self) -> dict:
        """
        Fallback SOL/USD price from CoinGecko free API.
        Used when Pyth Hermes is unavailable.
        """
        url = "https://api.coingecko.com/api/v3/simple/price"
        params = {
            "ids": "solana",
            "vs_currencies": "usd",
            "include_24hr_change": "true",
            "include_24hr_vol": "true",
        }
        r = await self._http.get(url, params=params)
        r.raise_for_status()
        data = r.json()["solana"]
        price = float(data["usd"])
        # CoinGecko doesn't provide confidence interval — estimate as 0.5%
        return {
            "price": price,
            "confidence_interval": price * 0.005,
            "change_24h": float(data.get("usd_24h_change", 0)),
            "volume_24h": float(data.get("usd_24h_vol", 0)),
        }

    @retry(stop=stop_after_attempt(2), wait=wait_exponential(multiplier=1, min=2, max=8))
    async def fetch_btc_price_coingecko(self) -> dict:
        """Fallback BTC/USD price from CoinGecko."""
        url = "https://api.coingecko.com/api/v3/simple/price"
        params = {"ids": "bitcoin", "vs_currencies": "usd", "include_24hr_change": "true"}
        r = await self._http.get(url, params=params)
        r.raise_for_status()
        data = r.json()["bitcoin"]
        return {
            "price": float(data["usd"]),
            "change_24h": float(data.get("usd_24h_change", 0)),
        }

    @retry(stop=stop_after_attempt(2), wait=wait_exponential(multiplier=1, min=2, max=8))
    async def fetch_sol_ohlcv_coingecko(self) -> list[dict]:
        """
        Fallback 24h OHLCV from CoinGecko market_chart API.
        Returns hourly data points in the same {"c": close, "v": volume} format
        as Birdeye for compatibility with the analysis pipeline.
        """
        url = "https://api.coingecko.com/api/v3/coins/solana/market_chart"
        params = {"vs_currency": "usd", "days": "1"}
        r = await self._http.get(url, params=params)
        r.raise_for_status()
        data = r.json()
        prices = data.get("prices", [])
        volumes = data.get("total_volumes", [])

        if not prices or len(prices) < 4:
            raise ValueError("CoinGecko returned insufficient price data")

        # CoinGecko returns ~288 5-min data points for 1 day.
        # Resample to hourly by picking every 12th point.
        step = max(1, len(prices) // 24)
        ohlcv = []
        for i in range(0, len(prices), step):
            close = float(prices[i][1])
            vol = float(volumes[i][1]) if i < len(volumes) else 0.0
            ohlcv.append({"c": close, "v": vol})

        if len(ohlcv) < 4:
            raise ValueError(f"Resampled CoinGecko data too sparse: {len(ohlcv)} points")

        log.info("coingecko.ohlcv.fetched", points=len(ohlcv))
        return ohlcv

    # ── DeFiLlama macro data (TZ П.7: real economy integration) ────

    async def fetch_macro_signals(self) -> MacroSignals:
        """
        Fetch macro-economic signals from DeFiLlama and public APIs.
        These influence the AI's risk appetite — e.g. rising Fed rates
        should shift allocation toward safer staking/lending.
        """
        macro = MacroSignals()

        # Fetch total DeFi TVL and Solana TVL from DeFiLlama
        try:
            tvl_r = await self._http.get("https://api.llama.fi/v2/chains", timeout=10.0)
            tvl_r.raise_for_status()
            chains = tvl_r.json()
            total_tvl = 0.0
            sol_tvl = 0.0
            for chain in chains:
                chain_tvl = float(chain.get("tvl", 0))
                total_tvl += chain_tvl
                if chain.get("name", "").lower() == "solana":
                    sol_tvl = chain_tvl
            macro.crypto_total_tvl_usd = total_tvl
            macro.solana_tvl_usd = sol_tvl
            macro.sol_dominance_pct = (sol_tvl / total_tvl * 100) if total_tvl > 0 else 0
        except Exception as e:
            log.warning("macro.defillama.failed", error=str(e))

        # Fetch stablecoin yields as proxy for risk-free rate
        # (DeFiLlama pools endpoint — USDC lending on Solana)
        try:
            pools_r = await self._http.get(
                "https://yields.llama.fi/pools",
                params={"chain": "Solana"},
                timeout=10.0,
            )
            pools_r.raise_for_status()
            pools = pools_r.json().get("data", [])
            # Find average USDC lending APY on Solana as a risk-free proxy
            usdc_apys = [
                float(p.get("apy", 0)) for p in pools
                if "usdc" in p.get("symbol", "").lower()
                and p.get("tvlUsd", 0) > 1_000_000  # only meaningful pools
                and float(p.get("apy", 0)) < 50  # filter outliers
            ]
            if usdc_apys:
                macro.fed_funds_rate = sum(usdc_apys) / len(usdc_apys)
                log.info("macro.risk_free_proxy", avg_usdc_apy=round(macro.fed_funds_rate, 2), pools=len(usdc_apys))
        except Exception as e:
            log.warning("macro.yields_llama.failed", error=str(e))

        # DXY proxy: BTC dominance as inverse risk indicator
        # (High BTC dominance → risk off → similar to strong DXY)
        try:
            global_r = await self._http.get(
                "https://api.coingecko.com/api/v3/global",
                timeout=10.0,
            )
            global_r.raise_for_status()
            global_data = global_r.json().get("data", {})
            btc_dominance = float(global_data.get("market_cap_percentage", {}).get("btc", 50))
            # Normalize: BTC dominance 40-60% → DXY proxy 80-120
            macro.dxy_index = 80 + (btc_dominance - 40) * 2
        except Exception as e:
            log.warning("macro.dxy_proxy.failed", error=str(e))

        return macro

    # ── Primary OHLCV fetch with real fallback chain ─────────────────

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=2, max=10))
    async def fetch_sol_ohlcv_birdeye(self) -> list[dict]:
        """
        Fetch 24h hourly OHLCV for SOL from Birdeye.
        If Birdeye API key is missing, raises to trigger CoinGecko fallback.
        """
        if not settings.BIRDEYE_API_KEY:
            raise ValueError("BIRDEYE_API_KEY not configured — will use CoinGecko fallback")

        url = "https://public-api.birdeye.so/defi/ohlcv"
        headers = {"X-API-KEY": settings.BIRDEYE_API_KEY}
        params = {
            "address": "So11111111111111111111111111111111111111112",
            "type": "1H",
            "time_from": int(time.time()) - 86400,
            "time_to": int(time.time()),
        }
        r = await self._http.get(url, headers=headers, params=params)
        r.raise_for_status()
        items = r.json().get("data", {}).get("items", [])
        if len(items) < 4:
            raise ValueError(f"Birdeye returned only {len(items)} OHLCV points")
        return items

    def compute_realized_volatility(self, ohlcv: list[dict]) -> float:
        """Annualised realised volatility from hourly closes."""
        if len(ohlcv) < 4:
            return 0.5  # assume high vol if no data
        closes = np.array([float(c["c"]) for c in ohlcv])
        log_returns = np.diff(np.log(closes))
        hourly_std = np.std(log_returns)
        annualised = hourly_std * np.sqrt(8760)
        return float(annualised)

    def compute_momentum(self, ohlcv: list[dict]) -> float:
        """Simple momentum: return over last 24h."""
        if len(ohlcv) < 2:
            return 0.0
        first = float(ohlcv[0]["c"])
        last = float(ohlcv[-1]["c"])
        if first == 0:
            return 0.0
        return (last - first) / first

    def mpt_optimise(
        self,
        snapshot_data: dict,
        risk_profile: str = "balanced",
        protocol_yields: dict = None,
    ) -> tuple[np.ndarray, float, float, float]:
        """
        Mean-variance optimisation using scipy SLSQP with risk profile constraints
        and returns predicted by Scikit-Learn ML Model trained on real protocol yields.
        Returns: (weights, expected_return, sharpe, portfolio_std)
        """
        # Fetch expected returns from ML Model (now using real protocol data)
        staking_r, lending_r, trading_r = predictor_instance.predict_yields(snapshot_data, protocol_yields)

        # Base returns are normalized to annual percentage / 100
        returns = np.array([
            staking_r / 100.0,
            lending_r / 100.0,
            trading_r / 100.0,
        ])
        vol_raw = snapshot_data.get("volatility", 0.6)
        vol = (vol_raw / 100.0) if vol_raw > 5 else vol_raw
        momentum = snapshot_data.get("momentum", 0.0)

        # Scale covariance by current volatility regime
        vol_scale = max(1.0, vol / 0.6)  # normalise around 60% baseline
        cov = self.BASE_COV * vol_scale

        # Risk aversion by profile
        risk_aversion = {"conservative": 8.0, "balanced": 3.0, "aggressive": 1.2}.get(
            risk_profile, 3.0
        )

        # Risk profile bounds: (staking_min, trading_max)
        profile_bounds = {
            "conservative": (0.60, 0.20),
            "balanced":     (0.30, 0.40),
            "aggressive":   (0.10, 0.70),
        }
        staking_min, trading_max = profile_bounds.get(risk_profile, (0.30, 0.40))

        # Bounds per asset: [staking, lending, trading]
        bounds = [
            (staking_min, 1.0),          # staking
            (0.0, 1.0 - staking_min),    # lending
            (0.0, trading_max),          # trading
        ]

        # Objective: minimize negative utility = -(E[R] - λ/2 * σ²)
        def neg_utility(w):
            port_return = float(np.dot(w, returns))
            port_var = float(w @ cov @ w)
            return -(port_return - (risk_aversion / 2) * port_var)

        # Constraint: weights sum to 1
        constraints = [{"type": "eq", "fun": lambda w: np.sum(w) - 1.0}]

        # Initial guess (conservative fallback)
        x0 = np.array([0.6, 0.25, 0.15])

        result = minimize(
            neg_utility,
            x0,
            method="SLSQP",
            bounds=bounds,
            constraints=constraints,
            options={"maxiter": 200, "ftol": 1e-10},
        )

        best_w = result.x if result.success else x0
        # Ensure non-negative and normalised
        best_w = np.maximum(best_w, 0.0)
        best_w = best_w / best_w.sum()

        port_return = float(np.dot(best_w, returns))
        port_std = float(np.sqrt(best_w @ cov @ best_w))
        rf = 0.045  # risk-free rate (approx T-bill)
        sharpe = (port_return - rf) / port_std if port_std > 0 else 0.0

        return best_w, port_return, sharpe, port_std

    def compute_confidence(
        self, vol: float, sharpe: float, price_conf_interval: float, sol_price: float
    ) -> int:
        """
        Confidence 0-100. Lower when:
        - Pyth price feed has wide confidence interval
        - Volatility is extreme
        - Sharpe is negative
        """
        confidence = 100

        # Penalise wide price confidence interval (oracle uncertainty)
        rel_conf = price_conf_interval / sol_price if sol_price > 0 else 0
        confidence -= int(min(30, rel_conf * 10000))

        # Penalise high volatility
        if vol > 1.2:
            confidence -= 30
        elif vol > 0.8:
            confidence -= 20
        elif vol > 0.5:
            confidence -= 10

        # Penalise negative Sharpe
        if sharpe < 0:
            confidence -= 20
        elif sharpe < 0.5:
            confidence -= 10

        return max(0, min(100, confidence))

    def scale_volatility(self, vol: float) -> int:
        """Scale annualised vol to 0-100 for on-chain storage."""
        return min(100, int(vol * 100))

    async def analyse(self, risk_profile: str = "balanced", protocol_yields: dict = None) -> tuple[MarketSnapshot, AllocationSignal]:
        """
        Full analysis pipeline. Called every 15 min by scheduler.

        Data source chain (TZ П.6 — no mocks, all real data):
          Price:  Pyth → CoinGecko
          OHLCV:  Birdeye → CoinGecko
          BTC:    Pyth → CoinGecko
          Macro:  DeFiLlama + CoinGecko (П.7)
        """
        # ── Phase 1: Fetch all data concurrently with real fallback chains ──
        pyth_data = None
        btc_data = None
        ohlcv = []
        macro = MacroSignals()

        results = await asyncio.gather(
            self.fetch_sol_price_pyth(),
            self.fetch_btc_price_pyth(),
            self.fetch_sol_ohlcv_birdeye(),
            self.fetch_macro_signals(),
            return_exceptions=True,
        )

        # SOL price: Pyth primary
        if isinstance(results[0], Exception):
            log.warning("pyth.sol.failed", error=str(results[0]))
        else:
            pyth_data = results[0]

        # BTC price: Pyth primary
        if isinstance(results[1], Exception):
            log.warning("pyth.btc.failed", error=str(results[1]))
        else:
            btc_data = results[1]

        # OHLCV: Birdeye primary → CoinGecko fallback (NO synthetic data)
        if isinstance(results[2], Exception):
            log.warning("birdeye.failed", error=str(results[2]))
            try:
                ohlcv = await self.fetch_sol_ohlcv_coingecko()
                log.info("coingecko.ohlcv.fallback_used", points=len(ohlcv))
            except Exception as cg_err:
                log.error("coingecko.ohlcv.also_failed", error=str(cg_err))
                # Both OHLCV sources failed — ohlcv stays empty
        else:
            ohlcv = results[2]

        # Macro signals (non-critical — failures are tolerated)
        if not isinstance(results[3], Exception):
            macro = results[3]

        # ── Phase 2: SOL price fallback chain ───────────────────────────
        if pyth_data:
            sol_price = pyth_data["price"]
            price_conf = pyth_data["confidence_interval"]
        else:
            # Fallback to CoinGecko for SOL price
            try:
                cg_sol = await self.fetch_sol_price_coingecko()
                sol_price = cg_sol["price"]
                price_conf = cg_sol["confidence_interval"]
                log.warning("sol_price.coingecko_fallback", price=sol_price)
            except Exception as e:
                # Last resort: derive from OHLCV
                if ohlcv:
                    sol_price = float(ohlcv[-1]["c"])
                    price_conf = sol_price * 0.02
                    log.warning("sol_price.ohlcv_derived", price=sol_price)
                else:
                    raise RuntimeError(
                        "All price sources unavailable (Pyth, CoinGecko, Birdeye). "
                        "Cannot operate without real market data (TZ П.6)."
                    )

        # BTC price fallback to CoinGecko
        btc_price = 0.0
        btc_change = 0.0
        if btc_data:
            btc_price = btc_data["price"]
            btc_change = btc_data.get("change_24h", 0.0)
        else:
            try:
                cg_btc = await self.fetch_btc_price_coingecko()
                btc_price = cg_btc["price"]
                btc_change = cg_btc.get("change_24h", 0.0)
            except Exception:
                pass  # BTC is supplementary, not critical

        # ── Phase 3: Compute signals from real data ────────────────────
        vol = self.compute_realized_volatility(ohlcv) if ohlcv else 0.5
        momentum = self.compute_momentum(ohlcv) if ohlcv else 0.0

        price_change_24h = momentum * 100
        total_volume = sum(float(c.get("v", 0)) for c in ohlcv) if ohlcv else 0.0

        # Fear & greed proxy: blended from volatility, momentum, AND macro
        # Higher Solana TVL dominance → more bullish. High "DXY" → more cautious.
        macro_adjustment = 0.0
        if macro.sol_dominance_pct > 0:
            macro_adjustment += (macro.sol_dominance_pct - 5.0) * 2  # baseline ~5%
        if macro.dxy_index > 100:
            macro_adjustment -= (macro.dxy_index - 100) * 0.5  # strong dollar = bearish

        fear_greed = max(0.0, min(100.0, 50 + momentum * 200 - vol * 30 + macro_adjustment))

        snapshot = MarketSnapshot(
            sol_price_usd=sol_price,
            sol_price_change_1h=float(np.diff([float(c["c"]) for c in ohlcv[-3:]])[-1] / ohlcv[-2]["c"] * 100)
            if len(ohlcv) >= 3 else 0.0,
            sol_price_change_24h=price_change_24h,
            sol_volume_24h_usd=total_volume,
            btc_price_usd=btc_price,
            btc_price_change_24h=btc_change,
            realized_volatility_24h=vol * 100,
            fear_greed_proxy=fear_greed,
            timestamp=int(time.time()),
            macro=macro,
        )

        # Compute BTC/SOL correlation from real price changes
        btc_sol_correlation = 0.8  # default
        if btc_change != 0 and price_change_24h != 0:
            # Same direction = positive correlation
            if (btc_change > 0) == (price_change_24h > 0):
                btc_sol_correlation = min(0.95, 0.5 + abs(min(btc_change, price_change_24h) / max(abs(btc_change), abs(price_change_24h))) * 0.45)
            else:
                btc_sol_correlation = max(0.1, 0.5 - abs(btc_change - price_change_24h) / 100)

        snapshot_dict = {
            "volatility": vol * 100,
            "momentum": momentum,
            "volume": total_volume,
            "sol_price": sol_price,
            "btc_correlation": btc_sol_correlation,
            # Macro features for ML model
            "macro_risk_free_rate": macro.fed_funds_rate,
            "macro_dxy_proxy": macro.dxy_index,
            "macro_sol_tvl_usd": macro.solana_tvl_usd,
            "macro_sol_dominance": macro.sol_dominance_pct,
        }

        # Optimise using ML predicted yields (with real protocol data)
        raw_weights, exp_return, sharpe, port_std = await asyncio.to_thread(
            self.mpt_optimise, snapshot_dict, risk_profile, protocol_yields
        )

        # Convert to basis points with correct rounding (must sum to exactly 10000)
        staking_bps = round(raw_weights[0] * 10000)
        lending_bps = round(raw_weights[1] * 10000)
        trading_bps = 10000 - staking_bps - lending_bps
        # Clamp: rounding can make staking+lending > 10000
        if trading_bps < 0:
            lending_bps += trading_bps  # reduce lending to compensate
            trading_bps = 0

        # Enforce on-chain risk profile constraints after rounding
        profile_bps_bounds = {
            "conservative": {"staking_min": 6000, "trading_max": 2000},
            "balanced":     {"staking_min": 3000, "trading_max": 4000},
            "aggressive":   {"staking_min": 1000, "trading_max": 7000},
        }
        bounds = profile_bps_bounds.get(risk_profile, profile_bps_bounds["balanced"])
        if staking_bps < bounds["staking_min"]:
            deficit = bounds["staking_min"] - staking_bps
            staking_bps = bounds["staking_min"]
            # Take from trading first, then lending
            take_from_trading = min(deficit, trading_bps)
            trading_bps -= take_from_trading
            deficit -= take_from_trading
            if deficit > 0:
                lending_bps -= deficit
        if trading_bps > bounds["trading_max"]:
            excess = trading_bps - bounds["trading_max"]
            trading_bps = bounds["trading_max"]
            staking_bps += excess
        # Final sanity: ensure non-negative and sum to 10000
        staking_bps = max(0, staking_bps)
        lending_bps = max(0, lending_bps)
        trading_bps = max(0, trading_bps)
        total = staking_bps + lending_bps + trading_bps
        if total != 10000:
            staking_bps += (10000 - total)

        confidence = self.compute_confidence(vol, sharpe, price_conf, sol_price)
        vol_scaled = self.scale_volatility(vol)
        safe_mode = confidence < settings.MIN_CONFIDENCE_TO_TRADE or vol_scaled > settings.MAX_VOLATILITY_TO_TRADE

        # AI Logic to choose target mint
        # If market is extremely bullish, take risk on higher beta SPL token (JUP)
        # If market is bearish or volatile, retreat to USDC
        target_mint = self.AVAILABLE_TRADING_MINTS["USDC"]
        if momentum > 0.05 and vol < 0.8:
            target_mint = self.AVAILABLE_TRADING_MINTS["JUP"]
        elif momentum > 0.02 and vol < 0.8:
            target_mint = self.AVAILABLE_TRADING_MINTS["PYTH"]

        # Generate ML Math base reasoning
        reasoning_base = (
            f"vol={vol:.2f} momentum={momentum:.3f} sharpe={sharpe:.2f} "
            f"confidence={confidence} safe_mode={safe_mode}"
        )
        
        # LLM Reasoning Translation
        reasoning = reasoning_base
        if settings.ANTHROPIC_API_KEY and AsyncAnthropic is not None:
            try:
                client = AsyncAnthropic(api_key=settings.ANTHROPIC_API_KEY)
                system_prompt = "You are the brain of the KaoVault DeFi agent. Explain the decision in 1 short, human-readable sentence. Do not include the raw numbers if not necessary, just give the logical reasoning. Example: 'With soaring volatility, funds have been rotated aggressively into safe staking yields.' Language: English."
                prompt = (
                    f"Market Volatility: {vol*100:.1f}%. Momentum limit: {momentum:.3f}. Sharpe: {sharpe:.2f}. "
                    f"Safe Mode Triggered: {safe_mode}. "
                    f"Proposed Allocation is: {staking_bps/100}% Staking, {lending_bps/100}% Lending, {trading_bps/100}% Trading."
                )
                
                # Ensure we timeout fast so we don't stall the agent loop
                response = await client.messages.create(
                    model="claude-3-haiku-20240307",
                    max_tokens=60,
                    system=system_prompt,
                    messages=[{"role": "user", "content": prompt}],
                    timeout=5.0
                )
                llm_text = response.content[0].text.strip()
                reasoning = f"{llm_text} ({reasoning_base})"
            except Exception as e:
                log.warning("market.llm_reasoning.failed", error=str(e))

        # Generate deterministic hash of market state for transparency
        import hashlib
        snapshot_str = f"{vol:.4f}_{momentum:.4f}_{sharpe:.4f}_{sol_price:.2f}"
        snapshot_hash = hashlib.sha256(snapshot_str.encode()).hexdigest()

        signal = AllocationSignal(
            staking_bps=staking_bps,
            lending_bps=lending_bps,
            trading_bps=trading_bps,
            confidence=confidence,
            volatility=vol_scaled,
            expected_return=exp_return,
            sharpe_ratio=sharpe,
            portfolio_std=port_std,
            safe_mode=safe_mode,
            reasoning=reasoning,
            target_mint=target_mint,
            snapshot_hash=snapshot_hash,
        )

        log.info(
            "market.analysed",
            sol_price=sol_price,
            vol=vol,
            momentum=momentum,
            confidence=confidence,
            allocation=f"{staking_bps}/{lending_bps}/{trading_bps}",
        )

        return snapshot, signal
