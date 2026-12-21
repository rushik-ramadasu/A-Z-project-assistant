"""Initial schema baseline (all core, governance, AI tracking, OTP & GitHub SDLC tables).

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-12-21
"""

from alembic import op

from app import models  # noqa: F401
from app.core.database import Base

revision = "0001_initial_schema"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    Base.metadata.create_all(bind=bind)


def downgrade() -> None:
    bind = op.get_bind()
    Base.metadata.drop_all(bind=bind)
