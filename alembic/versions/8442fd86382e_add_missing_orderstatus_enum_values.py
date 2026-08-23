"""add missing orderstatus enum values

Revision ID: 8442fd86382e
Revises: ff46d4b99490
Create Date: 2026-08-23 ...

"""
from alembic import op

revision = '8442fd86382e'
down_revision = 'ff46d4b99490'
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.get_context().autocommit_block():
        op.execute("ALTER TYPE orderstatus ADD VALUE IF NOT EXISTS 'PROCESSING'")
        op.execute("ALTER TYPE orderstatus ADD VALUE IF NOT EXISTS 'FAILED'")
        op.execute("ALTER TYPE orderstatus ADD VALUE IF NOT EXISTS 'EXPIRED'")


def downgrade() -> None:
    # Postgres does not support removing values from an enum type directly.
    pass