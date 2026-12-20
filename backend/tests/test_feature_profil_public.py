from datetime import date
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import Avis, Item, Reservation, User


def test_ac_01_1_profil_public_affiche_ses_avis_sans_donnees_privees(
    client: TestClient,
    alice: User,
    bob: User,
    carol: User,
    db: Session,
    item_velo: Item,
    reservation_active: Reservation,
) -> None:
    alice.establishment = "ESIEE Paris"
    avis_recu = Avis(reservation_id=reservation_active.id, note=5, commentaire="Très bien")
    db.add(avis_recu)
    db.flush()
    autre_item = Item(
        owner_id=carol.id,
        titre="Tente",
        tarif_jour=Decimal("3.00"),
    )
    db.add(autre_item)
    db.flush()
    autre_reservation = Reservation(
        item_id=autre_item.id,
        borrower_id=bob.id,
        date_debut=date(2026, 10, 1),
        date_fin=date(2026, 10, 3),
        statut="terminee",
    )
    db.add(autre_reservation)
    db.flush()
    db.add(Avis(reservation_id=autre_reservation.id, note=1, commentaire="Autre objet"))
    db.flush()

    response = client.get(f"/users/{alice.id}/profile")

    assert response.status_code == 200
    profil = response.json()
    assert profil["id"] == alice.id
    assert profil["display_name"] == "Alice"
    assert profil["establishment"] == "ESIEE Paris"
    assert len(profil["avis"]) == 1
    assert {
        key: profil["avis"][0][key]
        for key in ("item_id", "item_titre", "note", "commentaire")
    } == {
        "item_id": item_velo.id,
        "item_titre": "Vélo de ville",
        "note": 5,
        "commentaire": "Très bien",
    }
    assert profil["avis"][0]["date_avis"]
    assert "email" not in profil
    assert "borrower_id" not in response.text


def test_ac_01_2_profil_public_sans_etablissement_ni_avis(
    client: TestClient, alice: User
) -> None:
    response = client.get(f"/users/{alice.id}/profile")

    assert response.status_code == 200
    assert response.json() == {
        "id": alice.id,
        "display_name": "Alice",
        "establishment": None,
        "avis": [],
    }


def test_ac_01_3_un_profil_inexistant_renvoie_404(client: TestClient) -> None:
    response = client.get("/users/999/profile")

    assert response.status_code == 404


def test_ac_02_1_l_utilisateur_peut_modifier_et_effacer_son_etablissement(
    client_alice: TestClient, alice: User, db: Session
) -> None:
    response = client_alice.put(
        "/auth/me/establishment", json={"establishment": "  ESIEE Paris  "}
    )

    assert response.status_code == 200
    assert response.json()["establishment"] == "ESIEE Paris"
    db.refresh(alice)
    assert alice.establishment == "ESIEE Paris"

    response = client_alice.put("/auth/me/establishment", json={"establishment": None})

    assert response.status_code == 200
    assert response.json()["establishment"] is None


def test_ac_02_2_un_anonyme_ne_peut_pas_modifier_son_etablissement(
    client: TestClient, alice: User, db: Session
) -> None:
    response = client.put(
        "/auth/me/establishment", json={"establishment": "ESIEE Paris"}
    )

    assert response.status_code == 401
    db.refresh(alice)
    assert alice.establishment is None


@pytest.mark.parametrize(
    "etablissement",
    ["x" * 121, "ESIEE\x00Paris"],
    ids=["trop-long", "caractere-nul"],
)
def test_ac_02_3_un_etablissement_invalide_est_refuse(
    client_alice: TestClient, etablissement: str, alice: User, db: Session
) -> None:
    response = client_alice.put(
        "/auth/me/establishment", json={"establishment": etablissement}
    )

    assert response.status_code == 422
    db.refresh(alice)
    assert alice.establishment is None
