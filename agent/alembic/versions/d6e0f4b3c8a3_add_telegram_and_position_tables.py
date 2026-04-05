"""add telegram_link and position_state tables

Revision ID: d6e0f4b3c8a3
Revises: c5d9e3a2f7b2
Create Date: 2026-04-04 19:00:00.000000+00:00

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID

# revision identifiers, used by Alembic.
revision = 'd6e0f4b3c8a3'
down_revision = 'c5d9e3a2f7b2'
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Telegram user → wallet persistent mapping
    op.create_table(
        'telegram_link',
        sa.Column('id', UUID(as_uuid=True), primary_key=True),
        sa.Column('telegram_user_id', sa.BigInteger(), nullable=False),
        sa.Column('wallet_pubkey', sa.String(44), nullable=False),
        sa.Column('linked_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.UniqueConstraint('telegram_user_id', 'wallet_pubkey', name='uq_tg_wallet'),
    )
    op.create_index('ix_tg_user_id', 'telegram_link', ['telegram_user_id'])
    op.create_index('ix_tg_wallet', 'telegram_link', ['wallet_pubkey'])

    # Position tracker persistence
    op.create_table(
        'position_state',
        sa.Column('id', UUID(as_uuid=True), primary_key=True),
        sa.Column('vault_pubkey', sa.String(44), nullable=False, unique=True),
        sa.Column('vault_owner', sa.String(44), nullable=False),
        sa.Column('staking_lamports', sa.BigInteger(), default=0),
        sa.Column('lending_lamports', sa.BigInteger(), default=0),
        sa.Column('trading_lamports', sa.BigInteger(), default=0),
        sa.Column('free_lamports', sa.BigInteger(), default=0),
        sa.Column('last_cpi_decision_sequence', sa.Integer(), default=-1),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index('ix_position_vault', 'position_state', ['vault_pubkey'])


def downgrade() -> None:
    op.drop_index('ix_position_vault', table_name='position_state')
    op.drop_table('position_state')
    op.drop_index('ix_tg_wallet', table_name='telegram_link')
    op.drop_index('ix_tg_user_id', table_name='telegram_link')
    op.drop_table('telegram_link')
