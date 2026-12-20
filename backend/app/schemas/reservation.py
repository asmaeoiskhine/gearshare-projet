"""Schémas Pydantic du contrat de l'API pour les réservations."""
from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.schemas.avis import AvisDuPretRead, AvisResume


# Le statut vu par l'utilisateur, calculé avec la date du jour (services/regles_reservation.py).
StatutAffiche = Literal[
    "en_attente", "a_payer", "a_venir", "en_cours", "a_cloturer", "refusee", "annulee", "terminee"
]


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


class CreneauRead(BaseModel):
    """Un créneau sur la page d'un objet, visible par tout utilisateur connecté.

    Volontairement limité : ni emprunteur, ni avis. Les `peut_...` ne concernent que
    l'utilisateur qui fait la demande."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    date_debut: date
    date_fin: date
    statut: StatutAffiche
    peut_accepter: bool
    peut_refuser: bool
    peut_payer: bool
    peut_annuler: bool
    peut_cloturer: bool
    peut_laisser_avis: bool


class ItemResume(BaseModel):
    """L'objet d'un prêt : de quoi l'afficher et faire un lien vers sa page."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    titre: str


class PretRead(BaseModel):
    """Une fois où j'ai prêté un objet. De l'emprunteur, seulement le nom affiché."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    date_debut: date
    date_fin: date
    statut: StatutAffiche
    emprunteur: str
    avis: AvisDuPretRead | None


class PretsParItemRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    item: ItemResume
    prets: list[PretRead]


class EmpruntRead(BaseModel):
    """Une fois où j'ai emprunté un objet. Du propriétaire, seulement le nom affiché."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    item: ItemResume
    proprietaire: str
    date_debut: date
    date_fin: date
    statut: StatutAffiche
    avis: AvisDuPretRead | None


class ReservationBloquanteRead(BaseModel):
    """Une réservation à régler avant de supprimer son compte. Sans le nom de l'autre personne."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    item: ItemResume
    date_debut: date
    date_fin: date
    statut: StatutAffiche
    role: Literal["preteur", "emprunteur"]


class SuppressionRefusee(BaseModel):
    """Réponse 409 de DELETE /auth/me. `detail` reste un texte, comme pour les autres erreurs."""

    model_config = ConfigDict(from_attributes=True)

    detail: str
    reservations: list[ReservationBloquanteRead]


class ReservationStatutUpdate(BaseModel):
    """Corps de PATCH /reservations/{id} : traiter, annuler ou clôturer une réservation.

    Les transitions autorisées dépendent du statut courant et sont vérifiées par le service."""

    model_config = ConfigDict(extra="forbid")

    statut: Literal["active", "annulee", "refusee", "terminee"]
