from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Identity,
    Integer,
    SmallInteger,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base

if TYPE_CHECKING:
    from app.models.reservation import Reservation


class Avis(Base):
    """Avis laissé par l'emprunteur sur un prêt terminé.

    L'auteur n'est pas stocké : c'est l'emprunteur de la réservation.
    """

    __tablename__ = "avis"
    __table_args__ = (
        UniqueConstraint("reservation_id"),                       # → uq_avis_reservation_id
        CheckConstraint("note BETWEEN 1 AND 5", name="note"),     # → ck_avis_note
    )

    id: Mapped[int] = mapped_column(Integer, Identity(always=True), primary_key=True)
    reservation_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("reservations.id", ondelete="CASCADE", name="fk_avis_reservation"),
        nullable=False,
    )
    note: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    commentaire: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    reservation: Mapped["Reservation"] = relationship(back_populates="avis")
