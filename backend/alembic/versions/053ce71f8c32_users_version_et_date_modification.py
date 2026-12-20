"""users version et date modification

Revision ID: 053ce71f8c32
Revises: f2c8131fc6d4
Create Date: 2026-12-18 22:24:12.070449

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '053ce71f8c32'
down_revision: Union[str, None] = 'f2c8131fc6d4'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Générée par --autogenerate, relue : seule la table users change. Les comptes existants
    # reçoivent la version 0 (server_default) et aucune date de modification.
    op.add_column('users', sa.Column('token_version', sa.Integer(), server_default='0', nullable=False))
    op.add_column('users', sa.Column('profile_updated_at', sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    # Perd les versions et les dates de modification, pas les emails, noms ni mots de passe.
    op.drop_column('users', 'profile_updated_at')
    op.drop_column('users', 'token_version')
