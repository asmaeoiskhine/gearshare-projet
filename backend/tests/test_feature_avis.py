"""Feature « avis » : un test par critère d'acceptation.

Rappel des fixtures : le vélo (`item_velo`) appartient à Alice ; Bob l'a réservé
(`reservation_active`) ; Carol n'a rien à voir avec ce prêt.
"""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import Reservation

TERMINER = {"statut": "terminee"}


# --- US-01 — Clôturer un prêt ----------------------------------------------------------


def test_ac_01_1_le_proprietaire_cloture_un_pret_actif(
    client_alice: TestClient, reservation_active: Reservation, db: Session
) -> None:
    response = client_alice.patch(f"/reservations/{reservation_active.id}", json=TERMINER)

    assert response.status_code == 200
    assert response.json()["statut"] == "terminee"
    db.refresh(reservation_active)
    assert reservation_active.statut == "terminee"


def test_ac_01_2_un_anonyme_ne_peut_pas_cloturer(
    client: TestClient, reservation_active: Reservation, db: Session
) -> None:
    response = client.patch(f"/reservations/{reservation_active.id}", json=TERMINER)

    assert response.status_code == 401
    db.refresh(reservation_active)
    assert reservation_active.statut == "active"


@pytest.mark.parametrize("qui", ["client_bob", "client_carol"], ids=["emprunteur", "autre-utilisateur"])
def test_ac_01_3_seul_le_proprietaire_peut_cloturer(
    request: pytest.FixtureRequest, qui: str, reservation_active: Reservation, db: Session
) -> None:
    response = request.getfixturevalue(qui).patch(f"/reservations/{reservation_active.id}", json=TERMINER)

    assert response.status_code == 403
    db.refresh(reservation_active)
    assert reservation_active.statut == "active"


@pytest.mark.parametrize("statut", ["annulee", "terminee"])
def test_ac_01_4_seul_un_pret_actif_peut_etre_cloture(
    client_alice: TestClient, reservation_active: Reservation, db: Session, statut: str
) -> None:
    reservation_active.statut = statut
    db.flush()

    response = client_alice.patch(f"/reservations/{reservation_active.id}", json=TERMINER)

    assert response.status_code == 409
    db.refresh(reservation_active)
    assert reservation_active.statut == statut


def test_ac_01_5_cloturer_une_reservation_inexistante(client_alice: TestClient) -> None:
    response = client_alice.patch("/reservations/999999", json=TERMINER)

    assert response.status_code == 404
