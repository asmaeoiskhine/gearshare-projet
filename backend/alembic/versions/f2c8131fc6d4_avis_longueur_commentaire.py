"""avis longueur commentaire

Revision ID: f2c8131fc6d4
Revises: a24e959fcd93
Create Date: 2026-12-17 14:49:21.609043

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'f2c8131fc6d4'
down_revision: Union[str, None] = 'a24e959fcd93'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Écrite à la main : --autogenerate ne détecte pas l'ajout d'un CHECK (migration vide).
    # Nouvelle migration plutôt que modifier « table avis », déjà appliquée.
    # op.f() : le nom est déjà complet, la convention de nommage ne doit pas re-préfixer
    # (sans op.f, la contrainte s'appelait « ck_avis_ck_avis_commentaire_longueur »).
    op.create_check_constraint(
        op.f("ck_avis_commentaire_longueur"), "avis", "char_length(commentaire) <= 1000"
    )


def downgrade() -> None:
    op.drop_constraint(op.f("ck_avis_commentaire_longueur"), "avis", type_="check")
