from dataclasses import dataclass
from datetime import date

from app.core.exceptions import RessourceIntrouvable
from app.core.horloge import date_a_paris
from app.repositories.avis import AvisRepository
from app.repositories.user import UserRepository


@dataclass(frozen=True)
class AvisProfil:
    item_id: int
    item_titre: str
    note: int
    commentaire: str | None
    date_avis: date


@dataclass(frozen=True)
class ProfilPublic:
    id: int
    display_name: str
    establishment: str | None
    avis: list[AvisProfil]


class ProfilService:
    def __init__(self, users: UserRepository, avis: AvisRepository) -> None:
        self.users = users
        self.avis = avis

    def consulter(self, user_id: int) -> ProfilPublic:
        user = self.users.get(user_id)
        if user is None or user.supprime:  # même réponse : rien ne dit qu'il a existé
            raise RessourceIntrouvable(f"Utilisateur {user_id} introuvable")
        return ProfilPublic(
            id=user.id,
            display_name=user.display_name,
            establishment=user.establishment,
            avis=[
                AvisProfil(
                    item_id=avis.reservation.item_id,
                    item_titre=avis.reservation.item.titre,
                    note=avis.note,
                    commentaire=avis.commentaire,
                    date_avis=date_a_paris(avis.created_at),
                )
                for avis in self.avis.list_by_owner(user_id)
            ],
        )
