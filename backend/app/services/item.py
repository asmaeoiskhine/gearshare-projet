from typing import Any

from app.core.exceptions import AccesRefuse, ConflitMetier, RessourceIntrouvable
from app.models.item import Item
from app.repositories.item import ItemRepository
from app.repositories.reservation import ReservationRepository
from app.services.regles_reservation import STATUTS_ENGAGES


class ItemService:
    """Règles métier des items. Ne connaît ni HTTP ni SQL."""

    def __init__(self, items: ItemRepository, reservations: ReservationRepository) -> None:
        self.items = items
        self.reservations = reservations

    def get(self, item_id: int) -> Item:
        item = self.items.get(item_id)
        if item is None:
            raise RessourceIntrouvable(f"Item {item_id} introuvable")
        return item

    def lister(
        self, *, skip: int, limit: int, q: str | None, disponible: bool | None, tri: str | None
    ) -> list[Item]:
        # PostgreSQL refuse le caractère nul : on le traite comme un espace.
        mots = (q or "").replace("\x00", " ").split()
        return self.items.list_all(
            skip=skip, limit=limit, mots=mots, disponible=disponible, tri=tri
        )

    def creer(self, data: dict[str, Any], *, owner_id: int) -> Item:
        # owner_id vient toujours du jeton (current_user), jamais du corps de la requête
        return self.items.add(Item(**data, owner_id=owner_id))

    def _get_en_tant_que_proprietaire(self, item_id: int, current_user_id: int) -> Item:
        item = self.get(item_id)
        if item.owner_id != current_user_id:
            raise AccesRefuse("Vous n'êtes pas le propriétaire de ce matériel")
        return item

    def modifier(self, item_id: int, data: dict[str, Any], *, current_user_id: int) -> Item:
        item = self._get_en_tant_que_proprietaire(item_id, current_user_id)
        for champ, valeur in data.items():
            setattr(item, champ, valeur)
        return self.items.save(item)

    def supprimer(self, item_id: int, *, current_user_id: int) -> None:
        self._get_en_tant_que_proprietaire(item_id, current_user_id)
        # L'objet d'abord, ses réservations ensuite : une demande ou une acceptation en cours
        # se termine avant la vérification, et aucune autre ne commence.
        item = self.items.get_for_update(item_id)
        if item is None:
            raise RessourceIntrouvable(f"Item {item_id} introuvable")
        ouvertes = self.reservations.list_ouvertes_de_l_item_for_update(item_id)
        if any(r.statut in STATUTS_ENGAGES for r in ouvertes):
            raise ConflitMetier(
                "Cet objet ne peut pas être supprimé : une réservation est acceptée, "
                "en cours ou à clôturer."
            )
        self.items.delete(item)
