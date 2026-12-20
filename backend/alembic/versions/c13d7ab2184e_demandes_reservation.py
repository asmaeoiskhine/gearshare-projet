"""demandes de reservation et exclusion des creneaux qui se chevauchent

Revision ID: c13d7ab2184e
Revises: f2c8131fc6d4
Create Date: 2026-12-19

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "c13d7ab2184e"
down_revision: Union[str, None] = "f2c8131fc6d4"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    connection = op.get_bind()
    conflit = connection.execute(
        sa.text(
            """
            SELECT first_reservation.id, second_reservation.id
            FROM reservations AS first_reservation
            JOIN reservations AS second_reservation
              ON first_reservation.item_id = second_reservation.item_id
             AND first_reservation.id < second_reservation.id
             AND daterange(
                    first_reservation.date_debut,
                    first_reservation.date_fin,
                    '[)'
                 ) && daterange(
                    second_reservation.date_debut,
                    second_reservation.date_fin,
                    '[)'
                 )
            WHERE first_reservation.statut = 'active'
              AND second_reservation.statut = 'active'
            LIMIT 1
            """
        )
    ).first()
    if conflit is not None:
        raise RuntimeError(
            "Migration impossible : les réservations actives "
            f"{conflit[0]} et {conflit[1]} se chevauchent pour le même matériel."
        )

    op.execute("CREATE EXTENSION IF NOT EXISTS btree_gist")
    op.drop_constraint(op.f("ck_reservations_statut"), "reservations", type_="check")
    op.create_check_constraint(
        op.f("ck_reservations_statut"),
        "reservations",
        "statut IN ('en_attente', 'active', 'refusee', 'annulee', 'terminee')",
    )
    op.alter_column(
        "reservations",
        "statut",
        existing_type=sa.String(length=20),
        existing_nullable=False,
        server_default="en_attente",
    )
    op.execute(
        """
        ALTER TABLE reservations
        ADD CONSTRAINT ex_reservations_item_creneau
        EXCLUDE USING gist (
            item_id WITH =,
            daterange(date_debut, date_fin, '[)') WITH &&
        )
        WHERE (statut IN ('en_attente', 'active'))
        """
    )


def downgrade() -> None:
    op.execute(
        "ALTER TABLE reservations DROP CONSTRAINT ex_reservations_item_creneau"
    )
    op.execute(
        """
        UPDATE reservations
        SET statut = 'annulee'
        WHERE statut IN ('en_attente', 'refusee')
        """
    )
    op.drop_constraint(op.f("ck_reservations_statut"), "reservations", type_="check")
    op.create_check_constraint(
        op.f("ck_reservations_statut"),
        "reservations",
        "statut IN ('active', 'annulee', 'terminee')",
    )
    op.alter_column(
        "reservations",
        "statut",
        existing_type=sa.String(length=20),
        existing_nullable=False,
        server_default="active",
    )
