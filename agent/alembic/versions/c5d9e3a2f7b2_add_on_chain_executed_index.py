"""Add index on on_chain_executed

Revision ID: c5d9e3a2f7b2
Revises: b4c8a2b1f8e1
Create Date: 2026-04-03 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op

# revision identifiers, used by Alembic.
revision: str = 'c5d9e3a2f7b2'
down_revision: Union[str, None] = 'b4c8a2b1f8e1'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_index(
        'ix_decision_on_chain_executed',
        'decision_log',
        ['on_chain_executed'],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index('ix_decision_on_chain_executed', table_name='decision_log')
