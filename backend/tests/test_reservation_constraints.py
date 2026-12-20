"""Database-level guarantees for active and pending reservation time slots."""
from datetime import date

import pytest
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import Item, Reservation, User


def _reservation(
    item: Item, borrower: User, status: str, start: date, end: date
) -> Reservation:
    return Reservation(
        item_id=item.id,
        borrower_id=borrower.id,
        statut=status,
        date_debut=start,
        date_fin=end,
    )


@pytest.mark.parametrize(
    ("existing_status", "new_status"),
    [
        ("active", "active"),
        ("active", "en_attente"),
        ("en_attente", "active"),
        ("en_attente", "en_attente"),
        ("a_payer", "active"),
        ("active", "a_payer"),
    ],
)
def test_la_base_refuse_les_creneaux_actifs_ou_en_attente_qui_se_chevauchent(
    db: Session,
    item_velo: Item,
    bob: User,
    carol: User,
    existing_status: str,
    new_status: str,
) -> None:
    db.add(_reservation(
        item_velo, bob, existing_status, date(2026, 9, 1), date(2026, 9, 5)
    ))
    db.flush()

    with pytest.raises(IntegrityError) as erreur:
        with db.begin_nested():
            db.add(_reservation(
                item_velo, carol, new_status, date(2026, 9, 3), date(2026, 9, 8)
            ))
            db.flush()

    assert erreur.value.orig.diag.constraint_name == "ex_reservations_item_creneau"


def test_deux_creneaux_adjacents_ne_se_chevauchent_pas(
    db: Session, item_velo: Item, bob: User, carol: User
) -> None:
    db.add(_reservation(
        item_velo, bob, "en_attente", date(2026, 9, 1), date(2026, 9, 5)
    ))
    db.add(_reservation(
        item_velo, carol, "active", date(2026, 9, 5), date(2026, 9, 8)
    ))

    db.flush()

    assert db.query(Reservation).count() == 2


def test_statut_par_defaut_est_en_attente(
    db: Session, item_velo: Item, bob: User
) -> None:
    reservation = Reservation(
        item_id=item_velo.id,
        borrower_id=bob.id,
        date_debut=date(2026, 9, 1),
        date_fin=date(2026, 9, 5),
    )
    db.add(reservation)
    db.flush()

    assert reservation.statut == "en_attente"
