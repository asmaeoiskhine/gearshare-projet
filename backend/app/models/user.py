from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import CheckConstraint, DateTime, Identity, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base

if TYPE_CHECKING:
    from app.models.item import Item
    from app.models.reservation import Reservation


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint(                                  # → ck_users_compte_actif_complet
            "deleted_at IS NOT NULL OR (email IS NOT NULL AND password_hash IS NOT NULL)",
            name="compte_actif_complet",
        ),
        CheckConstraint(                                  # → ck_users_compte_supprime_anonyme
            "deleted_at IS NULL OR "
            "(email IS NULL AND password_hash IS NULL AND establishment IS NULL)",
            name="compte_supprime_anonyme",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, Identity(always=True), primary_key=True)
    # Vides seulement pour un compte supprimé (voir les contraintes).
    email: Mapped[str | None] = mapped_column(String(255), unique=True)
    password_hash: Mapped[str | None] = mapped_column(Text)
    display_name: Mapped[str] = mapped_column(String(80), nullable=False)
    establishment: Mapped[str | None] = mapped_column(String(120))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    # Copié dans le jeton : l'augmenter coupe toutes les sessions ouvertes.
    token_version: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    # NULL tant que le profil n'a jamais été modifié.
    profile_updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    # NULL = compte actif. C'est le seul critère : le nom « Utilisateur supprimé » peut être
    # choisi par n'importe qui.
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    items: Mapped[list["Item"]] = relationship(back_populates="owner")
    reservations: Mapped[list["Reservation"]] = relationship(back_populates="borrower")

    @property
    def supprime(self) -> bool:
        return self.deleted_at is not None
