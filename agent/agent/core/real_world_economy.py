# real-world economy connectors
# tradfi and rwa data integration
import asyncio
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Optional, Dict, List

import httpx
import structlog

from agent.config import settings

log = structlog.get_logger()


@dataclass
class TradfiYield:
    asset_type: str  # "treasury", "corporate_bond", "money_market", etc.
    duration: str  # "3m", "1y", "10y", etc.
    yield_pct: float
    source: str
    timestamp: datetime


@dataclass
class RWAToken:
    symbol: str
    name: str
    asset_type: str  # "real_estate", "commodity", "equity", etc.
    tokenized_value_usd: float
    yield_apy: float
    platform: str  # "Ondo", "Centrifuge", "Maple", etc.
    mint_address: Optional[str] = None  # Solana token mint if applicable


@dataclass
class MacroIndicator:
    name: str
    value: float
    change_pct: float
    country: str
    last_updated: datetime


class RealWorldEconomyConnector:
    """connector to real-world financial data sources."""
    
    def __init__(self):
        self._http = httpx.AsyncClient(timeout=15.0)
        self._cache: Dict[str, any] = {}
        self._cache_ttl = 300  # 5 minutes
    
    async def close(self):
        await self._http.aclose()
    
    async def fetch_us_treasury_yields(self) -> List[TradfiYield]:
        """
        Fetch US Treasury yields from Treasury API or FRED.
        Used as risk-free rate benchmark.
        """
        try:
            # fred api for treasury yields
            if settings.FRED_API_KEY:
                yields = []
                series = {
                    "DGS3MO": "3-month",
                    "DGS6MO": "6-month",
                    "DGS1": "1-year",
                    "DGS2": "2-year",
                    "DGS5": "5-year",
                    "DGS10": "10-year",
                }
                
                for series_id, duration in series.items():
                    try:
                        url = f"https://api.stlouisfed.org/fred/series/observations"
                        params = {
                            "series_id": series_id,
                            "api_key": settings.FRED_API_KEY,
                            "file_type": "json",
                            "limit": 1,
                            "sort_order": "desc",
                        }
                        resp = await self._http.get(url, params=params, timeout=10.0)
                        data = resp.json()
                        
                        if "observations" in data and data["observations"]:
                            val = data["observations"][0]["value"]
                            if val != ".":
                                yields.append(TradfiYield(
                                    asset_type="treasury",
                                    duration=duration,
                                    yield_pct=float(val),
                                    source="FRED",
                                    timestamp=datetime.utcnow(),
                                ))
                    except Exception as e:
                        log.warning("treasury.fetch.failed", series=series_id, error=str(e))
                
                return yields
            else:
                log.warning("treasury.no_api_key")
                return []
        except Exception as e:
            log.error("treasury.yields.failed", error=str(e))
            return []
    
    async def fetch_tokenized_treasuries(self) -> List[RWAToken]:
        """
        Fetch tokenized treasury data from platforms like Ondo, Backed Finance.
        These are tokenized real-world assets on Solana/Ethereum.
        """
        try:
            # ondo finance ousg (tokenized treasuries)
            # this is a placeholder - in production, query their api or on-chain data
            tokens = [
                RWAToken(
                    symbol="OUSG",
                    name="Ondo US Dollar Yield",
                    asset_type="tokenized_treasury",
                    tokenized_value_usd=150_000_000,  # Example TVL
                    yield_apy=5.15,  # Treasury yield minus fees
                    platform="Ondo Finance",
                    mint_address=None,  # Ethereum-based
                ),
                RWAToken(
                    symbol="bIB01",
                    name="Backed iShares $ Treasury Bond 0-1yr",
                    asset_type="tokenized_treasury",
                    tokenized_value_usd=50_000_000,
                    yield_apy=5.25,
                    platform="Backed Finance",
                    mint_address=None,
                ),
            ]
            return tokens
        except Exception as e:
            log.error("tokenized.treasuries.failed", error=str(e))
            return []
    
    async def fetch_macro_indicators(self) -> List[MacroIndicator]:
        """
        Fetch key macroeconomic indicators.
        These influence crypto market sentiment and yield opportunities.
        """
        try:
            indicators = []
            
            # cpi data from fred
            if settings.FRED_API_KEY:
                try:
                    url = "https://api.stlouisfed.org/fred/series/observations"
                    # cpiaucsl = consumer price index for all urban consumers
                    resp = await self._http.get(
                        url,
                        params={
                            "series_id": "CPIAUCSL",
                            "api_key": settings.FRED_API_KEY,
                            "file_type": "json",
                            "limit": 2,
                            "sort_order": "desc",
                        },
                        timeout=10.0,
                    )
                    data = resp.json()
                    
                    if "observations" in data and len(data["observations"]) >= 2:
                        current = float(data["observations"][0]["value"])
                        previous = float(data["observations"][1]["value"])
                        change = ((current - previous) / previous) * 100
                        
                        indicators.append(MacroIndicator(
                            name="CPI (Inflation)",
                            value=current,
                            change_pct=change,
                            country="US",
                            last_updated=datetime.utcnow(),
                        ))
                except Exception as e:
                    log.warning("macro.cpi.failed", error=str(e))
            
            # add fed funds rate if available
            fed_data = await self._fetch_fed_funds_rate()
            if fed_data:
                indicators.append(fed_data)
            
            return indicators
        except Exception as e:
            log.error("macro.indicators.failed", error=str(e))
            return []
    
    async def _fetch_fed_funds_rate(self) -> Optional[MacroIndicator]:
        """Fetch current Federal Funds Rate."""
        try:
            if not settings.FRED_API_KEY:
                return None
            
            url = "https://api.stlouisfed.org/fred/series/observations"
            resp = await self._http.get(
                url,
                params={
                    "series_id": "DFF",  # Federal Funds Effective Rate
                    "api_key": settings.FRED_API_KEY,
                    "file_type": "json",
                    "limit": 1,
                    "sort_order": "desc",
                },
                timeout=10.0,
            )
            data = resp.json()
            
            if "observations" in data and data["observations"]:
                val = data["observations"][0]["value"]
                return MacroIndicator(
                    name="Fed Funds Rate",
                    value=float(val),
                    change_pct=0,  # Would need historical comparison
                    country="US",
                    last_updated=datetime.utcnow(),
                )
            return None
        except Exception as e:
            log.warning("fed.funds.failed", error=str(e))
            return None
    
    async def get_real_world_yield_comparison(self) -> Dict:
        """get yield comparison between defi and tradfi."""
        treasury_yields = await self.fetch_us_treasury_yields()
        tokenized_assets = await self.fetch_tokenized_treasuries()
        macro = await self.fetch_macro_indicators()
        
        # find best traditional yield (10-year treasury benchmark)
        benchmark_yield = 4.5  # Default fallback
        for y in treasury_yields:
            if y.duration == "10-year":
                benchmark_yield = y.yield_pct
                break
        
        fed_rate = 5.25  # Default fallback
        for m in macro:
            if m.name == "Fed Funds Rate":
                fed_rate = m.value
                break
        
        return {
            "timestamp": datetime.utcnow().isoformat(),
            "tradfi": {
                "benchmark_yield_pct": benchmark_yield,
                "fed_funds_rate_pct": fed_rate,
                "treasury_yields": [
                    {"duration": y.duration, "yield_pct": y.yield_pct}
                    for y in treasury_yields
                ],
            },
            "tokenized_rwa": [
                {
                    "symbol": t.symbol,
                    "name": t.name,
                    "platform": t.platform,
                    "yield_apy": t.yield_apy,
                    "tvl_usd": t.tokenized_value_usd,
                }
                for t in tokenized_assets
            ],
            "macro_indicators": [
                {
                    "name": m.name,
                    "value": m.value,
                    "change_pct": m.change_pct,
                }
                for m in macro
            ],
            "comparison": {
                "defi_premium": "Variable - check /benchmarks endpoint",
                "risk_free_rate": fed_rate,
                "inflation_expectation": next((m.value for m in macro if m.name == "CPI (Inflation)"), None),
            },
        }


# global connector instance
real_world_connector = RealWorldEconomyConnector()
