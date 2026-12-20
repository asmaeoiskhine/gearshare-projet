from datetime import date
from typing import TYPE_CHECKING

from sqlalchemy import CheckConstraint, Date, ForeignKey, Identity, Integer, String, text
from sqlalchemy.dialects.postgresql import ExcludeConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base

if TYPE_CHECKING:
    from app.models.avis import Avis
    from app.models.item import Item
    from app.models.payment import Payment
    from app.models.user import User

STATUTS = ("en_attente", "a_payer", "active", "refusee", "annulee", "terminee")


class Reservation(Base):
    __tablename__ = "reservations"
    __table_args__ = (
        CheckConstraint(
            "statut IN ('en_attente', 'a_payer', 'active', 'refusee', 'annulee', 'terminee')",
            name="statut",
        ),
        CheckConstraint("date_fin > date_debut", name="dates"),
        ExcludeConstraint(
            ("item_id", "="),
            (text("daterange(date_debut, date_fin, '[)')"), "&&"),
            where=text("statut IN ('en_attente', 'a_payer', 'active')"),
            name="ex_reservations_item_creneau",
            using="gist",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, Identity(always=True), primary_key=True)
    item_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("items.id", ondelete="CASCADE", name="fk_reservations_item"),
        nullable=False,
        index=True,
    )
    # Pas de ON DELETE : décision A de la séance 3, on garde l'historique. Supprimer son
    # compte anonymise la ligne de users, sans l'effacer.
    borrower_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("users.id", name="fk_reservations_borrower"),
        nullable=False,
        index=True,
    )
    date_debut: Mapped[date] = mapped_column(Date, nullable=False)
    date_fin: Mapped[date] = mapped_column(Date, nullable=False)
    statut: Mapped[str] = mapped_column(
        String(20), nullable=False, default="en_attente", server_default="en_attente"
    )

    item: Mapped["Item"] = relationship(back_populates="reservations")
    borrower: Mapped["User"] = relationship(back_populates="reservations")
    # un seul avis par réservation (uselist=False) ; supprimé avec la réservation
    avis: Mapped["Avis | None"] = relationship(
        back_populates="reservation", uselist=False, passive_deletes=True
    )
    paiements: Mapped[list["Payment"]] = relationship(
        back_populates="reservation", cascade="all, delete-orphan"
    )
