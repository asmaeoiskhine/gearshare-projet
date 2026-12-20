"""Matrice d'autorisation : pour chaque ligne, anonyme / propriétaire / autre utilisateur.

| Action                              | Qui a le droit                                  |
|-------------------------------------|-------------------------------------------------|
| GET /items, GET /items/{id}         | tout le monde                                   |
| GET /items/{id}/avis                | tout le monde (sans auteur ni réservation)      |
| GET /items/{id}/creneaux            | connecté (sans emprunteur)                      |
| GET /items/{id}/actions             | connecté                                        |
| POST /items                         | connecté ; propriétaire = l'utilisateur du jeton |
| PUT, PATCH, DELETE /items/{id}      | le propriétaire seulement (sinon 403)           |
|   ... DELETE avec un prêt engagé     | personne (409 pour le propriétaire)             |
| POST /reservations                  | connecté, sauf le propriétaire de l'objet (409) |
| GET /reservations                   | connecté ; seulement celles qui le concernent   |
| GET /reservations/{id}              | l'emprunteur ou le propriétaire (sinon 403)     |
| GET /reservations/prets             | connecté ; seulement ses prêts                  |
| GET /reservations/emprunts          | connecté ; seulement ses emprunts               |
| PATCH /reservations/{id} (annuler)  | l'emprunteur ou le propriétaire (sinon 403)     |
|   ... une demande en attente        | l'emprunteur seulement (sinon 403)              |
|   ... un prêt commencé              | le propriétaire seulement (409 pour l'emprunteur) |
| PATCH /reservations/{id} (accepter, refuser, clôturer) | le propriétaire (sinon 403)  |
| POST /reservations/{id}/paiement    | l'emprunteur (sinon 403)                        |
| GET /auth/me                        | connecté                                        |
| DELETE /auth/me                     | connecté ; seulement son propre compte          |

Les avis, les créneaux, les actions, les prêts et les emprunts sont testés dans
test_feature_mes_reservations.py. Qui peut faire quoi selon le statut d'une réservation :
test_integration_demandes.py.

Le vélo (`item_velo`) appartient à Alice ; Bob l'a réservé (`reservation_active`).
"""
from datetime import date

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.exceptions import AccesRefuse
from app.models import Item, Reservation, User
from app.repositories.item import ItemRepository
from app.repositories.reservation import ReservationRepository
from app.services.item import ItemService
from app.services.reservation import ReservationService

NOUVEL_ITEM = {"titre": "Perceuse", "tarif_jour": 5}
MODIF = {"titre": "Vélo pliant", "tarif_jour": 6}
CRENEAU = {"date_debut": "2026-10-01", "date_fin": "2026-10-03"}
ANNULATION = {"statut": "annulee"}


# --- GET /items et GET /items/{id} : publics ------------------------------------------


@pytest.mark.parametrize("qui", ["client", "client_alice", "client_bob"])
def test_lister_les_items_est_public(request: pytest.FixtureRequest, qui: str, item_velo: Item) -> None:
    response = request.getfixturevalue(qui).get("/items")

    assert response.status_code == 200


@pytest.mark.parametrize("qui", ["client", "client_alice", "client_bob"])
def test_lire_un_item_est_public(request: pytest.FixtureRequest, qui: str, item_velo: Item) -> None:
    response = request.getfixturevalue(qui).get(f"/items/{item_velo.id}")

    assert response.status_code == 200


# --- POST /items ---------------------------------------------------------------------


def test_anonyme_ne_peut_pas_creer_item(client: TestClient) -> None:
    response = client.post("/items", json=NOUVEL_ITEM)

    assert response.status_code == 401
    assert response.headers["WWW-Authenticate"] == "Bearer"


def test_alice_cree_un_item_qui_lui_appartient(client_alice: TestClient, alice: User) -> None:
    response = client_alice.post("/items", json=NOUVEL_ITEM)

    assert response.status_code == 201
    assert response.json()["owner_id"] == alice.id


def test_bob_cree_un_item_qui_lui_appartient(client_bob: TestClient, bob: User) -> None:
    response = client_bob.post("/items", json=NOUVEL_ITEM)

    assert response.status_code == 201
    assert response.json()["owner_id"] == bob.id


def test_owner_id_de_bob_dans_le_corps_avec_le_jeton_d_alice_est_refuse(
    client_alice: TestClient, db: Session, bob: User
) -> None:
    # Nos schémas refusent les champs inconnus (extra="forbid", choix de la séance 1) :
    # l'API ne se contente pas d'ignorer owner_id, elle rejette la requête.
    response = client_alice.post("/items", json={**NOUVEL_ITEM, "owner_id": bob.id})

    assert response.status_code == 422
    assert db.query(Item).filter_by(owner_id=bob.id).count() == 0


# --- PUT / PATCH / DELETE /items/{id} --------------------------------------------------


@pytest.mark.parametrize(
    ("methode", "corps", "attendu_proprietaire"),
    [("put", MODIF, 200), ("patch", {"titre": "Vélo pliant"}, 200), ("delete", None, 204)],
)
@pytest.mark.parametrize(
    ("qui", "attendu_autre"),
    [("client", 401), ("client_bob", 403), ("client_alice", None)],
    ids=["anonyme", "autre-utilisateur", "proprietaire"],
)
def test_ecriture_sur_un_item(
    request: pytest.FixtureRequest,
    item_velo: Item,
    db: Session,
    methode: str,
    corps: dict | None,
    attendu_proprietaire: int,
    qui: str,
    attendu_autre: int | None,
) -> None:
    client: TestClient = request.getfixturevalue(qui)
    kwargs = {"json": corps} if corps is not None else {}

    response = getattr(client, methode)(f"/items/{item_velo.id}", **kwargs)

    attendu = attendu_proprietaire if attendu_autre is None else attendu_autre
    assert response.status_code == attendu
    if attendu_autre is not None:
        # refusé : l'item n'a pas bougé
        db.refresh(item_velo)
        assert item_velo.titre == "Vélo de ville"


# --- POST /reservations ------------------------------------------------------------------


def test_anonyme_ne_peut_pas_reserver(client: TestClient, item_velo: Item) -> None:
    response = client.post("/reservations", json={"item_id": item_velo.id, **CRENEAU})

    assert response.status_code == 401


def test_le_proprietaire_ne_peut_pas_reserver_son_propre_materiel(
    client_alice: TestClient, item_velo: Item
) -> None:
    response = client_alice.post("/reservations", json={"item_id": item_velo.id, **CRENEAU})

    assert response.status_code == 409


def test_bob_reserve_et_devient_l_emprunteur(client_bob: TestClient, item_velo: Item, bob: User) -> None:
    response = client_bob.post("/reservations", json={"item_id": item_velo.id, **CRENEAU})

    assert response.status_code == 201
    assert response.json()["borrower_id"] == bob.id


def test_borrower_id_dans_le_corps_est_refuse(
    client_bob: TestClient, item_velo: Item, alice: User
) -> None:
    response = client_bob.post(
        "/reservations", json={"item_id": item_velo.id, "borrower_id": alice.id, **CRENEAU}
    )

    assert response.status_code == 422


# --- GET /reservations et GET /reservations/{id} ----------------------------------------------


@pytest.mark.parametrize(
    ("qui", "attendu", "nombre"),
    [("client", 401, None), ("client_alice", 200, 1), ("client_bob", 200, 1), ("client_carol", 200, 0)],
)
def test_lister_les_reservations_demande_d_etre_connecte(
    request: pytest.FixtureRequest, qui: str, attendu: int, nombre: int | None,
    reservation_active: Reservation,
) -> None:
    response = request.getfixturevalue(qui).get("/reservations")

    assert response.status_code == attendu
    if nombre is not None:
        assert len(response.json()) == nombre


@pytest.mark.parametrize(
    ("qui", "attendu"),
    [("client", 401), ("client_alice", 200), ("client_bob", 200), ("client_carol", 403)],
)
def test_lire_une_reservation_demande_d_etre_concerne(
    request: pytest.FixtureRequest, qui: str, attendu: int, reservation_active: Reservation
) -> None:
    response = request.getfixturevalue(qui).get(f"/reservations/{reservation_active.id}")

    assert response.status_code == attendu


# --- PATCH /reservations/{id} (annuler) ---------------------------------------------------


@pytest.mark.parametrize(
    ("qui", "attendu"),
    [("client", 401), ("client_carol", 403), ("client_bob", 200), ("client_alice", 200)],
    ids=["anonyme", "autre-utilisateur", "emprunteur", "proprietaire-du-materiel"],
)
def test_annuler_une_reservation(
    request: pytest.FixtureRequest, qui: str, attendu: int, avant_le_pret: date,
    reservation_active: Reservation, db: Session,
) -> None:
    response = request.getfixturevalue(qui).patch(f"/reservations/{reservation_active.id}", json=ANNULATION)

    assert response.status_code == attendu
    db.refresh(reservation_active)
    assert reservation_active.statut == ("annulee" if attendu == 200 else "active")


# --- GET /auth/me ---------------------------------------------------------------------------


@pytest.mark.parametrize(("qui", "attendu"), [("client", None), ("client_alice", "Alice"), ("client_bob", "Bob")])
def test_me_donne_l_identite_du_jeton(request: pytest.FixtureRequest, qui: str, attendu: str | None) -> None:
    response = request.getfixturevalue(qui).get("/auth/me")

    if attendu is None:
        assert response.status_code == 401
    else:
        assert response.json()["display_name"] == attendu


# --- la règle de propriété, dans le service, sans HTTP --------------------------------------


def test_supprimer_l_item_d_un_autre_leve_acces_refuse(db: Session, item_velo: Item, bob: User) -> None:
    service = ItemService(ItemRepository(db), ReservationRepository(db))

    with pytest.raises(AccesRefuse):
        service.supprimer(item_velo.id, current_user_id=bob.id)


def test_modifier_l_item_d_un_autre_leve_acces_refuse(db: Session, item_velo: Item, bob: User) -> None:
    service = ItemService(ItemRepository(db), ReservationRepository(db))

    with pytest.raises(AccesRefuse):
        service.modifier(item_velo.id, {"titre": "Pirate"}, current_user_id=bob.id)


def test_annuler_la_reservation_d_un_autre_leve_acces_refuse(
    db: Session, reservation_active: Reservation, carol: User
) -> None:
    service = ReservationService(ReservationRepository(db), ItemRepository(db))

    with pytest.raises(AccesRefuse):
        service.annuler(
            reservation_active.id, current_user_id=carol.id, aujourdhui=date(2026, 8, 31)
        )
