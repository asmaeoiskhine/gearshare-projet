from datetime import date

from sqlalchemy import or_, select
from sqlalchemy.orm import Session, selectinload

from app.models.item import Item
from app.models.reservation import Reservation

# Celles qui occupent leur créneau (voir aussi la contrainte ex_reservations_item_creneau).
STATUTS_OUVERTS = ("en_attente", "a_payer", "active")


class ReservationRepository:
    """Accès aux données des réservations. Aucune règle métier, aucun commit()."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def get(self, reservation_id: int) -> Reservation | None:
        return self.db.get(Reservation, reservation_id)

    def get_for_update(self, reservation_id: int) -> Reservation | None:
        """Verrouille la réservation et la relit : sans populate_existing, SQLAlchemy rendrait
        l'objet déjà en mémoire avec son ancien statut."""
        return self.db.scalar(
            select(Reservation)
            .where(Reservation.id == reservation_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )

    def list_ouvertes_de_l_item_for_update(self, item_id: int) -> list[Reservation]:
        """Verrouille et relit, dans l'ordre des id. Verrouiller l'item d'abord."""
        stmt = (
            select(Reservation)
            .where(Reservation.item_id == item_id, Reservation.statut.in_(STATUTS_OUVERTS))
            .order_by(Reservation.id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        return list(self.db.scalars(stmt))

    def list_ouvertes_de_l_utilisateur_for_update(
        self, user_id: int, item_ids: list[int]
    ) -> list[Reservation]:
        """Celles où il est emprunteur, et celles de ses objets (`item_ids`, déjà verrouillés).
        Toujours dans l'ordre des id : deux suppressions qui se croisent ne se bloquent pas."""
        stmt = (
            select(Reservation)
            .options(selectinload(Reservation.item))
            .where(
                or_(Reservation.borrower_id == user_id, Reservation.item_id.in_(item_ids)),
                Reservation.statut.in_(STATUTS_OUVERTS),
            )
            .order_by(Reservation.id)
            .with_for_update(of=Reservation)
            .execution_options(populate_existing=True)
        )
        return list(self.db.scalars(stmt))

    def list_concernant(
        self, user_id: int, *, item_id: int | None = None, skip: int = 0, limit: int = 20
    ) -> list[Reservation]:
        """Les réservations dont cet utilisateur est l'emprunteur ou le propriétaire de l'objet.

        C'est la règle `est_concerne` (services/regles_reservation.py), écrite en SQL pour
        que la pagination ne compte que ces réservations."""
        # selectinload : l'avis de chaque réservation est chargé en une requête (pas de N+1)
        stmt = (
            select(Reservation)
            .join(Item, Item.id == Reservation.item_id)
            .options(selectinload(Reservation.avis))
            .where(or_(Reservation.borrower_id == user_id, Item.owner_id == user_id))
        )
        if item_id is not None:
            stmt = stmt.where(Reservation.item_id == item_id)
        stmt = stmt.order_by(Reservation.date_debut, Reservation.id).offset(skip).limit(limit)
        return list(self.db.scalars(stmt))

    def list_creneaux(self, item_id: int) -> list[Reservation]:
        """Toutes les réservations d'un item, les plus récentes en premier, sans plafond :
        un vieux prêt à clôturer doit rester visible."""
        stmt = (
            select(Reservation)
            # l'item et l'avis servent aux règles (qui peut faire quoi)
            .options(selectinload(Reservation.item), selectinload(Reservation.avis))
            .where(Reservation.item_id == item_id)
            .order_by(Reservation.date_debut.desc(), Reservation.id.desc())
        )
        return list(self.db.scalars(stmt))

    def list_prets(self, owner_id: int) -> list[Reservation]:
        """Toutes les réservations des objets de ce propriétaire, les plus récentes en premier."""
        stmt = (
            select(Reservation)
            .join(Item, Item.id == Reservation.item_id)
            .options(
                selectinload(Reservation.item),
                selectinload(Reservation.borrower),
                selectinload(Reservation.avis),
            )
            .where(Item.owner_id == owner_id)
            .order_by(Reservation.date_debut.desc(), Reservation.id.desc())
        )
        return list(self.db.scalars(stmt))

    def list_emprunts(self, borrower_id: int) -> list[Reservation]:
        """Toutes les réservations de cet emprunteur, les plus récentes en premier."""
        stmt = (
            select(Reservation)
            .options(
                selectinload(Reservation.item).selectinload(Item.owner),
                selectinload(Reservation.avis),
            )
            .where(Reservation.borrower_id == borrower_id)
            .order_by(Reservation.date_debut.desc(), Reservation.id.desc())
        )
        return list(self.db.scalars(stmt))

    def find_chevauchements(self, item_id: int, debut: date, fin: date) -> list[Reservation]:
        """Réservations de l'item qui occupent un créneau et chevauchent [debut, fin).

        Une demande occupe son créneau dès qu'elle est en attente, puis jusqu'à la clôture.
        La base le garantit aussi (contrainte ex_reservations_item_creneau).

        Pas de conflit seulement si le créneau demandé finit avant (ou le jour où)
        l'existant commence, ou commence après (ou le jour où) l'existant finit.
        Il y a donc conflit si : debut < existant.fin ET fin > existant.debut.
        Inégalités strictes : deux réservations jointives ne sont pas en conflit.
        """
        stmt = select(Reservation).where(
            Reservation.item_id == item_id,
            Reservation.statut.in_(STATUTS_OUVERTS),
            Reservation.date_debut < fin,
            Reservation.date_fin > debut,
        )
        return list(self.db.scalars(stmt))

    def add(self, reservation: Reservation) -> Reservation:
        with self.db.begin_nested():
            self.db.add(reservation)
            self.db.flush()
        self.db.refresh(reservation)
        return reservation

    def save(self, reservation: Reservation) -> Reservation:
        """Envoie les modifications en base (autoflush est désactivé : sans ce flush,
        une requête suivante dans la même transaction verrait encore l'ancien statut)."""
        self.db.flush()
        self.db.refresh(reservation)
        return reservation
