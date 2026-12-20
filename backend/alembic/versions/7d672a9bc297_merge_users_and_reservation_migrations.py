"""merge users and reservation migrations

Revision ID: 7d672a9bc297
Revises: 053ce71f8c32, c13d7ab2184e
Create Date: 2026-12-20 04:33:01.823953

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '7d672a9bc297'
down_revision: Union[str, None] = ('053ce71f8c32', 'c13d7ab2184e')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
