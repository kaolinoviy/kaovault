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

    # D-1 FIX: Use native PostgreSQL UUID type (16 bytes) instead of String(36)
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    vault_pubkey = Column(String(44), nullable=False, index=True)
    sequence = Column(BigInteger, nullable=False)
    decision_hash = Column(String(64), nullable=False, unique=True)

    # Allocations
    staking_bps = Column(Integer, nullable=False)
    lending_bps = Column(Integer, nullable=False)
    trading_bps = Column(Integer, nullable=False)

    # AI signals
    confidence_score = Column(Integer, nullable=False)
    market_volatility = Column(Integer, nullable=False)
    sol_price_usd = Column(Numeric(12, 4), nullable=False)

    # MPT output
    expected_return = Column(Float)
    sharpe_ratio = Column(Float)
    portfolio_std = Column(Float)

    # Execution state
    on_chain_submitted = Column(Boolean, default=False)
    on_chain_executed = Column(Boolean, default=False)
    safe_mode_triggered = Column(Boolean, default=False)
    submit_tx_sig = Column(String(88))
    execute_tx_sig = Column(String(88))

    # Raw market snapshot — JSONB for queryable storage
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

    # D-1 FIX: Use native PostgreSQL UUID type (16 bytes) instead of String(36)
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
        # D-3 FIX: Standalone index for the cleanup job's WHERE recorded_at < cutoff query
        Index("ix_snapshot_recorded_at", "recorded_at"),
    )


class TelegramLink(Base):
    """Persistent Telegram user → wallet mapping (replaces in-memory dict)."""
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
    """Persisted position tracker state for agent restart recovery."""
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
    """Webhook subscription for external integrations (Slack, Discord, ERPs)."""
    __tablename__ = "webhook_subscription"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    vault_pubkey = Column(String(44), nullable=False, index=True)
    url = Column(String(512), nullable=False)
    events = Column(JSONB, nullable=False, default=list)  # ["rebalance", "circuit_breaker", ...]
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        Index("ix_webhook_vault_active", "vault_pubkey", "is_active"),
    )

