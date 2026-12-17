from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class AvisCreate(BaseModel):
    """Corps de POST /reservations/{id}/avis. Pas d'auteur : c'est l'utilisateur du jeton,
    et il doit être l'emprunteur de la réservation."""

    model_config = ConfigDict(extra="forbid")

    # strict : 3.5 ou "4" sont refusés, seule une note entière est acceptée
    note: int = Field(ge=1, le=5, strict=True)
    commentaire: str | None = Field(default=None, max_length=1000)


class AvisRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    reservation_id: int
    note: int
    commentaire: str | None
    created_at: datetime


class AvisResume(BaseModel):
    """L'avis tel qu'il apparaît dans une réservation : la note seulement.
    Le commentaire n'est pas affiché pour l'instant."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    note: int
