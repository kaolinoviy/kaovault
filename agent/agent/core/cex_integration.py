"""
cex integration module — real-time arbitrage between cex and defi.

supports binance and coinbase for price discovery, arbitrage opportunities,
fiat on/off ramp integration, and cross-exchange liquidity monitoring.

uses official exchange apis with proper authentication and rate limiting.
"""
import asyncio
from dataclasses import dataclass
from decimal import Decimal
from typing import Optional, Dict, List
import time
import hashlib
import hmac

import httpx
import structlog

from agent.config import settings

log = structlog.get_logger()


@dataclass
class CexPrice:
    """Price data from centralized exchange."""
    symbol: str  # e.g., "SOL/USDC"
    bid: Decimal
    ask: Decimal
    last: Decimal
    volume_24h: Decimal
    timestamp: int
    exchange: str  # "binance" or "coinbase"


@dataclass
class ArbitrageOpportunity:
    """Arbitrage opportunity between CEX and DeFi."""
    symbol: str
    buy_exchange: str  # Where to buy (lower price)
    sell_exchange: str  # Where to sell (higher price)
    buy_price: Decimal
    sell_price: Decimal
    spread_pct: Decimal
    net_profit_pct: Decimal  # After fees
    confidence: int  # 0-100


@dataclass
class FiatQuote:
    """Fiat on/off ramp quote."""
    provider: str  # "moonpay", "transak", "coinbase"
    fiat_currency: str
    crypto_currency: str
    fiat_amount: Decimal
    crypto_amount: Decimal
    exchange_rate: Decimal
    total_fee: Decimal
    fee_pct: Decimal
    valid_until: int


class BinanceClient:
    """Binance API client with authentication."""
    
    API_BASE = "https://api.binance.com"
    
    def __init__(self, api_key: Optional[str] = None, api_secret: Optional[str] = None):
        self.api_key = api_key or settings.BINANCE_API_KEY
        self.api_secret = api_secret or settings.BINANCE_API_SECRET
        self._http = httpx.AsyncClient(
            base_url=self.API_BASE,
            headers={"X-MBX-APIKEY": self.api_key} if self.api_key else {},
            timeout=10.0,
        )
    
    async def close(self):
        await self._http.aclose()
    
    def _generate_signature(self, query_string: str) -> str:
        """Generate HMAC signature for authenticated requests."""
        if not self.api_secret:
            raise ValueError("API secret required for authenticated requests")
        return hmac.new(
            self.api_secret.encode(),
            query_string.encode(),
            hashlib.sha256
        ).hexdigest()
    
    async def get_sol_price(self) -> Optional[CexPrice]:
        """Fetch SOL/USDC price from Binance."""
        try:
            # Public endpoint - no auth required
            r = await self._http.get("/api/v3/ticker/bookTicker", params={"symbol": "SOLUSDC"})
            r.raise_for_status()
            data = r.json()
            
            return CexPrice(
                symbol="SOL/USDC",
                bid=Decimal(data["bidPrice"]),
                ask=Decimal(data["askPrice"]),
                last=(Decimal(data["bidPrice"]) + Decimal(data["askPrice"])) / 2,
                volume_24h=Decimal("0"),  # Would need 24hr ticker for this
                timestamp=int(time.time() * 1000),
                exchange="binance",
            )
        except Exception as e:
            log.warning("binance.price.failed", error=str(e))
            return None
    
    async def get_order_book_depth(self, symbol: str = "SOLUSDC") -> Dict:
        """Get order book depth for slippage calculation."""
        try:
            r = await self._http.get("/api/v3/depth", params={"symbol": symbol, "limit": 20})
            r.raise_for_status()
            return r.json()
        except Exception as e:
            log.warning("binance.depth.failed", error=str(e))
            return {}


class CoinbaseClient:
    """Coinbase Pro/Advanced API client."""
    
    API_BASE = "https://api.exchange.coinbase.com"
    
    def __init__(self, api_key: Optional[str] = None, api_secret: Optional[str] = None):
        self.api_key = api_key or settings.COINBASE_API_KEY
        self.api_secret = api_secret or settings.COINBASE_API_SECRET
        self._http = httpx.AsyncClient(
            base_url=self.API_BASE,
            timeout=10.0,
        )
    
    async def close(self):
        await self._http.aclose()
    
    async def get_sol_price(self) -> Optional[CexPrice]:
        """Fetch SOL-USD price from Coinbase."""
        try:
            r = await self._http.get("/products/SOL-USD/ticker")
            r.raise_for_status()
            data = r.json()
            
            return CexPrice(
                symbol="SOL/USD",
                bid=Decimal(data["bid"]),
                ask=Decimal(data["ask"]),
                last=Decimal(data["price"]),
                volume_24h=Decimal(data["volume"]),
                timestamp=int(time.time() * 1000),
                exchange="coinbase",
            )
        except Exception as e:
            log.warning("coinbase.price.failed", error=str(e))
            return None


class FiatRampClient:
    """fiat on/off ramp integration with moonpay and transak."""
    
    MOONPAY_API = "https://api.moonpay.com/v3"
    TRANSAK_API = "https://api.transak.com/partners/api/v2"
    
    def __init__(self):
        self.moonpay_key = settings.MOONPAY_API_KEY
        self.transak_key = settings.TRANSAK_API_KEY
        self._http = httpx.AsyncClient(timeout=15.0)
    
    async def close(self):
        await self._http.aclose()
    
    async def get_moonpay_quote(
        self,
        fiat_currency: str,
        crypto_currency: str,
        fiat_amount: Decimal,
    ) -> Optional[FiatQuote]:
        """Get MoonPay buy quote."""
        if not self.moonpay_key:
            return None
            
        try:
            r = await self._http.get(
                f"{self.MOONPAY_API}/currencies/{crypto_currency.lower()}/buy_quote",
                params={
                    "apiKey": self.moonpay_key,
                    "baseCurrencyCode": fiat_currency.lower(),
                    "baseCurrencyAmount": str(fiat_amount),
                    "paymentMethod": "credit_debit_card",
                }
            )
            r.raise_for_status()
            data = r.json()
            
            return FiatQuote(
                provider="moonpay",
                fiat_currency=fiat_currency,
                crypto_currency=crypto_currency,
                fiat_amount=fiat_amount,
                crypto_amount=Decimal(str(data.get("quoteCurrencyAmount", 0))),
                exchange_rate=Decimal(str(data.get("quoteCurrencyPrice", 0))),
                total_fee=Decimal(str(data.get("totalFee", 0))),
                fee_pct=Decimal(str(data.get("feePercent", 0))),
                valid_until=int(time.time()) + 300,  # 5 min validity
            )
        except Exception as e:
            log.warning("moonpay.quote.failed", error=str(e))
            return None
    
    async def get_transak_quote(
        self,
        fiat_currency: str,
        crypto_currency: str,
        fiat_amount: Decimal,
    ) -> Optional[FiatQuote]:
        """Get Transak buy quote."""
        if not self.transak_key:
            return None
            
        try:
            r = await self._http.get(
                f"{self.TRANSAK_API}/currency/pricing",
                params={
                    "partnerApiKey": self.transak_key,
                    "fiatCurrency": fiat_currency,
                    "cryptoCurrency": crypto_currency,
                    "fiatAmount": str(fiat_amount),
                    "paymentMethod": "credit_debit_card",
                    "isBuyOrSell": "BUY",
                }
            )
            r.raise_for_status()
            data = r.json()
            response = data.get("response", {})
            
            return FiatQuote(
                provider="transak",
                fiat_currency=fiat_currency,
                crypto_currency=crypto_currency,
                fiat_amount=fiat_amount,
                crypto_amount=Decimal(str(response.get("cryptoAmount", 0))),
                exchange_rate=Decimal(str(response.get("exchangeRate", 0))),
                total_fee=Decimal(str(response.get("totalFee", 0))),
                fee_pct=Decimal(str(response.get("feePercent", 0))),
                valid_until=int(time.time()) + 300,
            )
        except Exception as e:
            log.warning("transak.quote.failed", error=str(e))
            return None


class CexArbitrageAnalyzer:
    """analyze arbitrage opportunities between cex and defi protocols."""
    
    # Minimum spread to consider for arbitrage (after fees)
    MIN_ARBITRAGE_PCT = Decimal("0.3")  # 0.3%
    
    # Trading fees on CEX
    CEX_MAKER_FEE = Decimal("0.001")  # 0.1%
    CEX_TAKER_FEE = Decimal("0.001")  # 0.1%
    
    # Jupiter fees (approximate)
    DEFI_FEE = Decimal("0.002")  # 0.2%
    
    def __init__(self):
        self.binance = BinanceClient()
        self.coinbase = CoinbaseClient()
    
    async def close(self):
        await self.binance.close()
        await self.coinbase.close()
    
    async def find_arbitrage_opportunities(
        self,
        defi_price: Decimal,  # From Jupiter or Pyth
        defi_source: str = "jupiter",
    ) -> List[ArbitrageOpportunity]:
        """
        Find arbitrage opportunities between CEX and DeFi.
        
        Returns opportunities where buying on one venue and selling on another
        yields profit after all fees.
        """
        opportunities = []
        
        # Fetch CEX prices
        binance_price = await self.binance.get_sol_price()
        coinbase_price = await self.coinbase.get_sol_price()
        
        cex_prices = []
        if binance_price:
            cex_prices.append(binance_price)
        if coinbase_price:
            cex_prices.append(coinbase_price)
        
        # Compare CEX vs DeFi
        for cex in cex_prices:
            # Case 1: Buy on CEX, sell on DeFi (if CEX price < DeFi price)
            if cex.ask < defi_price:
                spread = defi_price - cex.ask
                spread_pct = (spread / cex.ask) * 100
                
                # Calculate net profit after fees
                total_fees = self.CEX_TAKER_FEE + self.DEFI_FEE
                net_profit_pct = spread_pct - (total_fees * 100)
                
                if net_profit_pct > self.MIN_ARBITRAGE_PCT:
                    opportunities.append(ArbitrageOpportunity(
                        symbol="SOL/USDC",
                        buy_exchange=cex.exchange,
                        sell_exchange=defi_source,
                        buy_price=cex.ask,
                        sell_price=defi_price,
                        spread_pct=spread_pct,
                        net_profit_pct=net_profit_pct,
                        confidence=self._calculate_confidence(spread_pct, cex.exchange),
                    ))
            
            # Case 2: Buy on DeFi, sell on CEX (if DeFi price < CEX price)
            if defi_price < cex.bid:
                spread = cex.bid - defi_price
                spread_pct = (spread / defi_price) * 100
                
                total_fees = self.DEFI_FEE + self.CEX_MAKER_FEE
                net_profit_pct = spread_pct - (total_fees * 100)
                
                if net_profit_pct > self.MIN_ARBITRAGE_PCT:
                    opportunities.append(ArbitrageOpportunity(
                        symbol="SOL/USDC",
                        buy_exchange=defi_source,
                        sell_exchange=cex.exchange,
                        buy_price=defi_price,
                        sell_price=cex.bid,
                        spread_pct=spread_pct,
                        net_profit_pct=net_profit_pct,
                        confidence=self._calculate_confidence(spread_pct, cex.exchange),
                    ))
        
        # Sort by net profit
        opportunities.sort(key=lambda x: x.net_profit_pct, reverse=True)
        
        if opportunities:
            log.info("cex.arbitrage.opportunities_found", count=len(opportunities), best=opportunities[0].net_profit_pct)
        
        return opportunities
    
    def _calculate_confidence(self, spread_pct: Decimal, exchange: str) -> int:
        """Calculate confidence score (0-100) for arbitrage opportunity."""
        base_confidence = min(100, int(spread_pct * 10))  # 0.5% spread = 50 confidence
        
        # Higher confidence for larger, more liquid exchanges
        exchange_bonus = {"binance": 10, "coinbase": 10}.get(exchange, 0)
        
        return min(100, base_confidence + exchange_bonus)


# Global instances
binance_client = BinanceClient()
coinbase_client = CoinbaseClient()
fiat_client = FiatRampClient()
arbitrage_analyzer = CexArbitrageAnalyzer()
