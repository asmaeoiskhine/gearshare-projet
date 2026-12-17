"""Filets de sécurité de la base pour la feature avis.

Le service bloque déjà le doublon et la note invalide : ces tests vérifient que la base,
elle aussi, les refuse. Sans eux, retirer la contrainte UNIQUE ou CHECK du modèle ne ferait
échouer aucun test.
"""
import pytest
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import Avis, Reservation



def test_ac_02_6_la_base_refuse_deux_avis_pour_la_meme_reservation(
    db: Session, pret_termine: Reservation
) -> None:
    db.add(Avis(reservation_id=pret_termine.id, note=4))
    db.flush()

    db.add(Avis(reservation_id=pret_termine.id, note=1))
    with pytest.raises(IntegrityError, match="uq_avis_reservation_id"):
        db.flush()
    db.rollback()


@pytest.mark.parametrize("note", [0, 6, -1])
def test_ac_02_7_la_base_refuse_une_note_hors_bornes(
    db: Session, pret_termine: Reservation, note: int
) -> None:
    db.add(Avis(reservation_id=pret_termine.id, note=note))
    with pytest.raises(IntegrityError, match="ck_avis_note"):
        db.flush()
    db.rollback()


def test_supprimer_la_reservation_supprime_son_avis(db: Session, pret_termine: Reservation) -> None:
    db.add(Avis(reservation_id=pret_termine.id, note=5))
    db.flush()

    db.delete(pret_termine)
    db.flush()

    assert db.query(Avis).count() == 0


def test_la_base_refuse_un_commentaire_de_plus_de_1000_caracteres(
    db: Session, pret_termine: Reservation
) -> None:
    db.add(Avis(reservation_id=pret_termine.id, note=4, commentaire="x" * 1001))
    with pytest.raises(IntegrityError, match="ck_avis_commentaire_longueur"):
        db.flush()
    db.rollback()
