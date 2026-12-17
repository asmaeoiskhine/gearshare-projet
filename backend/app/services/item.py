from typing import Any

from app.core.exceptions import RessourceIntrouvable
from app.models.item import Item
from app.repositories.item import ItemRepository
from app.repositories.user import UserRepository


class ItemService:
    """Règles métier des items. Ne connaît ni HTTP ni SQL."""

    def __init__(self, items: ItemRepository, users: UserRepository) -> None:
        self.items = items
        self.users = users

    def get(self, item_id: int) -> Item:
        item = self.items.get(item_id)
        if item is None:
            raise RessourceIntrouvable(f"Item {item_id} introuvable")
        return item

    def lister(
        self, *, skip: int, limit: int, q: str | None, disponible: bool | None
    ) -> list[Item]:
        return self.items.list_all(skip=skip, limit=limit, q=q, disponible=disponible)

    def creer(self, data: dict[str, Any]) -> Item:
        if self.users.get(data["owner_id"]) is None:
            raise RessourceIntrouvable(f"Utilisateur {data['owner_id']} introuvable")
        return self.items.add(Item(**data))

    def modifier(self, item_id: int, data: dict[str, Any]) -> Item:
        item = self.get(item_id)
        for champ, valeur in data.items():
            setattr(item, champ, valeur)
        return self.items.save(item)

    def supprimer(self, item_id: int) -> None:
        self.items.delete(self.get(item_id))
