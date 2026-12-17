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
        CheckConstraint(                                          # → ck_avis_commentaire_longueur
            "char_length(commentaire) <= 1000", name="commentaire_longueur"
        ),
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


# --- Réputation d'un matériel, calculée à la lecture ---------------------------------------
# Deux sous-requêtes corrélées, ajoutées au SELECT des items : la moyenne et le nombre
# d'avis sont calculés dans la MÊME requête que la liste, donc sans N+1, et sans colonne
# dupliquée qui pourrait se désynchroniser.
from sqlalchemy import select  # noqa: E402
from sqlalchemy.orm import column_property  # noqa: E402

from app.models.item import Item  # noqa: E402
from app.models.reservation import Reservation  # noqa: E402

Item.note_moyenne = column_property(
    select(func.round(func.avg(Avis.note), 1))
    .join(Reservation, Reservation.id == Avis.reservation_id)
    .where(Reservation.item_id == Item.id)
    .scalar_subquery()
)
Item.nombre_avis = column_property(
    select(func.count(Avis.id))
    .join(Reservation, Reservation.id == Avis.reservation_id)
    .where(Reservation.item_id == Item.id)
    .scalar_subquery()
)
