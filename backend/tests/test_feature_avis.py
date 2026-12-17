"""Feature « avis » : un test par critère d'acceptation.

Rappel des fixtures : le vélo (`item_velo`) appartient à Alice ; Bob l'a réservé
(`reservation_active`) ; Carol n'a rien à voir avec ce prêt.
"""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import Avis, Reservation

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


# --- US-02 — Laisser un avis ------------------------------------------------------------

AVIS = {"note": 4, "commentaire": "Vélo en très bon état, prêteuse ponctuelle."}


@pytest.fixture
def pret_termine(db: Session, reservation_active: Reservation) -> Reservation:
    """Le prêt du vélo d'Alice à Bob, clôturé."""
    reservation_active.statut = "terminee"
    db.flush()
    return reservation_active


def nombre_d_avis(db: Session) -> int:
    return db.query(Avis).count()


def test_ac_02_1_l_emprunteur_laisse_un_avis_avec_commentaire(
    client_bob: TestClient, pret_termine: Reservation, db: Session
) -> None:
    response = client_bob.post(f"/reservations/{pret_termine.id}/avis", json=AVIS)

    corps = response.json()
    assert response.status_code == 201
    assert (corps["reservation_id"], corps["note"], corps["commentaire"]) == (
        pret_termine.id, 4, AVIS["commentaire"],
    )
    assert nombre_d_avis(db) == 1


def test_ac_02_2_le_commentaire_est_facultatif(
    client_bob: TestClient, pret_termine: Reservation
) -> None:
    response = client_bob.post(f"/reservations/{pret_termine.id}/avis", json={"note": 5})

    assert response.status_code == 201
    assert response.json()["commentaire"] is None


def test_ac_02_3_un_anonyme_ne_peut_pas_laisser_d_avis(
    client: TestClient, pret_termine: Reservation, db: Session
) -> None:
    response = client.post(f"/reservations/{pret_termine.id}/avis", json=AVIS)

    assert response.status_code == 401
    assert nombre_d_avis(db) == 0


@pytest.mark.parametrize("qui", ["client_alice", "client_carol"], ids=["preteur", "autre-utilisateur"])
def test_ac_02_4_seul_l_emprunteur_peut_laisser_un_avis(
    request: pytest.FixtureRequest, qui: str, pret_termine: Reservation, db: Session
) -> None:
    response = request.getfixturevalue(qui).post(f"/reservations/{pret_termine.id}/avis", json=AVIS)

    assert response.status_code == 403
    assert nombre_d_avis(db) == 0


@pytest.mark.parametrize("statut", ["active", "annulee"])
def test_ac_02_5_un_pret_non_termine_ne_peut_pas_etre_note(
    client_bob: TestClient, reservation_active: Reservation, db: Session, statut: str
) -> None:
    reservation_active.statut = statut
    db.flush()

    response = client_bob.post(f"/reservations/{reservation_active.id}/avis", json=AVIS)

    assert response.status_code == 409
    assert nombre_d_avis(db) == 0


def test_ac_02_6_un_second_avis_est_refuse(
    client_bob: TestClient, pret_termine: Reservation, db: Session
) -> None:
    premier = client_bob.post(f"/reservations/{pret_termine.id}/avis", json=AVIS)

    second = client_bob.post(f"/reservations/{pret_termine.id}/avis", json={"note": 1})

    assert premier.status_code == 201
    assert second.status_code == 409
    assert [a.note for a in db.query(Avis).all()] == [4]  # le premier avis est inchangé


@pytest.mark.parametrize("note", [0, 6, 3.5, "4", None])
def test_ac_02_7_une_note_invalide_est_refusee(
    client_bob: TestClient, pret_termine: Reservation, db: Session, note: object
) -> None:
    response = client_bob.post(f"/reservations/{pret_termine.id}/avis", json={"note": note})

    assert response.status_code == 422
    assert nombre_d_avis(db) == 0


def test_ac_02_7_un_commentaire_trop_long_est_refuse(
    client_bob: TestClient, pret_termine: Reservation
) -> None:
    response = client_bob.post(
        f"/reservations/{pret_termine.id}/avis", json={"note": 4, "commentaire": "x" * 1001}
    )

    assert response.status_code == 422


def test_ac_02_8_avis_sur_une_reservation_inexistante(client_bob: TestClient) -> None:
    response = client_bob.post("/reservations/999999/avis", json=AVIS)

    assert response.status_code == 404


def test_l_avis_apparait_dans_la_reservation(
    client_bob: TestClient, pret_termine: Reservation
) -> None:
    client_bob.post(f"/reservations/{pret_termine.id}/avis", json=AVIS)

    reservations = client_bob.get("/reservations", params={"item_id": pret_termine.item_id}).json()

    assert reservations[0]["avis"]["note"] == 4
