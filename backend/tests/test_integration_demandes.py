"""Mes réservations avec les demandes et le paiement (docs/features/mes-reservations/integration.md).

Le vélo (`item_velo`) appartient à Alice ; Bob fait la demande ; Carol n'est pas concernée.
"""
from datetime import date

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import Avis, Reservation
from tests.test_feature_paiement_stripe import _configure_stripe

STATUTS_DES_DEMANDES = ["en_attente", "a_payer", "refusee"]


# --- Erreurs 500 apparues à la fusion ---------------------------------------------------------


@pytest.mark.parametrize(("statut", "attendu"), [("active", "a_payer"), ("refusee", "refusee")])
def test_accepter_ou_refuser_une_demande_ne_plante_pas(
    client_alice: TestClient, reservation_en_attente: Reservation, statut: str, attendu: str
) -> None:
    response = client_alice.patch(
        f"/reservations/{reservation_en_attente.id}", json={"statut": statut}
    )

    assert response.status_code == 200
    assert response.json()["statut"] == attendu


@pytest.mark.parametrize("statut", STATUTS_DES_DEMANDES)
def test_les_creneaux_avec_une_demande_ne_plantent_pas(
    client_carol: TestClient, db: Session, reservation_en_attente: Reservation, statut: str
) -> None:
    reservation_en_attente.statut = statut
    db.flush()

    response = client_carol.get(f"/items/{reservation_en_attente.item_id}/creneaux")

    assert response.status_code == 200
    assert [c["statut"] for c in response.json()] == [statut]


@pytest.mark.parametrize("statut", STATUTS_DES_DEMANDES)
def test_mes_emprunts_avec_une_demande_ne_plante_pas(
    client_bob: TestClient, db: Session, reservation_en_attente: Reservation, statut: str
) -> None:
    reservation_en_attente.statut = statut
    db.flush()

    response = client_bob.get("/reservations/emprunts")

    assert response.status_code == 200
    assert [e["statut"] for e in response.json()] == [statut]


@pytest.mark.parametrize("statut", STATUTS_DES_DEMANDES)
def test_mes_prets_avec_une_demande_ne_plante_pas(
    client_alice: TestClient, db: Session, reservation_en_attente: Reservation, statut: str
) -> None:
    reservation_en_attente.statut = statut
    db.flush()

    response = client_alice.get("/reservations/prets")

    assert response.status_code == 200
    (groupe,) = response.json()
    assert [p["statut"] for p in groupe["prets"]] == [statut]


# --- Les actions annoncées sont celles que l'API accepte --------------------------------------

# (statut, personne) -> actions permises. Tout ce qui n'est pas ici est refusé.
PERMIS = {
    ("en_attente", "client_alice"): {"accepter", "refuser"},
    ("en_attente", "client_bob"): {"annuler"},
    ("a_payer", "client_bob"): {"payer"},
    ("active", "client_alice"): {"annuler", "cloturer"},
    ("active", "client_bob"): {"annuler"},
    ("terminee", "client_bob"): {"laisser_avis"},
}
STATUT_DEMANDE = {
    "accepter": "active", "refuser": "refusee", "annuler": "annulee", "cloturer": "terminee",
}
ACTIONS = [*STATUT_DEMANDE, "payer", "laisser_avis"]
# Qui a le droit de faire l'action, si le statut s'y prête. Les autres reçoivent toujours 403.
A_LE_DROIT = {
    "accepter": {"client_alice"},
    "refuser": {"client_alice"},
    "annuler": {"client_alice", "client_bob"},
    "cloturer": {"client_alice"},
    "payer": {"client_bob"},
    "laisser_avis": {"client_bob"},
}


def code_du_refus(statut: str, qui: str, action: str) -> int:
    """403 : pas le droit. 409 : le droit, mais pas dans ce statut."""
    if (statut, qui, action) == ("en_attente", "client_alice", "annuler"):
        return 403  # une demande ne s'annule que par l'emprunteur
    return 409 if qui in A_LE_DROIT[action] else 403


@pytest.mark.parametrize("action", ACTIONS)
@pytest.mark.parametrize("qui", ["client_alice", "client_bob", "client_carol"])
@pytest.mark.parametrize(
    "statut", ["en_attente", "a_payer", "active", "refusee", "annulee", "terminee"]
)
def test_l_action_annoncee_est_celle_que_l_api_accepte(
    request: pytest.FixtureRequest, db: Session, monkeypatch: pytest.MonkeyPatch,
    avant_le_pret: date, reservation_en_attente: Reservation, statut: str, qui: str, action: str,
) -> None:
    _configure_stripe(monkeypatch)  # faux client Stripe, aucun appel réel
    reservation_en_attente.statut = statut
    db.flush()
    client = request.getfixturevalue(qui)
    url = f"/reservations/{reservation_en_attente.id}"
    attendu = action in PERMIS.get((statut, qui), set())

    (creneau,) = client.get(f"/items/{reservation_en_attente.item_id}/creneaux").json()
    assert creneau[f"peut_{action}"] is attendu

    if action == "payer":
        response = client.post(f"{url}/paiement")
    elif action == "laisser_avis":
        response = client.post(f"{url}/avis", json={"note": 4})
    else:
        response = client.patch(url, json={"statut": STATUT_DEMANDE[action]})

    if attendu:
        assert response.is_success
    else:
        assert response.status_code == code_du_refus(statut, qui, action)
        db.refresh(reservation_en_attente)
        assert reservation_en_attente.statut == statut
        assert db.query(Avis).count() == 0


@pytest.mark.parametrize("qui", ["client_alice", "client_carol"])
def test_seul_l_emprunteur_annule_une_demande_en_attente(
    request: pytest.FixtureRequest, reservation_en_attente: Reservation, qui: str
) -> None:
    response = request.getfixturevalue(qui).patch(
        f"/reservations/{reservation_en_attente.id}", json={"statut": "annulee"}
    )

    assert response.status_code == 403
    assert response.json() == {"detail": "Seul l'emprunteur peut annuler une demande en attente"}
