"""Règles métier des réservations, testées dans le service, sans HTTP.

Le repository n'est pas
mocké : c'est la vraie requête de chevauchement qui est testée, sur la base de test.
"""
from datetime import date

import pytest
from sqlalchemy.orm import Session

from app.core.exceptions import ConflitMetier, RessourceIntrouvable
from app.models import Item, Reservation, User
from app.repositories.item import ItemRepository
from app.repositories.reservation import ReservationRepository
from app.services.reservation import ReservationService


@pytest.fixture
def service(db: Session) -> ReservationService:
    return ReservationService(ReservationRepository(db), ItemRepository(db))


def annuler(service: ReservationService, reservation: Reservation) -> Reservation:
    """L'emprunteur annule la veille du prêt."""
    return service.annuler(
        reservation.id, current_user_id=reservation.borrower_id, aujourdhui=date(2026, 8, 31)
    )


@pytest.mark.parametrize(
    ("debut_demande", "fin_demandee", "chevauche"),
    [
        ("2026-08-28", "2026-08-31", False),  # avant
        ("2026-09-06", "2026-09-08", False),  # après
        ("2026-08-30", "2026-09-03", True),   # chevauchement partiel au début
        ("2026-09-03", "2026-09-08", True),   # chevauchement partiel à la fin
        ("2026-08-30", "2026-09-10", True),   # englobant
        ("2026-09-02", "2026-09-04", True),   # inclus
        ("2026-09-05", "2026-09-08", False),  # jointif après : finit le 5, commence le 5
        ("2026-08-25", "2026-09-01", False),  # jointif avant
    ],
)
def test_detection_chevauchement(
    service: ReservationService,
    reservation_active: Reservation,  # du 2026-09-01 au 2026-09-05
    carol: User,
    debut_demande: str,
    fin_demandee: str,
    chevauche: bool,
) -> None:
    def creer() -> Reservation:
        return service.creer(
            item_id=reservation_active.item_id, borrower_id=carol.id,
            debut=date.fromisoformat(debut_demande), fin=date.fromisoformat(fin_demandee),
        )

    if chevauche:
        with pytest.raises(ConflitMetier, match="déjà réservé"):
            creer()
    else:
        assert creer().statut == "en_attente"


def test_une_reservation_annulee_ne_bloque_plus_le_creneau(
    service: ReservationService, reservation_active: Reservation, carol: User
) -> None:
    annuler(service, reservation_active)

    nouvelle = service.creer(
        item_id=reservation_active.item_id, borrower_id=carol.id,
        debut=date(2026, 9, 1), fin=date(2026, 9, 5),
    )

    assert nouvelle.statut == "en_attente"


def test_reserver_un_item_indisponible_leve_un_conflit(
    service: ReservationService, db: Session, item_velo: Item, bob: User
) -> None:
    item_velo.disponible = False
    db.flush()

    with pytest.raises(ConflitMetier, match="pas disponible"):
        service.creer(item_id=item_velo.id, borrower_id=bob.id,
                      debut=date(2026, 9, 1), fin=date(2026, 9, 5))


def test_reserver_un_item_inconnu_leve_introuvable(service: ReservationService, bob: User) -> None:
    with pytest.raises(RessourceIntrouvable):
        service.creer(item_id=999999, borrower_id=bob.id,
                      debut=date(2026, 9, 1), fin=date(2026, 9, 5))


def test_annuler_deux_fois_leve_un_conflit(
    service: ReservationService, reservation_active: Reservation
) -> None:
    annuler(service, reservation_active)

    with pytest.raises(ConflitMetier):
        annuler(service, reservation_active)
