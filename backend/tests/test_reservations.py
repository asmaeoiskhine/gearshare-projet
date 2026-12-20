"""Tests de contrat de la ressource reservations (repris de la séance 2).

Changements de contrat depuis la séance 2 :
- l'item doit exister ;
- toutes les routes demandent d'être connecté (séance 5) : l'emprunteur vient du jeton,
  les tests passent par `client_bob` (Bob emprunte le vélo d'Alice) ;
- l'annulation passe par PATCH /reservations/{id} avec {"statut": "annulee"}
  (au lieu de POST /reservations/{id}/annuler, qui avait un verbe dans l'URL).
"""
from typing import Any

from datetime import date

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import Item, Reservation, User

ANNULATION = {"statut": "annulee"}


def reservation_valide(item: Item, **champs: Any) -> dict[str, Any]:
    return {"item_id": item.id, "date_debut": "2026-09-01", "date_fin": "2026-09-05", **champs}


def test_creer_une_reservation_renvoie_201_et_statut_en_attente(
    client_bob: TestClient, item_velo: Item, bob: User
) -> None:
    payload = reservation_valide(item_velo)

    response = client_bob.post("/reservations", json=payload)

    corps = response.json()
    assert response.status_code == 201
    assert corps == {
        "id": corps["id"], **payload, "borrower_id": bob.id,
        "statut": "en_attente", "avis": None,
    }


def test_une_reservation_creee_est_relisible_par_get(
    client_bob: TestClient, reservation_active: Reservation
) -> None:
    response = client_bob.get(f"/reservations/{reservation_active.id}")

    assert response.status_code == 200
    assert response.json()["statut"] == "active"


def test_lire_une_reservation_inconnue_renvoie_404(client_bob: TestClient) -> None:
    response = client_bob.get("/reservations/999999")

    assert response.status_code == 404


@pytest.mark.parametrize("reservation_id", ["abc", "0"])
def test_identifiant_de_reservation_invalide_renvoie_422(
    client_bob: TestClient, reservation_id: str
) -> None:
    response = client_bob.get(f"/reservations/{reservation_id}")

    assert response.status_code == 422


@pytest.mark.parametrize(
    ("champs", "champ_en_erreur"),
    [
        ({"date_debut": "2026-09-05", "date_fin": "2026-09-01"}, "body"),
        ({"date_debut": "2026-09-01", "date_fin": "2026-09-01"}, "body"),
        ({"item_id": 0}, "item_id"),
        ({"date_fin": None}, "date_fin"),
        ({"couleur": "rouge"}, "couleur"),
    ],
)
def test_creation_reservation_invalide_renvoie_422(
    client_bob: TestClient, item_velo: Item, bob: User, champs: dict[str, Any], champ_en_erreur: str
) -> None:
    response = client_bob.post("/reservations", json=reservation_valide(item_velo, **champs))

    assert response.status_code == 422
    champs_en_erreur = [erreur["loc"][-1] for erreur in response.json()["detail"]]
    assert champ_en_erreur in champs_en_erreur


def test_reserver_un_item_inconnu_renvoie_404(client_bob: TestClient, bob: User) -> None:
    response = client_bob.post("/reservations", json={
        "item_id": 999999, "date_debut": "2026-09-01", "date_fin": "2026-09-05",
    })

    assert response.status_code == 404


def test_reserver_un_item_indisponible_renvoie_409(
    client_bob: TestClient, db: Session, item_velo: Item, bob: User
) -> None:
    item_velo.disponible = False
    db.flush()

    response = client_bob.post("/reservations", json=reservation_valide(item_velo))

    assert response.status_code == 409


def test_reserver_un_creneau_deja_pris_renvoie_409(
    client_carol: TestClient, reservation_active: Reservation, item_velo: Item
) -> None:
    response = client_carol.post(
        "/reservations",
        json=reservation_valide(item_velo, date_debut="2026-09-03", date_fin="2026-09-08"),
    )

    assert response.status_code == 409
    assert response.json() == {"detail": "Ce créneau est déjà réservé"}


def test_lister_sans_reservation_renvoie_une_liste_vide(client_bob: TestClient) -> None:
    response = client_bob.get("/reservations")

    assert response.status_code == 200
    assert response.json() == []


def test_lister_filtre_par_item(
    client_bob: TestClient, client_alice: TestClient, reservation_active: Reservation, item_velo: Item
) -> None:
    autre_item = client_alice.post("/items", json={"titre": "Perceuse", "tarif_jour": 5}).json()
    client_bob.post("/reservations", json={
        "item_id": autre_item["id"], "date_debut": "2026-10-01", "date_fin": "2026-10-03",
    })

    response = client_bob.get("/reservations", params={"item_id": item_velo.id})

    assert [r["id"] for r in response.json()] == [reservation_active.id]


@pytest.mark.parametrize("params", [{"limit": 0}, {"limit": 500}, {"item_id": 0}, {"skip": -1}])
def test_lister_avec_parametres_hors_bornes_renvoie_422(
    client_bob: TestClient, params: dict[str, int]
) -> None:
    response = client_bob.get("/reservations", params=params)

    assert response.status_code == 422


def test_annuler_une_reservation_renvoie_200_et_statut_annulee(
    client_bob: TestClient, avant_le_pret: date, reservation_active: Reservation
) -> None:
    response = client_bob.patch(f"/reservations/{reservation_active.id}", json=ANNULATION)

    assert response.status_code == 200
    assert response.json()["statut"] == "annulee"


def test_annuler_une_reservation_deja_annulee_renvoie_409(
    client_bob: TestClient, avant_le_pret: date, reservation_active: Reservation
) -> None:
    # Given : la réservation a déjà été annulée une fois.
    client_bob.patch(f"/reservations/{reservation_active.id}", json=ANNULATION)

    # When : on demande une seconde annulation.
    response = client_bob.patch(f"/reservations/{reservation_active.id}", json=ANNULATION)

    # Then : l'API refuse avec un conflit, et la réservation reste annulée.
    assert response.status_code == 409
    assert client_bob.get(f"/reservations/{reservation_active.id}").json()["statut"] == "annulee"


def test_annuler_une_reservation_inconnue_renvoie_404(client_bob: TestClient) -> None:
    response = client_bob.patch("/reservations/999999", json=ANNULATION)

    assert response.status_code == 404


# "terminee" est accepté depuis la feature avis (clôture d'un prêt, tests dans test_feature_avis.py)
@pytest.mark.parametrize("corps", [{"statut": "en_attente"}, {"statut": "rendu"}, {}])
def test_patch_refuse_les_statuts_non_autorises(
    client_bob: TestClient, reservation_active: Reservation, corps: dict[str, str]
) -> None:
    response = client_bob.patch(f"/reservations/{reservation_active.id}", json=corps)

    assert response.status_code == 422
