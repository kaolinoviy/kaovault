import os
from pydantic_settings import BaseSettings
from typing import Optional


class Settings(BaseSettings):
    # Solana
    RPC_URL: str = "https://api.devnet.solana.com"
    HELIUS_API_KEY: str = ""
    PROGRAM_ID: str = "GG4PP13Emtk3zo9yPS1BghuVr6EjpXU6Qfh9LDid8Sr6"
    AGENT_KEYPAIR_PATH: str = "/home/agent/.config/solana/agent.json"

    # Database — NO default password, must be set in .env
    DATABASE_URL: str = ""

    # API
    API_HOST: str = "0.0.0.0"
    API_PORT: int = 8000
    API_SECRET_KEY: str = ""  # required for /agent/trigger auth
    CORS_ORIGINS: str = "http://localhost:3000"  # comma-separated allowed origins
    ANTHROPIC_API_KEY: str = ""  # For LLM reasoning via Claude
    TG_BOT_TOKEN: str = "PLACEHOLDER_TOKEN_HERE"  # For Telegram notifications

    # Agent behaviour
    DECISION_INTERVAL_SECONDS: int = 900   # 15 min
    MIN_CONFIDENCE_TO_TRADE: int = 60
    MAX_VOLATILITY_TO_TRADE: int = 80
    MAX_CONCURRENT_VAULTS: int = 4
    DECISION_LOG_RETENTION_DAYS: int = 180

    # Market data
    BIRDEYE_API_KEY: str = ""
    JUPITER_API_BASE: str = "https://quote-api.jup.ag/v6"
    PYTH_API_BASE: str = "https://hermes.pyth.network/v2"

    # Pyth Hermes off-chain price feed IDs
    SOL_USD_PRICE_FEED: str = "0xef0d8b6fda2ceba41da15d4095d1da392a0d2f8ed0c6c7bc0f4cfac8c280b56d"
    BTC_USD_PRICE_FEED: str = "0xe62df6c8b4a85fe1a67db44dc12de5db330f7ac66b72dc658afedf0f4a415b43"

    # ── DeFi protocol execution ──────────────────────────────────────
    ENABLE_REAL_CPI: bool = True           # Real DeFi operations (staking/lending/trading) enabled by default
    MAX_SWAP_SLIPPAGE_BPS: int = 100       # 1% max slippage for Jupiter swaps
    MAX_PRICE_IMPACT_PCT: float = 1.0      # reject swaps with > 1% price impact
    MIN_TRADE_LAMPORTS: int = 10_000_000   # minimum 0.01 SOL per DeFi operation
    REBALANCE_THRESHOLD_BPS: int = 500     # rebalance when allocation drifts > 5% from target
    PERFORMANCE_FEE_BPS: int = 1000        # 10% performance fee on realized profit

    # ── Network & CPI execution ─────────────────────────────────────
    SOLANA_NETWORK: str = "devnet"          # "devnet" | "mainnet-beta" — controls protocol addresses
    CPI_MAX_RETRIES: int = 2               # retry count for failed CPI calls
    CPI_CONFIRM_TIMEOUT: float = 30.0      # timeout (seconds) waiting for tx confirmation

    class Config:
        env_file = ".env"
        extra = "ignore"

    def validate_required(self):
        """Call at startup to fail fast on missing config."""
        errors = []
        if not self.DATABASE_URL:
            errors.append("DATABASE_URL is required")
        if not self.API_SECRET_KEY:
            errors.append("API_SECRET_KEY is required")
        if self.MAX_CONCURRENT_VAULTS < 1:
            errors.append("MAX_CONCURRENT_VAULTS must be >= 1")
        if self.DECISION_LOG_RETENTION_DAYS < 1:
            errors.append("DECISION_LOG_RETENTION_DAYS must be >= 1")
        if errors:
            raise ValueError("Missing required configuration:\n  - " + "\n  - ".join(errors))


settings = Settings()

