"""Add user establishment for public profiles.

Revision ID: b4c7e9a1d2f3
Revises: e82f0615a910
Create Date: 2026-12-20
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "b4c7e9a1d2f3"
down_revision: Union[str, None] = "e82f0615a910"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, None] = None


def upgrade() -> None:
    op.add_column("users", sa.Column("establishment", sa.String(length=120), nullable=True))


def downgrade() -> None:
    op.drop_column("users", "establishment")
