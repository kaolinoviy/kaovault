"""add webhook_subscription table

Revision ID: a7f2e1c9d4b5
Revises: d6e0f4b3c8a3
Create Date: 2026-04-05 00:00:00.000000
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID, JSONB

# revision identifiers
revision = 'a7f2e1c9d4b5'
down_revision = 'd6e0f4b3c8a3'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        'webhook_subscription',
        sa.Column('id', UUID(as_uuid=True), primary_key=True, server_default=sa.text('gen_random_uuid()')),
        sa.Column('vault_pubkey', sa.String(44), nullable=False),
        sa.Column('url', sa.String(512), nullable=False),
        sa.Column('events', JSONB, nullable=False, server_default='[]'),
        sa.Column('is_active', sa.Boolean(), server_default=sa.text('true')),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index('ix_webhook_vault_pubkey', 'webhook_subscription', ['vault_pubkey'])
    op.create_index('ix_webhook_vault_active', 'webhook_subscription', ['vault_pubkey', 'is_active'])


def downgrade() -> None:
    op.drop_table('webhook_subscription')
