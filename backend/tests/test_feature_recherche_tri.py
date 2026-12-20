"""Feature « Rechercher et trier les annonces » : docs/features/recherche-tri/."""
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import Item, User
from tests.test_feature_supprimer_compte import marquer_supprime

# created_at vaut now() de la transaction : sans date explicite, tous les objets d'un test ont
# la même. Un test qui porte sur la date la fixe donc lui-même.
HIER = datetime(2026, 9, 2, 12, tzinfo=timezone.utc)
AUJOURD_HUI = datetime(2026, 9, 3, 12, tzinfo=timezone.utc)


def creer(
    db: Session, proprietaire: User, titre: str, prix: str = "5.00", **champs: Any
) -> Item:
    item = Item(owner_id=proprietaire.id, titre=titre, tarif_jour=Decimal(prix), **champs)
    db.add(item)
    db.flush()
    return item


def titres(client: TestClient, **params: Any) -> list[str]:
    response = client.get("/items", params=params)
    assert response.status_code == 200
    return [item["titre"] for item in response.json()]


# --- L'ordre par défaut ------------------------------------------------------------------------


def test_ac_02_10_le_plus_recent_d_abord_par_defaut(
    client: TestClient, db: Session, alice: User
) -> None:
    # Le plus récent est créé en premier : il a le plus petit id.
    creer(db, alice, "Publié aujourd'hui", created_at=AUJOURD_HUI)
    creer(db, alice, "Publié hier", created_at=HIER)

    assert titres(client) == ["Publié aujourd'hui", "Publié hier"]


def test_ac_02_15_un_objet_disponible_passe_avant_un_indisponible_plus_recent(
    client: TestClient, db: Session, alice: User
) -> None:
    creer(db, alice, "Disponible", created_at=HIER)
    creer(db, alice, "Indisponible", created_at=AUJOURD_HUI, disponible=False)

    assert titres(client) == ["Disponible", "Indisponible"]


def test_ac_03_1_et_03_2_vingt_et_un_objets_sur_deux_pages(
    client: TestClient, db: Session, alice: User
) -> None:
    attendus = [creer(db, alice, f"Objet {i}").titre for i in range(21)][::-1]

    # La page demande un objet de plus qu'elle n'en affiche, pour savoir s'il y a une suite.
    assert titres(client, limit=21) == attendus
    assert titres(client, skip=20, limit=21) == attendus[20:]


# --- US-01 — Rechercher un objet par mot clé ---------------------------------------------------


def test_ac_01_1_la_recherche_ne_montre_que_les_objets_qui_correspondent(
    client: TestClient, db: Session, alice: User
) -> None:
    creer(db, alice, "Vélo de ville")
    creer(db, alice, "Perceuse")

    assert titres(client, q="vélo") == ["Vélo de ville"]


def test_ac_01_2_un_mot_de_la_description_suffit(
    client: TestClient, db: Session, alice: User
) -> None:
    creer(db, alice, "Tente", description="Idéale pour le camping")
    creer(db, alice, "Perceuse", description="Sans fil")

    assert titres(client, q="camping") == ["Tente"]


def test_ac_01_3_tous_les_mots_sont_exiges_dans_n_importe_quel_ordre(
    client: TestClient, db: Session, alice: User
) -> None:
    creer(db, alice, "Vélo de ville")
    creer(db, alice, "Vélo de course")

    assert titres(client, q="ville vélo") == ["Vélo de ville"]


def test_ac_01_3_un_mot_dans_le_titre_et_l_autre_dans_la_description(
    client: TestClient, db: Session, alice: User
) -> None:
    creer(db, alice, "Vélo", description="Pour la ville")
    creer(db, alice, "Vélo de course", description="Pour la route")

    assert titres(client, q="ville vélo") == ["Vélo"]


@pytest.mark.parametrize("q", ["VILLE", "VÉLO"])
def test_ac_01_4_les_majuscules_ne_comptent_pas(
    client: TestClient, db: Session, alice: User, q: str
) -> None:
    creer(db, alice, "Vélo de ville")
    creer(db, alice, "Perceuse")

    assert titres(client, q=q) == ["Vélo de ville"]


def test_ac_01_5_une_partie_de_mot_suffit(client: TestClient, db: Session, alice: User) -> None:
    creer(db, alice, "Lot de vélos")
    creer(db, alice, "Perceuse")

    assert titres(client, q="vélo") == ["Lot de vélos"]


def test_ac_01_6_le_pourcent_est_un_caractere_ordinaire(
    client: TestClient, db: Session, alice: User
) -> None:
    creer(db, alice, "Remise 50%")
    creer(db, alice, "Perceuse")

    assert titres(client, q="%") == ["Remise 50%"]


def test_ac_01_7_le_tiret_bas_est_un_caractere_ordinaire(
    client: TestClient, db: Session, alice: User
) -> None:
    creer(db, alice, "cable_usb")
    creer(db, alice, "Perceuse")

    assert titres(client, q="_") == ["cable_usb"]


@pytest.mark.parametrize(("q", "attendu"), [("/", "Clé 10/12"), ("\\", "Câble A\\B")])
def test_les_caracteres_d_echappement_sont_ordinaires(
    client: TestClient, db: Session, alice: User, q: str, attendu: str
) -> None:
    for titre in ["Clé 10/12", "Câble A\\B", "Perceuse"]:
        creer(db, alice, titre)

    assert titres(client, q=q) == [attendu]


@pytest.mark.parametrize("q", ["", "   ", " " * 121])
def test_ac_01_8_une_recherche_vide_renvoie_tout(
    client: TestClient, db: Session, alice: User, q: str
) -> None:
    creer(db, alice, "Vélo de ville")
    creer(db, alice, "Perceuse")

    assert titres(client, q=q) == ["Perceuse", "Vélo de ville"]


def test_ac_01_9_une_recherche_sans_resultat_renvoie_une_liste_vide(
    client: TestClient, item_velo: Item
) -> None:
    assert titres(client, q="trottinette") == []


def test_ac_01_10_plus_de_120_caracteres_est_refuse(client: TestClient, item_velo: Item) -> None:
    response = client.get("/items", params={"q": "a" * 121})

    assert response.status_code == 422


def test_ac_01_11_120_caracteres_ou_un_seul_sont_acceptes(
    client: TestClient, db: Session, alice: User
) -> None:
    creer(db, alice, "a" * 120)
    creer(db, alice, "Vélo")

    assert titres(client, q="a" * 120) == ["a" * 120]
    assert titres(client, q="v") == ["Vélo"]


def test_les_espaces_autour_ne_comptent_pas_dans_la_limite(
    client: TestClient, db: Session, alice: User
) -> None:
    creer(db, alice, "a" * 120)

    assert titres(client, q=f"  {'a' * 120}  ") == ["a" * 120]


@pytest.mark.parametrize("q", ["vélo\x00ville", "\x00"])
def test_un_caractere_nul_ne_provoque_pas_d_erreur(
    client: TestClient, item_velo: Item, q: str
) -> None:
    # Traité comme un espace.
    assert titres(client, q=q) == ["Vélo de ville"]


def test_ac_01_12_meme_liste_pour_un_visiteur_et_un_etudiant(
    client: TestClient, client_bob: TestClient, db: Session, alice: User, bob: User
) -> None:
    creer(db, alice, "Vélo de ville")
    creer(db, bob, "Vélo de course")
    creer(db, alice, "Perceuse")

    attendus = ["Vélo de course", "Vélo de ville"]
    assert titres(client, q="vélo") == titres(client_bob, q="vélo") == attendus


def test_ac_01_13_mes_propres_objets_figurent_dans_les_resultats(
    client_alice: TestClient, item_velo: Item
) -> None:
    assert titres(client_alice, q="vélo") == ["Vélo de ville"]


def test_ac_01_14_un_objet_retire_n_est_pas_trouve(
    client: TestClient, db: Session, alice: User, carol: User
) -> None:
    creer(db, alice, "Vélo de ville")
    creer(db, carol, "Vélo de course")
    marquer_supprime(db, alice)

    assert titres(client, q="vélo") == ["Vélo de course"]


def test_ac_01_15_un_objet_indisponible_est_trouve(
    client: TestClient, db: Session, alice: User
) -> None:
    creer(db, alice, "Vélo de ville", disponible=False)

    [item] = client.get("/items", params={"q": "vélo"}).json()

    assert (item["titre"], item["disponible"]) == ("Vélo de ville", False)


def test_la_recherche_se_combine_avec_disponible(
    client: TestClient, db: Session, alice: User
) -> None:
    creer(db, alice, "Vélo de ville")
    creer(db, alice, "Vélo de course", disponible=False)
    creer(db, alice, "Perceuse")

    assert titres(client, q="vélo", disponible=True) == ["Vélo de ville"]
