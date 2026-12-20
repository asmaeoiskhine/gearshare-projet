from collections.abc import Sequence

from sqlalchemy import ColumnElement, or_, select
from sqlalchemy.orm import Session, selectinload

from app.models.item import Item
from app.models.reservation import Reservation
from app.models.user import User


def _criteres_du_tri(tri: str | None) -> list[ColumnElement]:
    """Les ordres possibles, dans une liste fermée : le tri reçu n'entre jamais dans le SQL."""
    # nulls_last : en ordre décroissant, PostgreSQL mettrait les objets sans avis en premier.
    meilleure_note = Item.note_moyenne.desc().nulls_last()
    return {
        None: [],
        "prix_croissant": [Item.tarif_jour.asc(), meilleure_note],
        "prix_decroissant": [Item.tarif_jour.desc(), meilleure_note],
        "meilleure_note": [meilleure_note, Item.nombre_avis.desc(), Item.tarif_jour.asc()],
    }[tri]


class ItemRepository:
    """Accès aux données des items. Aucune règle métier, aucun commit()."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def get(self, item_id: int) -> Item | None:
        return self.db.get(Item, item_id)

    def get_for_share(self, item_id: int) -> Item | None:
        """Relit l'item et son propriétaire, et empêche l'item d'être supprimé ou retiré jusqu'à
        la fin de la transaction. Le propriétaire n'est pas verrouillé."""
        return self.db.scalar(
            select(Item)
            .where(Item.id == item_id)
            .options(selectinload(Item.owner))
            .with_for_update(read=True, of=Item)
            .execution_options(populate_existing=True)
        )

    def get_for_update(self, item_id: int) -> Item | None:
        """Verrouille et relit l'item : plus aucune demande ne peut arriver dessus."""
        return self.db.scalar(
            select(Item)
            .where(Item.id == item_id)
            .with_for_update(of=Item)
            .execution_options(populate_existing=True)
        )

    def list_by_owner_for_update(self, owner_id: int) -> list[Item]:
        """Verrouille et relit tous les items d'un propriétaire, dans l'ordre des id."""
        stmt = (
            select(Item)
            .where(Item.owner_id == owner_id)
            .order_by(Item.id)
            .with_for_update(of=Item)
            .execution_options(populate_existing=True)
        )
        return list(self.db.scalars(stmt))

    def ids_avec_reservation(self, item_ids: list[int]) -> set[int]:
        """Parmi ces items, ceux qui ont une réservation, quel que soit son statut."""
        stmt = select(Reservation.item_id).where(Reservation.item_id.in_(item_ids)).distinct()
        return set(self.db.scalars(stmt))

    def list_all(
        self,
        *,
        skip: int = 0,
        limit: int = 20,
        mots: Sequence[str] = (),
        disponible: bool | None = None,
        tri: str | None = None,
    ) -> list[Item]:
        # selectinload : les propriétaires sont chargés en UNE requête pour toute la page,
        # au lieu d'une requête par item au moment de la sérialisation (N+1).
        # Les objets d'un compte supprimé sont retirés : ils ne sont jamais listés.
        stmt = (
            select(Item)
            .join(User, User.id == Item.owner_id)
            .where(User.deleted_at.is_(None))
            .options(selectinload(Item.owner))
        )
        for mot in mots:
            # Chaque mot est exigé, dans le titre ou la description. La valeur est paramétrée par
            # SQLAlchemy (pas d'injection SQL), et autoescape rend % et _ ordinaires.
            stmt = stmt.where(
                or_(
                    Item.titre.icontains(mot, autoescape=True),
                    Item.description.icontains(mot, autoescape=True),
                )
            )
        if disponible is not None:
            stmt = stmt.where(Item.disponible == disponible)
        # Les objets disponibles d'abord, puis le tri demandé, puis les plus récents. L'id est
        # unique : sans lui, deux objets de même date pourraient changer de place d'une page à
        # l'autre.
        stmt = stmt.order_by(
            Item.disponible.desc(), *_criteres_du_tri(tri), Item.created_at.desc(), Item.id.desc()
        )
        stmt = stmt.offset(skip).limit(limit)
        return list(self.db.scalars(stmt))

    def add(self, item: Item) -> Item:
        self.db.add(item)
        self.db.flush()      # envoie l'INSERT, l'id est attribué, rien n'est validé
        self.db.refresh(item)
        return item

    def save(self, item: Item) -> Item:
        """Envoie les modifications d'un item déjà suivi par la session, et relit
        la ligne : la valeur renvoyée est celle stockée en base (ex. 6.00 et pas 6.0)."""
        self.db.flush()
        self.db.refresh(item)
        return item

    def delete(self, item: Item) -> None:
        self.db.delete(item)
        self.db.flush()
