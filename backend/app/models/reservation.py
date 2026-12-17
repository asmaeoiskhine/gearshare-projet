from datetime import date
from typing import TYPE_CHECKING

from sqlalchemy import CheckConstraint, Date, ForeignKey, Identity, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base

if TYPE_CHECKING:
    from app.models.avis import Avis
    from app.models.item import Item
    from app.models.user import User

STATUTS = ("active", "annulee", "terminee")


class Reservation(Base):
    __tablename__ = "reservations"
    __table_args__ = (
        CheckConstraint("statut IN ('active', 'annulee', 'terminee')", name="statut"),
        CheckConstraint("date_fin > date_debut", name="dates"),
    )

    id: Mapped[int] = mapped_column(Integer, Identity(always=True), primary_key=True)
    item_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("items.id", ondelete="CASCADE", name="fk_reservations_item"),
        nullable=False,
        index=True,
    )
    # Pas de ON DELETE : décision A de la séance 3, on refuse de supprimer
    # un compte qui a des réservations (on garde l'historique).
    borrower_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("users.id", name="fk_reservations_borrower"),
        nullable=False,
        index=True,
    )
    date_debut: Mapped[date] = mapped_column(Date, nullable=False)
    date_fin: Mapped[date] = mapped_column(Date, nullable=False)
    statut: Mapped[str] = mapped_column(
        String(20), nullable=False, default="active", server_default="active"
    )

    item: Mapped["Item"] = relationship(back_populates="reservations")
    borrower: Mapped["User"] = relationship(back_populates="reservations")
    # un seul avis par réservation (uselist=False) ; supprimé avec la réservation
    avis: Mapped["Avis | None"] = relationship(
        back_populates="reservation", uselist=False, passive_deletes=True
    )
