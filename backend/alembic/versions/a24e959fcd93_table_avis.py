"""table avis

Revision ID: a24e959fcd93
Revises: 84ce2ebd6b7c
Create Date: 2026-12-17 14:42:40.282459

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'a24e959fcd93'
down_revision: Union[str, None] = '84ce2ebd6b7c'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Générée par --autogenerate, relue : contraintes nommées (pk, fk, uq, ck), ON DELETE
    # CASCADE vers reservations, aucune table existante modifiée.
    op.create_table('avis',
    sa.Column('id', sa.Integer(), sa.Identity(always=True), nullable=False),
    sa.Column('reservation_id', sa.Integer(), nullable=False),
    sa.Column('note', sa.SmallInteger(), nullable=False),
    sa.Column('commentaire', sa.Text(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint('note BETWEEN 1 AND 5', name=op.f('ck_avis_note')),
    sa.ForeignKeyConstraint(['reservation_id'], ['reservations.id'], name='fk_avis_reservation', ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_avis')),
    sa.UniqueConstraint('reservation_id', name=op.f('uq_avis_reservation_id'))
    )


def downgrade() -> None:
    # Supprime la table, donc les avis déposés.
    op.drop_table('avis')
