"""Tests de contrat de la ressource items (repris de la séance 2).

Ce qui a changé depuis la séance 2, à cause du nouveau contrat :
- un item a un propriétaire : `owner_id` est obligatoire à la création ;
- `tarif_jour` est un Numeric en base : l'API le renvoie en chaîne ("8.50") ;
- les identifiants sont attribués par PostgreSQL : on ne suppose plus qu'ils valent 1 ;
- l'état initial se construit avec la session de test (`db`) au lieu de `storage`.
"""
from decimal import Decimal
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import Item, User


def item_valide(owner: User, **champs: Any) -> dict[str, Any]:
    return {
        "owner_id": owner.id, "titre": "Vélo de ville", "description": "Trois vitesses",
        "tarif_jour": 8.5, **champs,
    }


def test_creer_un_item_renvoie_201_et_l_item(client: TestClient, alice: User) -> None:
    response = client.post("/items", json=item_valide(alice))

    corps = response.json()
    assert response.status_code == 201
    assert corps["titre"] == "Vélo de ville"
    assert corps["tarif_jour"] == "8.50"
    assert corps["disponible"] is True
    assert corps["owner"] == {"id": alice.id, "display_name": "Alice"}


def test_un_item_cree_est_bien_en_base(client: TestClient, db: Session, alice: User) -> None:
    item_id = client.post("/items", json=item_valide(alice)).json()["id"]

    en_base = db.get(Item, item_id)
    assert en_base is not None
    assert en_base.tarif_jour == Decimal("8.50")


def test_la_representation_du_proprietaire_ne_fuit_ni_email_ni_hash(
    client: TestClient, item_velo: Item
) -> None:
    owner = client.get(f"/items/{item_velo.id}").json()["owner"]

    assert set(owner) == {"id", "display_name"}


def test_un_item_cree_est_relisible_par_get(client: TestClient, item_velo: Item) -> None:
    response = client.get(f"/items/{item_velo.id}")

    assert response.status_code == 200
    assert response.json()["titre"] == item_velo.titre


def test_lire_un_item_inconnu_renvoie_404(client: TestClient) -> None:
    response = client.get("/items/999999")

    assert response.status_code == 404
    assert response.json() == {"detail": "Item 999999 introuvable"}


@pytest.mark.parametrize("item_id", ["abc", "0", "-1"])
def test_identifiant_invalide_renvoie_422(client: TestClient, item_id: str) -> None:
    response = client.get(f"/items/{item_id}")

    assert response.status_code == 422


@pytest.mark.parametrize(
    ("champs", "champ_en_erreur"),
    [
        ({"titre": "ab"}, "titre"),
        ({"tarif_jour": 0}, "tarif_jour"),
        ({"tarif_jour": -3}, "tarif_jour"),
        ({"tarif_jour": 8.555}, "tarif_jour"),
        ({"couleur": "rouge"}, "couleur"),
    ],
)
def test_creation_item_invalide_renvoie_422(
    client: TestClient, alice: User, champs: dict[str, Any], champ_en_erreur: str
) -> None:
    response = client.post("/items", json=item_valide(alice, **champs))

    assert response.status_code == 422
    champs_en_erreur = [erreur["loc"][-1] for erreur in response.json()["detail"]]
    assert champ_en_erreur in champs_en_erreur


def test_creation_sans_tarif_renvoie_422(client: TestClient, alice: User) -> None:
    payload = item_valide(alice)
    del payload["tarif_jour"]

    response = client.post("/items", json=payload)

    assert response.status_code == 422


def test_creation_sans_proprietaire_renvoie_422(client: TestClient) -> None:
    response = client.post("/items", json={"titre": "Vélo de ville", "tarif_jour": 8.5})

    assert response.status_code == 422
    assert "owner_id" in [erreur["loc"][-1] for erreur in response.json()["detail"]]


def test_creation_avec_un_proprietaire_inconnu_renvoie_404_et_n_ecrit_rien(
    client: TestClient, db: Session
) -> None:
    response = client.post("/items", json={"owner_id": 999999, "titre": "Fantôme", "tarif_jour": 3})

    assert response.status_code == 404
    assert db.query(Item).filter_by(titre="Fantôme").count() == 0


def test_lister_une_api_vide_renvoie_une_liste_vide(client: TestClient) -> None:
    response = client.get("/items")

    assert response.status_code == 200
    assert response.json() == []


def test_lister_retourne_les_items_crees(client: TestClient, item_velo: Item) -> None:
    response = client.get("/items")

    assert [item["id"] for item in response.json()] == [item_velo.id]


@pytest.mark.parametrize("params", [{"limit": 0}, {"limit": 500}, {"skip": -1}])
def test_lister_avec_parametres_hors_bornes_renvoie_422(
    client: TestClient, params: dict[str, int]
) -> None:
    response = client.get("/items", params=params)

    assert response.status_code == 422


def test_lister_avec_skip_saute_les_premiers(client: TestClient, db: Session, alice: User) -> None:
    # Given : cinquante items, insérés directement par la session de test.
    items = [Item(owner_id=alice.id, titre=f"Item {i}", tarif_jour=Decimal(5)) for i in range(1, 51)]
    db.add_all(items)
    db.flush()

    response = client.get("/items", params={"skip": 40, "limit": 20})

    assert [item["titre"] for item in response.json()] == [f"Item {i}" for i in range(41, 51)]


def test_lister_filtre_par_titre_sans_tenir_compte_de_la_casse(
    client: TestClient, alice: User, item_velo: Item
) -> None:
    client.post("/items", json=item_valide(alice, titre="Perceuse"))

    response = client.get("/items", params={"q": "VILLE"})

    assert [item["titre"] for item in response.json()] == ["Vélo de ville"]


def test_lister_filtre_par_disponibilite(client: TestClient, alice: User, item_velo: Item) -> None:
    client.post("/items", json=item_valide(alice, titre="Perceuse", disponible=False))

    response = client.get("/items", params={"disponible": False})

    assert [item["titre"] for item in response.json()] == ["Perceuse"]


def test_put_remplace_tous_les_champs(client: TestClient, item_velo: Item) -> None:
    response = client.put(f"/items/{item_velo.id}", json={"titre": "Vélo pliant", "tarif_jour": 6.0})

    corps = response.json()
    assert response.status_code == 200
    assert (corps["titre"], corps["description"], corps["tarif_jour"], corps["disponible"]) == (
        "Vélo pliant", None, "6.00", True,
    )


def test_put_sans_champ_obligatoire_renvoie_422(client: TestClient, item_velo: Item) -> None:
    response = client.put(f"/items/{item_velo.id}", json={"titre": "Vélo pliant"})

    assert response.status_code == 422


def test_put_item_inconnu_renvoie_404(client: TestClient) -> None:
    response = client.put("/items/999999", json={"titre": "Vélo pliant", "tarif_jour": 6.0})

    assert response.status_code == 404


def test_patch_ne_modifie_que_les_champs_envoyes(client: TestClient, item_velo: Item) -> None:
    response = client.patch(f"/items/{item_velo.id}", json={"titre": "Vélo pliant"})

    corps = response.json()
    assert response.status_code == 200
    assert corps["titre"] == "Vélo pliant"
    assert corps["description"] == "Trois vitesses"
    assert corps["tarif_jour"] == "8.50"


def test_patch_item_inconnu_renvoie_404(client: TestClient) -> None:
    response = client.patch("/items/999999", json={"titre": "Vélo pliant"})

    assert response.status_code == 404


def test_supprimer_un_item_renvoie_204_puis_404_a_la_lecture(
    client: TestClient, item_velo: Item
) -> None:
    suppression = client.delete(f"/items/{item_velo.id}")
    lecture = client.get(f"/items/{item_velo.id}")

    assert suppression.status_code == 204
    assert lecture.status_code == 404


def test_supprimer_un_item_inconnu_renvoie_404(client: TestClient) -> None:
    response = client.delete("/items/999999")

    assert response.status_code == 404
