"""Feature « Rechercher et trier les annonces » : docs/features/recherche-tri/."""
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event
from sqlalchemy.orm import Session

from app.models import Avis, Item, Reservation, User
from tests.test_feature_supprimer_compte import marquer_supprime

# created_at vaut now() de la transaction : sans date explicite, tous les objets d'un test ont
# la même. Un test qui porte sur la date la fixe donc lui-même.
HIER = datetime(2026, 9, 2, 12, tzinfo=timezone.utc)
AUJOURD_HUI = datetime(2026, 9, 3, 12, tzinfo=timezone.utc)
TRIS = ["prix_croissant", "prix_decroissant", "meilleure_note"]
TRIS_PAR_PRIX = TRIS[:2]


def creer(
    db: Session, proprietaire: User, titre: str, prix: str = "5.00", **champs: Any
) -> Item:
    item = Item(owner_id=proprietaire.id, titre=titre, tarif_jour=Decimal(prix), **champs)
    db.add(item)
    db.flush()
    return item


def noter(db: Session, item: Item, emprunteur: User, *notes: int) -> None:
    """Un prêt terminé et un avis par note."""
    for note in notes:
        reservation = Reservation(
            item_id=item.id, borrower_id=emprunteur.id, statut="terminee",
            date_debut=date(2026, 8, 1), date_fin=date(2026, 8, 5),
        )
        db.add(reservation)
        db.flush()
        db.add(Avis(reservation_id=reservation.id, note=note))
    db.flush()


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


def test_ac_01_4_les_majuscules_ne_comptent_pas_dans_la_description(
    client: TestClient, db: Session, alice: User
) -> None:
    creer(db, alice, "Tente", description="Idéale pour le camping")
    creer(db, alice, "Perceuse", description="Sans fil")

    assert titres(client, q="CAMPING") == ["Tente"]


def test_ac_01_5_une_partie_de_mot_suffit(client: TestClient, db: Session, alice: User) -> None:
    creer(db, alice, "Lot de vélos")
    creer(db, alice, "Perceuse")

    assert titres(client, q="vélo") == ["Lot de vélos"]


def test_ac_01_6_le_pourcent_est_un_caractere_ordinaire(
    client: TestClient, db: Session, alice: User
) -> None:
    creer(db, alice, "Remise 50%")
    creer(db, alice, "Perceuse", description="Sans fil")

    assert titres(client, q="%") == ["Remise 50%"]


def test_ac_01_7_le_tiret_bas_est_un_caractere_ordinaire(
    client: TestClient, db: Session, alice: User
) -> None:
    creer(db, alice, "cable_usb")
    creer(db, alice, "Perceuse", description="Sans fil")

    assert titres(client, q="_") == ["cable_usb"]


@pytest.mark.parametrize(("q", "attendu"), [("/", "Clé 10/12"), ("\\", "Câble A\\B")])
def test_les_caracteres_d_echappement_sont_ordinaires(
    client: TestClient, db: Session, alice: User, q: str, attendu: str
) -> None:
    for titre in ["Clé 10/12", "Câble A\\B", "Perceuse"]:
        creer(db, alice, titre, description="Sans fil")

    assert titres(client, q=q) == [attendu]


@pytest.mark.parametrize("q", ["%", "_", "/", "\\"])
def test_les_caracteres_speciaux_sont_ordinaires_dans_la_description(
    client: TestClient, db: Session, alice: User, q: str
) -> None:
    creer(db, alice, "Trouvé", description=f"Avant {q} après")
    creer(db, alice, "Perceuse", description="Sans fil")

    assert titres(client, q=q) == ["Trouvé"]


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


@pytest.mark.parametrize(
    ("params", "attendus"),
    [
        ({}, ["Vélo de course", "Vélo de ville"]),
        ({"tri": "prix_croissant"}, ["Vélo de ville", "Vélo de course"]),
        ({"tri": "prix_decroissant"}, ["Vélo de course", "Vélo de ville"]),
        ({"tri": "meilleure_note"}, ["Vélo de ville", "Vélo de course"]),
    ],
)
def test_ac_01_12_meme_liste_pour_un_visiteur_et_un_etudiant(
    client: TestClient, client_bob: TestClient, db: Session, alice: User, bob: User,
    params: dict[str, str], attendus: list[str],
) -> None:
    noter(db, creer(db, alice, "Vélo de ville", "5"), bob, 4)
    creer(db, bob, "Vélo de course", "8")
    creer(db, alice, "Perceuse")

    assert titres(client, q="vélo", **params) == attendus
    assert titres(client_bob, q="vélo", **params) == attendus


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


# --- US-02 — Trier les annonces ----------------------------------------------------------------


@pytest.fixture
def trois_prix(db: Session, alice: User) -> None:
    for prix in ["5", "12", "8"]:
        creer(db, alice, f"Objet à {prix} €", prix)


def test_ac_02_1_prix_croissant(client: TestClient, trois_prix: None) -> None:
    attendus = ["Objet à 5 €", "Objet à 8 €", "Objet à 12 €"]
    assert titres(client, tri="prix_croissant") == attendus


def test_ac_02_2_prix_decroissant(client: TestClient, trois_prix: None) -> None:
    attendus = ["Objet à 12 €", "Objet à 8 €", "Objet à 5 €"]
    assert titres(client, tri="prix_decroissant") == attendus


def test_ac_02_3_meilleure_note(client: TestClient, db: Session, alice: User, bob: User) -> None:
    noter(db, creer(db, alice, "Noté 3,0"), bob, 3)
    noter(db, creer(db, alice, "Noté 4,5"), bob, 4, 5)
    noter(db, creer(db, alice, "Noté 4,0"), bob, 4)

    assert titres(client, tri="meilleure_note") == ["Noté 4,5", "Noté 4,0", "Noté 3,0"]


def test_ac_02_4_sans_avis_apres_la_plus_mauvaise_note(
    client: TestClient, db: Session, alice: User, bob: User
) -> None:
    noter(db, creer(db, alice, "Noté 1,0"), bob, 1)
    creer(db, alice, "Sans avis")

    assert titres(client, tri="meilleure_note") == ["Noté 1,0", "Sans avis"]


def test_ac_02_5_a_note_affichee_egale_le_plus_d_avis_d_abord(
    client: TestClient, db: Session, alice: User, bob: User
) -> None:
    noter(db, creer(db, alice, "Onze avis"), bob, *[5] * 5, *[4] * 6)  # 49/11 = 4,4545...
    noter(db, creer(db, alice, "Deux avis"), bob, 4, 5)  # 4,5 exactement

    items = client.get("/items", params={"tri": "meilleure_note"}).json()

    assert [(i["titre"], i["note_moyenne"], i["nombre_avis"]) for i in items] == [
        ("Onze avis", 4.5, 11), ("Deux avis", 4.5, 2),
    ]


def test_ac_02_6_a_note_et_avis_egaux_le_moins_cher_d_abord(
    client: TestClient, db: Session, alice: User, bob: User
) -> None:
    for prix in ["5", "8"]:
        noter(db, creer(db, alice, f"Objet à {prix} €", prix), bob, 4)

    assert titres(client, tri="meilleure_note") == ["Objet à 5 €", "Objet à 8 €"]


@pytest.mark.parametrize("tri", TRIS_PAR_PRIX)
def test_ac_02_7_a_prix_egal_la_meilleure_note_d_abord(
    client: TestClient, db: Session, alice: User, bob: User, tri: str
) -> None:
    noter(db, creer(db, alice, "Noté 4,8"), bob, 5, 5, 5, 5, 4)
    noter(db, creer(db, alice, "Noté 4,0"), bob, 4)

    assert titres(client, tri=tri) == ["Noté 4,8", "Noté 4,0"]


def test_ac_02_8_un_indisponible_moins_cher_vient_a_la_fin(
    client: TestClient, db: Session, alice: User
) -> None:
    creer(db, alice, "Disponible à 5 €", "5")
    creer(db, alice, "Indisponible à 3 €", "3", disponible=False)
    creer(db, alice, "Disponible à 8 €", "8")

    assert titres(client, tri="prix_croissant") == [
        "Disponible à 5 €", "Disponible à 8 €", "Indisponible à 3 €",
    ]


@pytest.mark.parametrize(
    ("tri", "ordre"),
    [("prix_croissant", "ABC"), ("prix_decroissant", "CBA"), ("meilleure_note", "BCA")],
)
def test_ac_02_9_les_disponibles_d_abord_et_chaque_groupe_trie(
    client: TestClient, db: Session, alice: User, bob: User, tri: str, ordre: str
) -> None:
    for nom, prix, note in [("B", "8", 5), ("A", "5", 2), ("C", "12", 3)]:
        for etat in ["indisponible", "disponible"]:
            item = creer(db, alice, f"{nom} {etat}", prix, disponible=etat == "disponible")
            noter(db, item, bob, note)

    assert titres(client, tri=tri) == [
        f"{nom} {etat}" for etat in ["disponible", "indisponible"] for nom in ordre
    ]


def test_ac_02_11_trier_sans_recherche_renvoie_tout(
    client: TestClient, db: Session, trois_prix: None, alice: User
) -> None:
    creer(db, alice, "Perceuse", "6")

    assert titres(client, tri="prix_croissant") == [
        "Objet à 5 €", "Perceuse", "Objet à 8 €", "Objet à 12 €",
    ]


def test_ac_02_12_trier_garde_les_seuls_resultats(
    client: TestClient, db: Session, trois_prix: None, alice: User
) -> None:
    creer(db, alice, "Perceuse", "6")

    assert titres(client, q="objet", tri="prix_croissant") == [
        "Objet à 5 €", "Objet à 8 €", "Objet à 12 €",
    ]


@pytest.mark.parametrize("tri", ["xyz", "", "PRIX_CROISSANT", "id; DROP TABLE items"])
def test_ac_02_14_l_api_refuse_un_tri_inconnu(client: TestClient, tri: str) -> None:
    assert client.get("/items", params={"tri": tri}).status_code == 422


@pytest.mark.parametrize("tri", TRIS_PAR_PRIX)
def test_ac_02_16_a_prix_egal_sans_avis_apres_un_objet_note(
    client: TestClient, db: Session, alice: User, bob: User, tri: str
) -> None:
    noter(db, creer(db, alice, "Noté 1,0"), bob, 1)
    creer(db, alice, "Sans avis")

    assert titres(client, tri=tri) == ["Noté 1,0", "Sans avis"]


@pytest.mark.parametrize("tri", TRIS)
def test_ac_02_17_a_egalite_complete_le_plus_recent_d_abord(
    client: TestClient, db: Session, alice: User, bob: User, tri: str
) -> None:
    # Le plus récent est créé en premier : il a le plus petit id.
    noter(db, creer(db, alice, "Publié aujourd'hui", created_at=AUJOURD_HUI), bob, 4)
    noter(db, creer(db, alice, "Publié hier", created_at=HIER), bob, 4)

    assert titres(client, tri=tri) == ["Publié aujourd'hui", "Publié hier"]


@pytest.mark.parametrize("tri", TRIS_PAR_PRIX)
def test_le_nombre_d_avis_ne_departage_pas_le_tri_par_prix(
    client: TestClient, db: Session, alice: User, bob: User, tri: str
) -> None:
    noter(db, creer(db, alice, "Un avis, aujourd'hui", created_at=AUJOURD_HUI), bob, 4)
    noter(db, creer(db, alice, "Deux avis, hier", created_at=HIER), bob, 4, 4)

    assert titres(client, tri=tri) == ["Un avis, aujourd'hui", "Deux avis, hier"]


# --- US-03 — Parcourir toutes les annonces -----------------------------------------------------


@pytest.mark.parametrize("params", [{}, *({"tri": tri} for tri in TRIS)])
def test_ac_03_5_chaque_objet_est_vu_une_fois_et_une_seule(
    client: TestClient, db: Session, alice: User, params: dict[str, str]
) -> None:
    # Même prix, même note (aucune) et même date : seul l'id départage.
    ids = [creer(db, alice, f"Objet {i}").id for i in range(45)]

    vus = [
        item["id"]
        for skip in (0, 20, 40)
        for item in client.get("/items", params={"skip": skip, "limit": 20, **params}).json()
    ]

    assert vus == ids[::-1]


@pytest.mark.parametrize("tri", TRIS)
def test_la_liste_triee_et_recherchee_reste_a_deux_requetes_sql(
    client: TestClient, db: Session, bob: User, tri: str
) -> None:
    for i in range(10):
        proprietaire = User(email=f"user{i}@esiee.fr", display_name=f"User {i}", password_hash="x")
        db.add(proprietaire)
        db.flush()
        noter(db, creer(db, proprietaire, f"Objet {i}"), bob, 4)
    db.expunge_all()  # sinon les propriétaires déjà en mémoire masqueraient un N+1
    requetes: list[str] = []

    def compter(conn, cursor, statement, *args) -> None:
        requetes.append(statement)

    connexion = db.connection()
    event.listen(connexion, "before_cursor_execute", compter)
    try:
        trouves = titres(client, q="objet", tri=tri)
    finally:
        event.remove(connexion, "before_cursor_execute", compter)

    assert len(trouves) == 10
    assert len([r for r in requetes if r.lstrip().upper().startswith("SELECT")]) == 2
