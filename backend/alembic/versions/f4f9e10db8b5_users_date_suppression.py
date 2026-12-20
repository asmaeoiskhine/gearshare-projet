"""users date suppression

Revision ID: f4f9e10db8b5
Revises: b4c7e9a1d2f3
Create Date: 2026-12-20 16:42:13.373755

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'f4f9e10db8b5'
down_revision: Union[str, None] = 'b4c7e9a1d2f3'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Générée par --autogenerate, relue : seule la table users change, aucune ligne n'est
    # réécrite et tous les comptes existants restent actifs (deleted_at vide).
    op.add_column('users', sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True))
    op.alter_column('users', 'email', existing_type=sa.String(length=255), nullable=True)
    op.alter_column('users', 'password_hash', existing_type=sa.Text(), nullable=True)
    # Ajoutées à la main : --autogenerate ne voit pas les contraintes CHECK.
    op.create_check_constraint(
        op.f('ck_users_compte_actif_complet'),
        'users',
        'deleted_at IS NOT NULL OR (email IS NOT NULL AND password_hash IS NOT NULL)',
    )
    op.create_check_constraint(
        op.f('ck_users_compte_supprime_anonyme'),
        'users',
        'deleted_at IS NULL OR '
        '(email IS NULL AND password_hash IS NULL AND establishment IS NULL)',
    )


def downgrade() -> None:
    # Perd les dates de suppression. Les données effacées ne reviennent pas.
    op.drop_constraint(op.f('ck_users_compte_supprime_anonyme'), 'users', type_='check')
    op.drop_constraint(op.f('ck_users_compte_actif_complet'), 'users', type_='check')
    # Sans deleted_at, l'ancien code remettrait ces objets en ligne : au moins non réservables.
    op.execute(
        "UPDATE items SET disponible = false WHERE owner_id IN "
        "(SELECT id FROM users WHERE deleted_at IS NOT NULL)"
    )
    # NOT NULL revient : il faut une valeur. Adresse neutre et condensat inutilisable.
    op.execute(
        "UPDATE users SET email = 'supprime-' || id || '@compte-supprime.invalid', "
        "password_hash = '!' WHERE deleted_at IS NOT NULL"
    )
    op.alter_column('users', 'password_hash', existing_type=sa.Text(), nullable=False)
    op.alter_column('users', 'email', existing_type=sa.String(length=255), nullable=False)
    op.drop_column('users', 'deleted_at')
