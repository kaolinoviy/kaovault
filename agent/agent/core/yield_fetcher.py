"""
Fetches real-time and historical yield/APY data from Solana DeFi protocols.
Sources:
  - Marinade Finance API  → liquid staking APY
  - marginfi API          → lending/borrowing rates
  - Kamino Finance API    → lending rates
  - Jupiter               → swap volume & fee APY proxy

Data is persisted to CSV for ML model training on real protocol yields.
"""
import asyncio
import csv
import time
from dataclasses import dataclass, asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

import httpx
import structlog
from tenacity import retry, stop_after_attempt, wait_exponential

log = structlog.get_logger()


@dataclass
class ProtocolYields:
    """Snapshot of real-time yields across all integrated protocols."""
    timestamp: int
    # Marinade liquid staking
    marinade_apy: float           # e.g. 7.2 = 7.2%
    marinade_tvl_sol: float       # total SOL staked
    marinade_msol_price: float    # mSOL/SOL exchange rate
    # marginfi lending
    marginfi_sol_supply_apy: float
    marginfi_usdc_supply_apy: float
    marginfi_sol_borrow_apy: float
    marginfi_sol_utilization: float  # 0-1
    # Kamino lending
    kamino_sol_supply_apy: float
    kamino_usdc_supply_apy: float
    kamino_sol_utilization: float
    # Jupiter trading volume (proxy for trading opportunity)
    jupiter_24h_volume_usd: float
    jupiter_sol_usdc_price_impact_bps: float  # for 1 SOL swap


YIELD_HISTORY_DIR = Path("data/yields")
YIELD_HISTORY_PATH = YIELD_HISTORY_DIR / "protocol_yields.csv"

YIELD_FIELDS = [
    "timestamp", "datetime",
    "marinade_apy", "marinade_tvl_sol", "marinade_msol_price",
    "marginfi_sol_supply_apy", "marginfi_usdc_supply_apy",
    "marginfi_sol_borrow_apy", "marginfi_sol_utilization",
    "kamino_sol_supply_apy", "kamino_usdc_supply_apy", "kamino_sol_utilization",
    "jupiter_24h_volume_usd", "jupiter_sol_usdc_price_impact_bps",
]


class YieldFetcher:
    """
    Pulls real yield data from Solana DeFi protocol APIs.
    All methods are resilient — return None/defaults on failure
    so one API being down doesn't break the entire pipeline.
    """

    # ── API endpoints ────────────────────────────────────────────────
    MARINADE_STATS_URL = "https://api.marinade.finance/msol/apy/30d"
    MARINADE_TVL_URL = "https://api.marinade.finance/tlv"
    MARINADE_PRICE_URL = "https://api.marinade.finance/msol/price_sol"

    MARGINFI_API_URL = "https://storage.googleapis.com/mrgn-public/mrgn-bank-metadata-cache.json"

    KAMINO_API_URL = "https://api.hubbleprotocol.io/v2/kamino-market/mainnet/metrics"

    JUPITER_STATS_URL = "https://stats.jup.ag/info/day"
    JUPITER_PRICE_URL = "https://price.jup.ag/v6/price"
    JUPITER_QUOTE_URL = "https://quote-api.jup.ag/v6/quote"

    # SOL and USDC mint addresses (mainnet)
    SOL_MINT = "So11111111111111111111111111111111111111112"
    USDC_MINT = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"
    MSOL_MINT = "mSoLzYCxHdYgdzU16g5QSh3i5K3z3KZK7ytfqcJm7So"

    def __init__(self):
        self._http = httpx.AsyncClient(timeout=20.0)
        YIELD_HISTORY_DIR.mkdir(parents=True, exist_ok=True)

    async def close(self):
        await self._http.aclose()

    # ── Marinade ─────────────────────────────────────────────────────

    @retry(stop=stop_after_attempt(2), wait=wait_exponential(min=1, max=5))
    async def fetch_marinade_apy(self) -> Optional[float]:
        """Fetch 30-day average APY from Marinade Finance."""
        try:
            r = await self._http.get(self.MARINADE_STATS_URL)
            r.raise_for_status()
            data = r.json()
            # API returns decimal (e.g. 0.072 for 7.2%)
            apy = float(data) * 100 if isinstance(data, (int, float)) else float(data.get("value", data.get("apy", 0))) * 100
            return apy
        except Exception as e:
            log.warning("yield.marinade.apy.failed", error=str(e))
            return None

    @retry(stop=stop_after_attempt(2), wait=wait_exponential(min=1, max=5))
    async def fetch_marinade_tvl(self) -> Optional[float]:
        """Fetch total SOL staked in Marinade."""
        try:
            r = await self._http.get(self.MARINADE_TVL_URL)
            r.raise_for_status()
            data = r.json()
            tvl = float(data) if isinstance(data, (int, float)) else float(data.get("total_sol", 0))
            return tvl
        except Exception as e:
            log.warning("yield.marinade.tvl.failed", error=str(e))
            return None

    @retry(stop=stop_after_attempt(2), wait=wait_exponential(min=1, max=5))
    async def fetch_marinade_msol_price(self) -> Optional[float]:
        """Fetch mSOL/SOL exchange rate."""
        try:
            r = await self._http.get(self.MARINADE_PRICE_URL)
            r.raise_for_status()
            data = r.json()
            price = float(data) if isinstance(data, (int, float)) else float(data.get("value", data.get("price", 1.0)))
            return price
        except Exception as e:
            log.warning("yield.marinade.price.failed", error=str(e))
            return None

    # ── marginfi ─────────────────────────────────────────────────────

    @retry(stop=stop_after_attempt(2), wait=wait_exponential(min=1, max=5))
    async def fetch_marginfi_rates(self) -> dict:
        """
        Fetch lending/borrowing rates from marginfi bank metadata cache.
        Returns dict with SOL and USDC supply/borrow APYs.
        """
        result = {
            "sol_supply_apy": 0.0,
            "usdc_supply_apy": 0.0,
            "sol_borrow_apy": 0.0,
            "sol_utilization": 0.0,
        }
        try:
            r = await self._http.get(self.MARGINFI_API_URL)
            r.raise_for_status()
            banks = r.json()

            for bank in banks:
                mint = bank.get("mint", "")
                if mint == self.SOL_MINT:
                    result["sol_supply_apy"] = float(bank.get("lendingRate", 0)) * 100
                    result["sol_borrow_apy"] = float(bank.get("borrowingRate", 0)) * 100
                    total_deposits = float(bank.get("totalDeposits", 1))
                    total_borrows = float(bank.get("totalBorrows", 0))
                    result["sol_utilization"] = total_borrows / total_deposits if total_deposits > 0 else 0.0
                elif mint == self.USDC_MINT:
                    result["usdc_supply_apy"] = float(bank.get("lendingRate", 0)) * 100

            return result
        except Exception as e:
            log.warning("yield.marginfi.failed", error=str(e))
            return result

    # ── Kamino ───────────────────────────────────────────────────────

    @retry(stop=stop_after_attempt(2), wait=wait_exponential(min=1, max=5))
    async def fetch_kamino_rates(self) -> dict:
        """
        Fetch lending rates from Kamino (Hubble Protocol) API.
        """
        result = {
            "sol_supply_apy": 0.0,
            "usdc_supply_apy": 0.0,
            "sol_utilization": 0.0,
        }
        try:
            r = await self._http.get(self.KAMINO_API_URL)
            r.raise_for_status()
            data = r.json()

            reserves = data.get("reserves", []) if isinstance(data, dict) else data
            for reserve in reserves:
                token = reserve.get("symbol", "").upper()
                if token == "SOL":
                    result["sol_supply_apy"] = float(reserve.get("supplyApy", reserve.get("supply_apy", 0))) * 100
                    total = float(reserve.get("totalSupply", reserve.get("total_supply", 1)))
                    borrowed = float(reserve.get("totalBorrow", reserve.get("total_borrow", 0)))
                    result["sol_utilization"] = borrowed / total if total > 0 else 0.0
                elif token == "USDC":
                    result["usdc_supply_apy"] = float(reserve.get("supplyApy", reserve.get("supply_apy", 0))) * 100

            return result
        except Exception as e:
            log.warning("yield.kamino.failed", error=str(e))
            return result

    # ── Jupiter ──────────────────────────────────────────────────────

    @retry(stop=stop_after_attempt(2), wait=wait_exponential(min=1, max=5))
    async def fetch_jupiter_volume(self) -> Optional[float]:
        """Fetch 24h trading volume from Jupiter stats."""
        try:
            r = await self._http.get(self.JUPITER_STATS_URL)
            r.raise_for_status()
            data = r.json()
            volume = float(data.get("lastXVolumeInUSD", data.get("volume", 0)))
            return volume
        except Exception as e:
            log.warning("yield.jupiter.volume.failed", error=str(e))
            return None

    @retry(stop=stop_after_attempt(2), wait=wait_exponential(min=1, max=5))
    async def fetch_jupiter_price_impact(self, amount_lamports: int = 1_000_000_000) -> Optional[float]:
        """
        Fetch price impact for a 1 SOL → USDC swap via Jupiter quote API.
        Returns price impact in basis points.
        """
        try:
            params = {
                "inputMint": self.SOL_MINT,
                "outputMint": self.USDC_MINT,
                "amount": str(amount_lamports),
                "slippageBps": "50",
            }
            r = await self._http.get(self.JUPITER_QUOTE_URL, params=params)
            r.raise_for_status()
            data = r.json()
            impact = float(data.get("priceImpactPct", "0")) * 10000  # convert to bps
            return abs(impact)
        except Exception as e:
            log.warning("yield.jupiter.impact.failed", error=str(e))
            return None

    # ── Aggregate ────────────────────────────────────────────────────

    async def fetch_all_yields(self) -> ProtocolYields:
        """
        Fetch yields from all protocols concurrently.
        Each source is independent — one failure doesn't block others.
        """
        results = await asyncio.gather(
            self.fetch_marinade_apy(),
            self.fetch_marinade_tvl(),
            self.fetch_marinade_msol_price(),
            self.fetch_marginfi_rates(),
            self.fetch_kamino_rates(),
            self.fetch_jupiter_volume(),
            self.fetch_jupiter_price_impact(),
            return_exceptions=True,
        )

        def _safe(val, default=0.0):
            if isinstance(val, Exception) or val is None:
                return default
            return val

        def _safe_dict(val, default: dict) -> dict:
            """Return val if it's a valid dict with expected keys, otherwise default."""
            if isinstance(val, Exception) or val is None or not isinstance(val, dict):
                return default
            # Ensure all expected keys exist
            return {k: val.get(k, v) for k, v in default.items()}

        marinade_apy = _safe(results[0], 6.8)
        marinade_tvl = _safe(results[1], 0.0)
        marinade_msol_price = _safe(results[2], 1.0)
        marginfi = _safe_dict(results[3], {"sol_supply_apy": 0, "usdc_supply_apy": 0, "sol_borrow_apy": 0, "sol_utilization": 0})
        kamino = _safe_dict(results[4], {"sol_supply_apy": 0, "usdc_supply_apy": 0, "sol_utilization": 0})
        jup_volume = _safe(results[5], 0.0)
        jup_impact = _safe(results[6], 0.0)

        yields = ProtocolYields(
            timestamp=int(time.time()),
            marinade_apy=marinade_apy,
            marinade_tvl_sol=marinade_tvl,
            marinade_msol_price=marinade_msol_price,
            marginfi_sol_supply_apy=marginfi["sol_supply_apy"],
            marginfi_usdc_supply_apy=marginfi["usdc_supply_apy"],
            marginfi_sol_borrow_apy=marginfi["sol_borrow_apy"],
            marginfi_sol_utilization=marginfi["sol_utilization"],
            kamino_sol_supply_apy=kamino["sol_supply_apy"],
            kamino_usdc_supply_apy=kamino["usdc_supply_apy"],
            kamino_sol_utilization=kamino["sol_utilization"],
            jupiter_24h_volume_usd=jup_volume,
            jupiter_sol_usdc_price_impact_bps=jup_impact,
        )

        log.info(
            "yield.fetched",
            marinade_apy=yields.marinade_apy,
            marginfi_sol=yields.marginfi_sol_supply_apy,
            kamino_sol=yields.kamino_sol_supply_apy,
            jup_vol=yields.jupiter_24h_volume_usd,
        )

        return yields

    def persist_yields(self, yields: ProtocolYields):
        """Append yield snapshot to CSV history for ML training."""
        try:
            file_exists = YIELD_HISTORY_PATH.exists()
            row = asdict(yields)
            row["datetime"] = datetime.fromtimestamp(yields.timestamp, tz=timezone.utc).isoformat()

            with open(YIELD_HISTORY_PATH, "a", newline="") as f:
                writer = csv.DictWriter(f, fieldnames=YIELD_FIELDS)
                if not file_exists:
                    writer.writeheader()
                writer.writerow(row)
        except Exception as e:
            log.warning("yield.persist.failed", error=str(e))

    def load_yield_history(self, max_rows: int = 10000) -> list[dict]:
        """Load historical yield data for ML training."""
        if not YIELD_HISTORY_PATH.exists():
            return []
        try:
            rows = []
            with open(YIELD_HISTORY_PATH, "r") as f:
                reader = csv.DictReader(f)
                for row in reader:
                    rows.append({k: float(v) if k != "datetime" else v for k, v in row.items()})
            return rows[-max_rows:]
        except Exception as e:
            log.warning("yield.load.failed", error=str(e))
            return []

    def get_best_lending_rate(self, yields: ProtocolYields) -> tuple[str, float]:
        """
        Compare marginfi vs Kamino SOL lending rates and return the best.
        Returns (protocol_name, apy).
        """
        candidates = [
            ("marginfi", yields.marginfi_sol_supply_apy),
            ("kamino", yields.kamino_sol_supply_apy),
        ]
        best = max(candidates, key=lambda x: x[1])
        return best
