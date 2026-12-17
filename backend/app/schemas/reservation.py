"""Schémas Pydantic du contrat de l'API pour les réservations."""
from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class ReservationCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    item_id: int = Field(ge=1)
    # TODO séance 5 : l'emprunteur viendra du jeton, plus du corps
    borrower_id: int = Field(ge=1)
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
    statut: Literal["active", "annulee", "terminee"]


class ReservationStatutUpdate(BaseModel):
    """Corps de PATCH /reservations/{id} : seule l'annulation est permise."""

    model_config = ConfigDict(extra="forbid")

    statut: Literal["annulee"]
