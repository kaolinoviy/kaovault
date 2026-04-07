from sqlalchemy import (
    Column, String, Integer, BigInteger, Float, Boolean,
    DateTime, Text, Numeric, Index, UniqueConstraint
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import DeclarativeBase
from sqlalchemy.sql import func
import uuid


class Base(DeclarativeBase):
    pass


class DecisionLog(Base):
    __tablename__ = "decision_log"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    vault_pubkey = Column(String(44), nullable=False, index=True)
    sequence = Column(BigInteger, nullable=False)
    decision_hash = Column(String(64), nullable=False, unique=True)

    # allocations
    staking_bps = Column(Integer, nullable=False)
    lending_bps = Column(Integer, nullable=False)
    trading_bps = Column(Integer, nullable=False)

    # ai signals
    confidence_score = Column(Integer, nullable=False)
    market_volatility = Column(Integer, nullable=False)
    sol_price_usd = Column(Numeric(12, 4), nullable=False)

    # mpt output
    expected_return = Column(Float)
    sharpe_ratio = Column(Float)
    portfolio_std = Column(Float)

    # execution state
    on_chain_submitted = Column(Boolean, default=False)
    on_chain_executed = Column(Boolean, default=False)
    safe_mode_triggered = Column(Boolean, default=False)
    submit_tx_sig = Column(String(88))
    execute_tx_sig = Column(String(88))

    # raw market snapshot
    market_snapshot = Column(JSONB)

    created_at = Column(DateTime(timezone=True), server_default=func.now())
    executed_at = Column(DateTime(timezone=True))

    __table_args__ = (
        UniqueConstraint("vault_pubkey", "sequence", name="uq_vault_sequence"),
        Index("ix_decision_vault_seq", "vault_pubkey", "sequence"),
        Index("ix_decision_on_chain_executed", "on_chain_executed"),
    )


class VaultSnapshot(Base):
    __tablename__ = "vault_snapshot"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    vault_pubkey = Column(String(44), nullable=False, index=True)
    value_lamports = Column(BigInteger, nullable=False)
    deposited_lamports = Column(BigInteger, nullable=False)
    pnl_lamports = Column(BigInteger, nullable=False)
    staking_bps = Column(Integer)
    lending_bps = Column(Integer)
    trading_bps = Column(Integer)
    safe_mode = Column(Boolean)
    circuit_broken = Column(Boolean)
    recorded_at = Column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        Index("ix_snapshot_vault_time", "vault_pubkey", "recorded_at"),
        Index("ix_snapshot_recorded_at", "recorded_at"),
    )


class TelegramLink(Base):
    """telegram user -> wallet mapping"""
    __tablename__ = "telegram_link"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    telegram_user_id = Column(BigInteger, nullable=False, index=True)
    wallet_pubkey = Column(String(44), nullable=False)
    linked_at = Column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        UniqueConstraint("telegram_user_id", "wallet_pubkey", name="uq_tg_wallet"),
        Index("ix_tg_wallet", "wallet_pubkey"),
    )


class PositionState(Base):
    """position tracker state for agent restart recovery"""
    __tablename__ = "position_state"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    vault_pubkey = Column(String(44), nullable=False, unique=True)
    vault_owner = Column(String(44), nullable=False)
    staking_lamports = Column(BigInteger, default=0)
    lending_lamports = Column(BigInteger, default=0)
    trading_lamports = Column(BigInteger, default=0)
    free_lamports = Column(BigInteger, default=0)
    last_cpi_decision_sequence = Column(Integer, default=-1)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    __table_args__ = (
        Index("ix_position_vault", "vault_pubkey"),
    )


class WebhookSubscription(Base):
    """webhook subscription for external integrations"""
    __tablename__ = "webhook_subscription"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    vault_pubkey = Column(String(44), nullable=False, index=True)
    url = Column(String(512), nullable=False)
    events = Column(JSONB, nullable=False, default=list)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        Index("ix_webhook_vault_active", "vault_pubkey", "is_active"),
    )


class MlTrainingData(Base):
    """ml feedback loop - stores actual outcomes of ai decisions"""
    __tablename__ = "ml_training_data"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    decision_id = Column(UUID(as_uuid=True), nullable=False, index=True)
    vault_pubkey = Column(String(44), nullable=False, index=True)
    sequence = Column(BigInteger, nullable=False)
    
    # decision inputs
    sol_price_at_decision = Column(Numeric(12, 4), nullable=False)
    volatility_at_decision = Column(Float, nullable=False)
    momentum_at_decision = Column(Float, nullable=False)
    macro_risk_free_rate = Column(Float)
    macro_dxy = Column(Float)
    
    # allocations
    staking_bps = Column(Integer, nullable=False)
    lending_bps = Column(Integer, nullable=False)
    trading_bps = Column(Integer, nullable=False)
    
    # realized outcomes
    value_at_decision = Column(BigInteger, nullable=False)
    value_after_1d = Column(BigInteger)
    value_after_7d = Column(BigInteger)
    value_after_30d = Column(BigInteger)
    
    # computed returns
    realized_return_1d = Column(Float)
    realized_return_7d = Column(Float)
    realized_return_30d = Column(Float)
    
    # protocol yields
    marinade_apy = Column(Float)
    marginfi_apy = Column(Float)
    kamino_apy = Column(Float)
    
    # training status
    is_backfilled = Column(Boolean, default=False)
    used_for_training = Column(Boolean, default=False)
    training_batch_id = Column(String(64))
    
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    __table_args__ = (
        UniqueConstraint("vault_pubkey", "sequence", name="uq_ml_training_vault_seq"),
        Index("ix_ml_training_vault_time", "vault_pubkey", "created_at"),
        Index("ix_ml_training_unused", "used_for_training", "realized_return_7d"),
    )


class StrategyPerformance(Base):
    """aggregated performance metrics per vault"""
    __tablename__ = "strategy_performance"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    vault_pubkey = Column(String(44), nullable=False, unique=True)
    vault_owner = Column(String(44), nullable=False, index=True)
    risk_profile = Column(String(20), nullable=False)
    
    # performance metrics
    total_decisions = Column(Integer, default=0)
    total_rebalances = Column(Integer, default=0)
    
    # returns
    avg_return_1d = Column(Float)
    avg_return_7d = Column(Float)
    avg_return_30d = Column(Float)
    max_return = Column(Float)
    min_return = Column(Float)
    
    # risk metrics
    sharpe_ratio = Column(Float)
    max_drawdown_pct = Column(Float)
    volatility = Column(Float)
    
    # win rate
    profitable_decisions = Column(Integer, default=0)
    unprofitable_decisions = Column(Integer, default=0)
    win_rate_pct = Column(Float)
    
    # social trading
    is_public = Column(Boolean, default=False)
    rank_score = Column(Float, default=0)
    
    first_decision_at = Column(DateTime(timezone=True))
    last_decision_at = Column(DateTime(timezone=True))
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    __table_args__ = (
        Index("ix_strategy_public_rank", "is_public", "rank_score"),
        Index("ix_strategy_risk_profile", "risk_profile", "rank_score"),
    )

