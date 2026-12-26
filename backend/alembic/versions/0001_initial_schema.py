"""initial schema baseline (22 tables)

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-12-26
"""

from __future__ import annotations

from alembic import op

from app.db import models  # noqa: F401
from app.db.base import Base

revision = "0001_initial_schema"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    Base.metadata.create_all(bind=bind, checkfirst=True)


def downgrade() -> None:
    bind = op.get_bind()
    Base.metadata.drop_all(bind=bind)
