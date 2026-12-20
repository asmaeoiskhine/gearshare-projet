"""Schémas Pydantic du contrat de l'API pour les items."""
from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.user import OwnerRead

# Sans tri demandé : les annonces les plus récentes d'abord.
Tri = Literal["prix_croissant", "prix_decroissant", "meilleure_note"]


class ItemReplace(BaseModel):
    """Corps de PUT : tous les champs modifiables, obligatoires.
    Le propriétaire ne fait pas partie de ce qu'on remplace."""

    model_config = ConfigDict(extra="forbid")

    titre: str = Field(min_length=3, max_length=120)
    description: str | None = Field(default=None, max_length=1000)
    # Numeric(8, 2) en base : 6 chiffres avant la virgule, 2 après
    tarif_jour: Decimal = Field(gt=0, max_digits=8, decimal_places=2)
    disponible: bool = True


class ItemCreate(ItemReplace):
    """Corps de POST /items. Pas de owner_id : le propriétaire vient du jeton.
    Avec extra="forbid", un client qui envoie quand même owner_id reçoit un 422."""


class ItemUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    titre: str | None = Field(default=None, min_length=3, max_length=120)
    description: str | None = Field(default=None, max_length=1000)
    tarif_jour: Decimal | None = Field(default=None, gt=0, max_digits=8, decimal_places=2)
    disponible: bool | None = None


class ItemRead(BaseModel):
    """Construit depuis l'objet SQLAlchemy (from_attributes)."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    owner_id: int
    titre: str
    description: str | None
    tarif_jour: Decimal
    disponible: bool
    created_at: datetime
    owner: OwnerRead
    retire: bool  # le prêteur a supprimé son compte : l'objet n'est plus proposé
    # Réputation (feature avis) : calculée à la lecture. Pas de moyenne sans avis.
    note_moyenne: float | None
    nombre_avis: int


class ItemActionsRead(BaseModel):
    """Ce que l'utilisateur connecté peut faire avec cet objet."""

    peut_reserver: bool
