"""Feature « Mes réservations » : un test par critère d'acceptation (docs/features/mes-reservations).

Ces tests prouvent les données et les refus de l'API. L'affichage est testé dans frontend/tests.
Le vélo (`item_velo`) appartient à Alice ; Bob l'emprunte ; Carol n'est pas concernée.
"""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import Avis, Reservation

# --- US-05 — Ne voir que les actions qui me sont permises : les refus -------------------------


def test_ac_05_7_un_second_avis_est_refuse_et_le_premier_inchange(
    client_bob: TestClient, db: Session, pret_termine: Reservation
) -> None:
    url = f"/reservations/{pret_termine.id}/avis"
    assert client_bob.post(url, json={"note": 5, "commentaire": "Parfait"}).status_code == 201

    response = client_bob.post(url, json={"note": 1, "commentaire": "Nul"})

    assert response.status_code == 409
    db.expire_all()
    assert [(a.note, a.commentaire) for a in db.query(Avis).all()] == [(5, "Parfait")]


@pytest.mark.parametrize(
    ("qui", "statut_initial", "action"),
    [
        ("client_carol", "active", "annulee"),
        ("client_carol", "active", "terminee"),
        ("client_carol", "terminee", "avis"),
        ("client_bob", "active", "terminee"),
        ("client_alice", "terminee", "avis"),
    ],
)
def test_ac_05_8_une_action_non_permise_est_refusee_et_rien_ne_change(
    request: pytest.FixtureRequest, db: Session, reservation_active: Reservation,
    qui: str, statut_initial: str, action: str,
) -> None:
    reservation_active.statut = statut_initial
    db.flush()
    client = request.getfixturevalue(qui)
    url = f"/reservations/{reservation_active.id}"

    if action == "avis":
        response = client.post(f"{url}/avis", json={"note": 4})
    else:
        response = client.patch(url, json={"statut": action})

    assert response.status_code == 403
    db.refresh(reservation_active)
    assert reservation_active.statut == statut_initial
    assert db.query(Avis).count() == 0


@pytest.mark.parametrize("note", [0, 6, 3.5, "3,5"])
def test_ac_05_9_une_note_invalide_ne_cree_aucun_avis(
    client_bob: TestClient, db: Session, pret_termine: Reservation, note: object
) -> None:
    response = client_bob.post(f"/reservations/{pret_termine.id}/avis", json={"note": note})

    assert response.status_code == 422
    assert db.query(Avis).count() == 0
