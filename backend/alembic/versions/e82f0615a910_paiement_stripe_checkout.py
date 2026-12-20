"""paiement Stripe Checkout en mode test

Revision ID: e82f0615a910
Revises: 7d672a9bc297
Create Date: 2026-12-20

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "e82f0615a910"
down_revision: Union[str, None] = "7d672a9bc297"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.drop_constraint(op.f("ck_reservations_statut"), "reservations", type_="check")
    op.create_check_constraint(
        op.f("ck_reservations_statut"),
        "reservations",
        "statut IN ('en_attente', 'a_payer', 'active', 'refusee', 'annulee', 'terminee')",
    )
    op.execute(
        "ALTER TABLE reservations DROP CONSTRAINT ex_reservations_item_creneau"
    )
    op.execute(
        """
        ALTER TABLE reservations
        ADD CONSTRAINT ex_reservations_item_creneau
        EXCLUDE USING gist (
            item_id WITH =,
            daterange(date_debut, date_fin, '[)') WITH &&
        )
        WHERE (statut IN ('en_attente', 'a_payer', 'active'))
        """
    )
    op.create_table(
        "payments",
        sa.Column("id", sa.Integer(), sa.Identity(always=True), nullable=False),
        sa.Column("reservation_id", sa.Integer(), nullable=False),
        sa.Column("attempt", sa.Integer(), nullable=False),
        sa.Column("amount_cents", sa.Integer(), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("status", sa.String(length=20), server_default="en_attente", nullable=False),
        sa.Column("stripe_session_id", sa.String(length=255), nullable=True),
        sa.Column("checkout_url", sa.Text(), nullable=True),
        sa.Column("stripe_payment_intent_id", sa.String(length=255), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("amount_cents > 0", name=op.f("ck_payments_amount_positive")),
        sa.CheckConstraint("attempt > 0", name=op.f("ck_payments_attempt_positive")),
        sa.CheckConstraint(
            "status IN ('en_attente', 'payee', 'expiree')",
            name=op.f("ck_payments_status"),
        ),
        sa.ForeignKeyConstraint(
            ["reservation_id"], ["reservations.id"],
            name=op.f("fk_payments_reservation_id_reservations"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_payments")),
        sa.UniqueConstraint(
            "reservation_id", "attempt", name=op.f("uq_payments_reservation_attempt")
        ),
        sa.UniqueConstraint("stripe_session_id", name=op.f("uq_payments_stripe_session_id")),
        sa.UniqueConstraint(
            "stripe_payment_intent_id", name=op.f("uq_payments_stripe_payment_intent_id")
        ),
    )
    op.create_index(op.f("ix_payments_reservation_id"), "payments", ["reservation_id"])
    op.create_table(
        "stripe_events",
        sa.Column("id", sa.String(length=255), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_stripe_events")),
    )


def downgrade() -> None:
    op.drop_table("stripe_events")
    op.drop_index(op.f("ix_payments_reservation_id"), table_name="payments")
    op.drop_table("payments")
    op.execute(
        "ALTER TABLE reservations DROP CONSTRAINT ex_reservations_item_creneau"
    )
    op.execute("UPDATE reservations SET statut = 'en_attente' WHERE statut = 'a_payer'")
    op.drop_constraint(op.f("ck_reservations_statut"), "reservations", type_="check")
    op.create_check_constraint(
        op.f("ck_reservations_statut"),
        "reservations",
        "statut IN ('en_attente', 'active', 'refusee', 'annulee', 'terminee')",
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
