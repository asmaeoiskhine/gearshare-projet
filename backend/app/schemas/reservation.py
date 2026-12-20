"""Schémas Pydantic du contrat de l'API pour les réservations."""
from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.schemas.avis import AvisResume


class ReservationCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # Pas de borrower_id : l'emprunteur vient du jeton (séance 5).
    item_id: int = Field(ge=1)
    date_debut: date
    date_fin: date

    @model_validator(mode="after")
    def validate_date_range(self) -> "ReservationCreate":
        if self.date_fin <= self.date_debut:
            raise ValueError("date_fin doit être postérieure à date_debut")
        return self


class ReservationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    item_id: int
    borrower_id: int
    date_debut: date
    date_fin: date
    statut: Literal["en_attente", "a_payer", "active", "refusee", "annulee", "terminee"]
    avis: AvisResume | None = None  # l'avis de l'emprunteur (sa note), s'il en a laissé un


class ReservationStatutUpdate(BaseModel):
    """Corps de PATCH /reservations/{id} : traiter, annuler ou clôturer une réservation.

    Les transitions autorisées dépendent du statut courant et sont vérifiées par le service."""

    model_config = ConfigDict(extra="forbid")

    statut: Literal["active", "annulee", "refusee", "terminee"]
