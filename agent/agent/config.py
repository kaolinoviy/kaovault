import os
from pydantic_settings import BaseSettings
from pydantic import model_validator
from typing import Optional


class Settings(BaseSettings):
    RPC_URL: str = "https://api.devnet.solana.com"
    HELIUS_API_KEY: str = ""
    PROGRAM_ID: str = "7ecQJ2tCBJ72wNswxjdexWoin2p3nu7y4totC2Ve3SsX"
    AGENT_KEYPAIR_PATH: str = "/home/agent/.config/solana/agent.json"

    DATABASE_URL: str = ""  

    API_HOST: str = "0.0.0.0"
    API_PORT: int = 8000
    API_SECRET_KEY: str = ""  
    CORS_ORIGINS: str = "http://localhost:3000"  
    ANTHROPIC_API_KEY: str = ""  
    TG_BOT_TOKEN: str = "PLACEHOLDER_TOKEN_HERE"
    PINATA_JWT: str = ""  # ipfs pinning for audit logs

    # agent behaviour
    DECISION_INTERVAL_SECONDS: int = 900   # 15 min
    MIN_CONFIDENCE_TO_TRADE: int = 60
    MAX_VOLATILITY_TO_TRADE: int = 80
    MAX_CONCURRENT_VAULTS: int = 4
    DECISION_LOG_RETENTION_DAYS: int = 180

    # market data
    BIRDEYE_API_KEY: str = ""
    JUPITER_API_BASE: str = "https://quote-api.jup.ag/v6"
    PYTH_API_BASE: str = "https://hermes.pyth.network/v2"
    FRED_API_KEY: str = ""  # Federal Reserve Economic Data — https://fred.stlouisfed.org/docs/api/api_key.html

    # pyth hermes off-chain price feed ids
    SOL_USD_PRICE_FEED: str = "0xef0d8b6fda2ceba41da15d4095d1da392a0d2f8ed0c6c7bc0f4cfac8c280b56d"
    BTC_USD_PRICE_FEED: str = "0xe62df6c8b4a85fe1a67db44dc12de5db330f7ac66b72dc658afedf0f4a415b43"

    # defi execution
    ENABLE_REAL_CPI: bool = True
    MAX_SWAP_SLIPPAGE_BPS: int = 100       # 1%
    MAX_PRICE_IMPACT_PCT: float = 1.0      # reject above 1%
    MIN_TRADE_LAMPORTS: int = 10_000_000   # 0.01 sol min
    REBALANCE_THRESHOLD_BPS: int = 500     # rebalance if drift > 5%
    PERFORMANCE_FEE_BPS: int = 1000        # 10%

    SOLANA_NETWORK: str = "devnet"          # devnet | mainnet-beta
    CPI_MAX_RETRIES: int = 2
    CPI_CONFIRM_TIMEOUT: float = 30.0      # seconds

    # cex
    BINANCE_API_KEY: str = ""
    BINANCE_API_SECRET: str = ""
    COINBASE_API_KEY: str = ""
    COINBASE_API_SECRET: str = ""
    ENABLE_CEX_ARBITRAGE: bool = True
    MIN_ARBITRAGE_SPREAD_PCT: float = 0.3

    # tradfi
    PLAID_CLIENT_ID: str = ""
    PLAID_SECRET: str = ""
    PLAID_PUBLIC_KEY: str = ""
    ALPACA_API_KEY: str = ""
    ALPACA_SECRET_KEY: str = ""
    IBKR_API_KEY: str = ""
    STRIPE_SECRET_KEY: str = ""
    ENABLE_TRADFI: bool = True
    
    # rwa
    ONDO_API_KEY: str = ""
    REALT_API_KEY: str = ""
    CENTRIFUGE_API_KEY: str = ""
    MAPLE_API_KEY: str = ""
    ENABLE_RWA: bool = True
    RWA_MAX_ALLOCATION_BPS: int = 2000        # 20% max
    
    # hsm / key management
    HSM_PROVIDER: str = "file_fallback"  # vault | aws_kms | gcp_kms | azure_keyvault | file_fallback
    HSM_KEY_ID: str = ""
    
    VAULT_ADDR: str = ""
    VAULT_TOKEN: str = ""
    VAULT_TLS_VERIFY: bool = True
    
    AWS_REGION: str = "us-east-1"
    AWS_KMS_KEY_ID: str = ""
    AWS_ACCESS_KEY_ID: str = ""
    AWS_SECRET_ACCESS_KEY: str = ""
    
    GCP_PROJECT_ID: str = ""
    GCP_LOCATION: str = "us-central1"
    GCP_KEY_RING: str = ""
    GCP_KEY_NAME: str = ""
    
    AZURE_VAULT_NAME: str = ""
    AZURE_TENANT_ID: str = ""
    AZURE_CLIENT_ID: str = ""
    AZURE_CLIENT_SECRET: str = ""

    @model_validator(mode='after')
    def enforce_network_safety(self) -> 'Settings':
        # marinade/marginfi/kamino don't have devnet deployments
        if self.SOLANA_NETWORK != "mainnet-beta" and self.ENABLE_REAL_CPI:
            object.__setattr__(self, 'ENABLE_REAL_CPI', False)
        return self

    class Config:
        env_file = ".env"
        extra = "ignore"

    def validate_required(self):
        """fail fast on missing required config at startup"""
        import logging
        logger = logging.getLogger("agent.config")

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

        if self.ENABLE_REAL_CPI and self.SOLANA_NETWORK == "devnet":
            logger.warning(
                "ENABLE_REAL_CPI=True on devnet: Marinade, marginfi, and Kamino have NO devnet deployments. "
                "Real DeFi CPI calls will fail. Set SOLANA_NETWORK=mainnet-beta for production or "
                "ENABLE_REAL_CPI=False for devnet testing."
            )
        if not self.ANTHROPIC_API_KEY:
            logger.warning(
                "ANTHROPIC_API_KEY not set: AI reasoning will fall back to generic MPT descriptions "
                "instead of Claude-powered explanations."
            )
        if not self.HELIUS_API_KEY:
            logger.warning(
                "HELIUS_API_KEY not set: using default Solana RPC which has strict rate limits. "
                "Set HELIUS_API_KEY for production reliability."
            )


settings = Settings()

