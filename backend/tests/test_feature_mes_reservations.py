"""Feature « Mes réservations » : un test par critère d'acceptation (docs/features/mes-reservations).

Ces tests prouvent les données et les refus de l'API. L'affichage est testé dans frontend/tests.
Le vélo (`item_velo`) appartient à Alice ; Bob l'emprunte ; Carol n'est pas concernée.
"""
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event
from sqlalchemy.orm import Session

from app.models import Avis, Item, Reservation, User

# La fixture `aujourdhui` fixe la date du jour à celle-ci.
JOUR = date(2026, 9, 3)


def reserver(
    db: Session, item: Item, emprunteur: User, debut: date, *, jours: int = 2, statut: str = "active"
) -> Reservation:
    reservation = Reservation(
        item_id=item.id, borrower_id=emprunteur.id, statut=statut,
        date_debut=debut, date_fin=debut + timedelta(days=jours),
    )
    db.add(reservation)
    db.flush()
    return reservation


def noter(db: Session, reservation: Reservation, note: int = 4, commentaire: str | None = None, **champs: Any) -> Avis:
    avis = Avis(reservation_id=reservation.id, note=note, commentaire=commentaire, **champs)
    db.add(avis)
    db.flush()
    return avis


def nouvel_item(db: Session, proprietaire: User, titre: str) -> Item:
    item = Item(owner_id=proprietaire.id, titre=titre, tarif_jour=Decimal("5.00"))
    db.add(item)
    db.flush()
    return item


def nouvel_utilisateur(db: Session, nom: str) -> User:
    user = User(email=f"{nom.lower()}@esiee.fr", display_name=nom, password_hash="x")
    db.add(user)
    db.flush()
    return user


def nombre_de_selects(db: Session, client: TestClient, url: str) -> int:
    """Le nombre de SELECT envoyés pour une lecture, session vidée : tout est relu en base."""
    db.flush()
    db.expunge_all()
    selects: list[str] = []

    def compter(conn, cursor, statement, *args) -> None:
        if statement.lstrip().upper().startswith("SELECT"):
            selects.append(statement)

    connexion = db.connection()
    event.listen(connexion, "before_cursor_execute", compter)
    try:
        assert client.get(url).status_code == 200
    finally:
        event.remove(connexion, "before_cursor_execute", compter)
    return len(selects)


def actions(client: TestClient, item_id: int) -> dict[str, bool]:
    """Les actions permises sur le seul créneau de l'objet."""
    (creneau,) = client.get(f"/items/{item_id}/creneaux").json()
    return {cle: valeur for cle, valeur in creneau.items() if cle.startswith("peut_")}


def permis(*, annuler: bool = False, cloturer: bool = False, avis: bool = False) -> dict[str, bool]:
    # Accepter, refuser et payer : voir test_integration_demandes.py
    return {
        "peut_accepter": False, "peut_refuser": False, "peut_payer": False,
        "peut_annuler": annuler, "peut_cloturer": cloturer, "peut_laisser_avis": avis,
    }


# Une réservation par statut affiché, de la plus récente à la plus ancienne (JOUR = 3 septembre).
CAS_STATUTS = [
    (JOUR + timedelta(days=40), "en_attente", "en_attente"),
    (JOUR + timedelta(days=30), "a_payer", "a_payer"),
    (JOUR + timedelta(days=20), "refusee", "refusee"),
    (JOUR + timedelta(days=10), "active", "a_venir"),
    (JOUR - timedelta(days=1), "active", "en_cours"),
    (JOUR - timedelta(days=10), "active", "a_cloturer"),
    (JOUR - timedelta(days=20), "terminee", "terminee"),
    (JOUR - timedelta(days=30), "annulee", "annulee"),
]


# --- US-02 — Voir mes prêts --------------------------------------------------------------------


def test_ac_02_1_chaque_objet_une_fois_avec_ses_reservations(
    client_alice: TestClient, aujourdhui: date, db: Session,
    item_velo: Item, alice: User, bob: User, carol: User,
) -> None:
    perceuse = nouvel_item(db, alice, "Perceuse")
    velo_bob = reserver(db, item_velo, bob, date(2026, 9, 1))
    perceuse_bob = reserver(db, perceuse, bob, date(2026, 8, 20), statut="terminee")
    velo_carol = reserver(db, item_velo, carol, date(2026, 8, 10), statut="terminee")
    perceuse_carol = reserver(db, perceuse, carol, date(2026, 8, 1), statut="annulee")

    response = client_alice.get("/reservations/prets")

    assert response.status_code == 200
    groupes = response.json()
    assert [(g["item"], [p["id"] for p in g["prets"]]) for g in groupes] == [
        ({"id": item_velo.id, "titre": "Vélo de ville"}, [velo_bob.id, velo_carol.id]),
        ({"id": perceuse.id, "titre": "Perceuse"}, [perceuse_bob.id, perceuse_carol.id]),
    ]
    assert groupes[0]["prets"][0] == {
        "id": velo_bob.id, "date_debut": "2026-09-01", "date_fin": "2026-09-03",
        "statut": "en_cours", "emprunteur": "Bob", "avis": None,
    }


def test_ac_02_2_tous_les_statuts_sont_renvoyes(
    client_alice: TestClient, aujourdhui: date, db: Session, item_velo: Item, bob: User
) -> None:
    for debut, statut, _ in CAS_STATUTS:
        reserver(db, item_velo, bob, debut, statut=statut)

    (groupe,) = client_alice.get("/reservations/prets").json()

    assert [p["statut"] for p in groupe["prets"]] == [attendu for _, _, attendu in CAS_STATUTS]


def test_ac_02_3_l_avis_avec_son_commentaire_ou_rien(
    client_alice: TestClient, db: Session, item_velo: Item, bob: User
) -> None:
    noter(db, reserver(db, item_velo, bob, date(2026, 8, 20), statut="terminee"), 5, "Parfait")
    noter(db, reserver(db, item_velo, bob, date(2026, 8, 10), statut="terminee"), 3)
    reserver(db, item_velo, bob, date(2026, 8, 1), statut="terminee")

    (groupe,) = client_alice.get("/reservations/prets").json()

    assert [p["avis"] for p in groupe["prets"]] == [
        {"note": 5, "commentaire": "Parfait"}, {"note": 3, "commentaire": None}, None,
    ]


def test_ac_02_4_un_objet_jamais_reserve_est_absent(
    client_alice: TestClient, db: Session, reservation_active: Reservation, alice: User
) -> None:
    nouvel_item(db, alice, "Perceuse")

    groupes = client_alice.get("/reservations/prets").json()

    assert [g["item"]["titre"] for g in groupes] == ["Vélo de ville"]


def test_ac_02_5_ordre_des_reservations_et_des_objets(
    client_alice: TestClient, db: Session, item_velo: Item, alice: User, bob: User
) -> None:
    perceuse = nouvel_item(db, alice, "Perceuse")
    # Créées dans le désordre ; la perceuse a le prêt le plus récent ET le plus ancien.
    for item, debut in [
        (item_velo, date(2026, 7, 1)), (perceuse, date(2026, 6, 1)),
        (perceuse, date(2026, 9, 1)), (item_velo, date(2026, 8, 1)),
    ]:
        reserver(db, item, bob, debut)

    groupes = client_alice.get("/reservations/prets").json()

    assert [(g["item"]["titre"], [p["date_debut"] for p in g["prets"]]) for g in groupes] == [
        ("Perceuse", ["2026-09-01", "2026-06-01"]),
        ("Vélo de ville", ["2026-08-01", "2026-07-01"]),
    ]


def test_ac_02_6_sans_pret_la_liste_est_vide(client_alice: TestClient, item_velo: Item) -> None:
    response = client_alice.get("/reservations/prets")

    assert (response.status_code, response.json()) == (200, [])


def test_ac_02_8_les_prets_des_autres_sont_absents(
    client_bob: TestClient, client_carol: TestClient, reservation_active: Reservation
) -> None:
    # Alice prête à Bob : ce n'est un prêt ni pour Bob (c'est son emprunt) ni pour Carol.
    assert client_bob.get("/reservations/prets").json() == []
    assert client_carol.get("/reservations/prets").json() == []


def test_ac_02_9_plus_de_100_prets_sans_coupure(
    client_alice: TestClient, db: Session, item_velo: Item, bob: User
) -> None:
    for i in range(105):
        reserver(db, item_velo, bob, date(2025, 1, 1) + timedelta(days=3 * i), statut="terminee")

    response = client_alice.get("/reservations/prets")

    assert response.status_code == 200
    assert len(response.json()[0]["prets"]) == 105


def test_mes_prets_anonyme_renvoie_401(client: TestClient, reservation_active: Reservation) -> None:
    assert client.get("/reservations/prets").status_code == 401


def test_mes_prets_sans_n_plus_1(client_alice: TestClient, db: Session, alice: User) -> None:
    alice_id = alice.id

    def ajouter(numeros: range) -> None:
        for i in numeros:
            objet = nouvel_item(db, db.get(User, alice_id), f"Objet {i}")
            emprunteur = nouvel_utilisateur(db, f"Emprunteur{i}")
            noter(db, reserver(db, objet, emprunteur, date(2026, 1, 1), statut="terminee"))

    ajouter(range(2))
    pour_2 = nombre_de_selects(db, client_alice, "/reservations/prets")
    ajouter(range(2, 10))
    assert nombre_de_selects(db, client_alice, "/reservations/prets") == pour_2


# --- US-03 — Voir mes emprunts -----------------------------------------------------------------


def test_ac_03_1_objet_proprietaire_dates_et_statut(
    client_bob: TestClient, aujourdhui: date, db: Session, item_velo: Item, bob: User, carol: User
) -> None:
    tente = nouvel_item(db, carol, "Tente")
    velo = reserver(db, item_velo, bob, date(2026, 9, 1))
    camping = reserver(db, tente, bob, date(2026, 8, 1), statut="terminee")

    response = client_bob.get("/reservations/emprunts")

    assert response.status_code == 200
    assert response.json() == [
        {
            "id": velo.id, "item": {"id": item_velo.id, "titre": "Vélo de ville"},
            "proprietaire": "Alice", "date_debut": "2026-09-01", "date_fin": "2026-09-03",
            "statut": "en_cours", "avis": None,
        },
        {
            "id": camping.id, "item": {"id": tente.id, "titre": "Tente"},
            "proprietaire": "Carol", "date_debut": "2026-08-01", "date_fin": "2026-08-03",
            "statut": "terminee", "avis": None,
        },
    ]


def test_ac_03_2_tous_les_statuts_sont_renvoyes(
    client_bob: TestClient, aujourdhui: date, db: Session, item_velo: Item, bob: User
) -> None:
    for debut, statut, _ in CAS_STATUTS:
        reserver(db, item_velo, bob, debut, statut=statut)

    emprunts = client_bob.get("/reservations/emprunts").json()

    assert [e["statut"] for e in emprunts] == [attendu for _, _, attendu in CAS_STATUTS]


def test_ac_03_3_debut_ou_fin_aujourd_hui_est_en_cours(
    client_bob: TestClient, aujourdhui: date, db: Session, item_velo: Item, bob: User
) -> None:
    reserver(db, item_velo, bob, aujourdhui)
    reserver(db, item_velo, bob, aujourdhui - timedelta(days=2), jours=2)

    emprunts = client_bob.get("/reservations/emprunts").json()

    assert [e["statut"] for e in emprunts] == ["en_cours", "en_cours"]


def test_ac_03_4_finie_hier_est_a_cloturer(
    client_bob: TestClient, aujourdhui: date, db: Session, item_velo: Item, bob: User
) -> None:
    reserver(db, item_velo, bob, aujourdhui - timedelta(days=3), jours=2)

    (emprunt,) = client_bob.get("/reservations/emprunts").json()

    assert emprunt["statut"] == "a_cloturer"


def test_ac_03_5_mon_avis_avec_son_commentaire_ou_rien(
    client_bob: TestClient, db: Session, item_velo: Item, bob: User
) -> None:
    noter(db, reserver(db, item_velo, bob, date(2026, 8, 20), statut="terminee"), 5, "Parfait")
    noter(db, reserver(db, item_velo, bob, date(2026, 8, 10), statut="terminee"), 3)
    reserver(db, item_velo, bob, date(2026, 8, 1), statut="terminee")

    emprunts = client_bob.get("/reservations/emprunts").json()

    assert [e["avis"] for e in emprunts] == [
        {"note": 5, "commentaire": "Parfait"}, {"note": 3, "commentaire": None}, None,
    ]


def test_ac_03_6_de_la_plus_recente_a_la_plus_ancienne(
    client_bob: TestClient, db: Session, item_velo: Item, bob: User
) -> None:
    for debut in [date(2026, 7, 1), date(2026, 9, 1), date(2026, 8, 1)]:
        reserver(db, item_velo, bob, debut)

    emprunts = client_bob.get("/reservations/emprunts").json()

    assert [e["date_debut"] for e in emprunts] == ["2026-09-01", "2026-08-01", "2026-07-01"]


def test_ac_03_7_sans_emprunt_la_liste_est_vide(client_bob: TestClient, item_velo: Item) -> None:
    response = client_bob.get("/reservations/emprunts")

    assert (response.status_code, response.json()) == (200, [])


def test_ac_03_9_les_emprunts_des_autres_sont_absents(
    client_alice: TestClient, client_carol: TestClient, reservation_active: Reservation
) -> None:
    # Bob emprunte le vélo : ce n'est un emprunt ni pour Alice (c'est son prêt) ni pour Carol.
    assert client_alice.get("/reservations/emprunts").json() == []
    assert client_carol.get("/reservations/emprunts").json() == []


def test_ac_03_10_plus_de_100_emprunts_sans_coupure(
    client_bob: TestClient, db: Session, item_velo: Item, bob: User
) -> None:
    for i in range(105):
        reserver(db, item_velo, bob, date(2025, 1, 1) + timedelta(days=3 * i), statut="terminee")

    response = client_bob.get("/reservations/emprunts")

    assert response.status_code == 200
    assert len(response.json()) == 105


def test_mes_emprunts_anonyme_renvoie_401(
    client: TestClient, reservation_active: Reservation
) -> None:
    assert client.get("/reservations/emprunts").status_code == 401


def test_mes_emprunts_sans_n_plus_1(client_bob: TestClient, db: Session, bob: User) -> None:
    bob_id = bob.id

    def ajouter(numeros: range) -> None:
        for i in numeros:
            objet = nouvel_item(db, nouvel_utilisateur(db, f"Preteur{i}"), f"Objet {i}")
            noter(db, reserver(db, objet, db.get(User, bob_id), date(2026, 1, 1), statut="terminee"))

    ajouter(range(2))
    pour_2 = nombre_de_selects(db, client_bob, "/reservations/emprunts")
    ajouter(range(2, 10))
    assert nombre_de_selects(db, client_bob, "/reservations/emprunts") == pour_2


# --- US-04 — Garder les réservations privées ---------------------------------------------------


@pytest.fixture
def trois_reservations(
    db: Session, item_velo: Item, alice: User, bob: User, carol: User
) -> dict[str, Reservation]:
    """Trois réservations, pour que chacun soit concerné par deux d'entre elles."""
    tente = nouvel_item(db, carol, "Tente")
    return {
        "bob_emprunte_a_alice": reserver(db, item_velo, bob, date(2026, 9, 1)),
        "carol_emprunte_a_alice": reserver(db, item_velo, carol, date(2026, 10, 1)),
        "bob_emprunte_a_carol": reserver(db, tente, bob, date(2026, 11, 1)),
    }


@pytest.mark.parametrize(
    ("qui", "absente"),
    [
        ("client_alice", "bob_emprunte_a_carol"),
        ("client_bob", "carol_emprunte_a_alice"),
        ("client_carol", "bob_emprunte_a_alice"),
    ],
)
def test_ac_04_1_la_liste_ne_contient_que_mes_reservations(
    request: pytest.FixtureRequest, trois_reservations: dict[str, Reservation], qui: str, absente: str
) -> None:
    attendues = {r.id for nom, r in trois_reservations.items() if nom != absente}
    cachee = trois_reservations[absente]
    client = request.getfixturevalue(qui)

    assert {r["id"] for r in client.get("/reservations").json()} == attendues
    # Filtrer par objet ne contourne pas la règle.
    par_objet = client.get("/reservations", params={"item_id": cachee.item_id}).json()
    assert cachee.id not in {r["id"] for r in par_objet}


@pytest.mark.parametrize("qui", ["client_alice", "client_bob"])
def test_ac_04_2_l_emprunteur_et_le_proprietaire_voient_le_detail(
    request: pytest.FixtureRequest, reservation_active: Reservation, qui: str
) -> None:
    response = request.getfixturevalue(qui).get(f"/reservations/{reservation_active.id}")

    assert response.status_code == 200
    assert response.json()["date_debut"] == "2026-09-01"


def test_ac_04_3_un_tiers_est_refuse_sans_rien_apprendre(
    client_carol: TestClient, reservation_active: Reservation
) -> None:
    response = client_carol.get(f"/reservations/{reservation_active.id}")

    assert response.status_code == 403
    assert response.json() == {"detail": "Cette réservation ne vous concerne pas"}


def test_ac_04_4_une_reservation_inconnue_renvoie_404(client_carol: TestClient) -> None:
    assert client_carol.get("/reservations/999999").status_code == 404


def test_ac_04_5_un_anonyme_n_obtient_ni_la_liste_ni_le_detail(
    client: TestClient, reservation_active: Reservation
) -> None:
    for url in ["/reservations", f"/reservations/{reservation_active.id}"]:
        response = client.get(url)
        assert response.status_code == 401
        assert set(response.json()) == {"detail"}


@pytest.mark.parametrize("qui", ["client_alice", "client_bob", "client_carol"])
def test_la_liste_et_le_detail_appliquent_la_meme_regle(
    request: pytest.FixtureRequest, trois_reservations: dict[str, Reservation], qui: str
) -> None:
    # La règle existe sous deux formes, en SQL (liste) et en Python (détail).
    client = request.getfixturevalue(qui)

    dans_la_liste = {r["id"] for r in client.get("/reservations").json()}
    lisibles = {
        r.id for r in trois_reservations.values()
        if client.get(f"/reservations/{r.id}").status_code == 200
    }

    assert dans_la_liste == lisibles


def test_aucune_lecture_ouverte_a_un_tiers_ne_revele_l_emprunteur(
    client_carol: TestClient, db: Session, pret_termine: Reservation
) -> None:
    noter(db, pret_termine, 5, "Parfait")
    item = f"/items/{pret_termine.item_id}"

    for url in ["/items", item, f"{item}/avis", f"{item}/creneaux"]:
        response = client_carol.get(url)
        assert response.status_code == 200
        assert "Bob" not in response.text
        assert "borrower" not in response.text
        assert "reservation_id" not in response.text


def test_ac_04_5_un_anonyme_n_obtient_pas_les_creneaux(
    client: TestClient, reservation_active: Reservation
) -> None:
    response = client.get(f"/items/{reservation_active.item_id}/creneaux")

    assert response.status_code == 401
    assert set(response.json()) == {"detail"}


CHAMPS_CRENEAU = {
    "id", "date_debut", "date_fin", "statut", "peut_accepter", "peut_refuser", "peut_payer",
    "peut_annuler", "peut_cloturer", "peut_laisser_avis",
}


def test_ac_04_6_les_creneaux_ne_revelent_pas_l_emprunteur(
    client_carol: TestClient, aujourdhui: date, reservation_active: Reservation
) -> None:
    response = client_carol.get(f"/items/{reservation_active.item_id}/creneaux")

    assert response.status_code == 200
    (creneau,) = response.json()
    assert set(creneau) == CHAMPS_CRENEAU
    assert (creneau["date_debut"], creneau["date_fin"]) == ("2026-09-01", "2026-09-05")
    assert creneau["statut"] == "en_cours"


def test_ac_04_7_le_proprietaire_ne_voit_pas_non_plus_l_emprunteur(
    client_alice: TestClient, reservation_active: Reservation
) -> None:
    response = client_alice.get(f"/items/{reservation_active.item_id}/creneaux")

    assert set(response.json()[0]) == CHAMPS_CRENEAU
    assert "Bob" not in response.text


def test_ac_04_9_plus_de_100_creneaux_du_plus_recent_au_plus_ancien(
    client_carol: TestClient, db: Session, item_velo: Item, bob: User
) -> None:
    debuts = [date(2025, 1, 1) + timedelta(days=3 * i) for i in range(105)]
    for debut in debuts:
        reserver(db, item_velo, bob, debut, statut="terminee")

    response = client_carol.get(f"/items/{item_velo.id}/creneaux")

    assert response.status_code == 200
    assert [c["date_debut"] for c in response.json()] == [d.isoformat() for d in reversed(debuts)]


def test_creneaux_d_un_objet_inconnu_renvoie_404(client_bob: TestClient) -> None:
    assert client_bob.get("/items/999999/creneaux").status_code == 404


def test_creneaux_sans_n_plus_1(
    client_carol: TestClient, db: Session, item_velo: Item
) -> None:
    item_id = item_velo.id
    url = f"/items/{item_id}/creneaux"

    def ajouter(numeros: range) -> None:
        for i in numeros:
            emprunteur = nouvel_utilisateur(db, f"Emprunteur{i}")
            noter(db, reserver(db, db.get(Item, item_id), emprunteur,
                               date(2026, 1, 1) + timedelta(days=3 * i), statut="terminee"))

    ajouter(range(2))
    pour_2 = nombre_de_selects(db, client_carol, url)
    ajouter(range(2, 10))
    assert nombre_de_selects(db, client_carol, url) == pour_2


# --- US-05 — Ne voir que les actions qui me sont permises : ce que l'API annonce --------------


@pytest.mark.parametrize("debut", [JOUR + timedelta(days=5), JOUR, JOUR - timedelta(days=30)])
def test_ac_05_1_le_proprietaire_peut_annuler_et_cloturer(
    client_alice: TestClient, aujourdhui: date, db: Session, item_velo: Item, bob: User, debut: date
) -> None:
    reserver(db, item_velo, bob, debut)  # à venir, en cours, à clôturer

    assert actions(client_alice, item_velo.id) == permis(annuler=True, cloturer=True)


@pytest.mark.parametrize(
    ("debut", "annuler"),
    [(JOUR + timedelta(days=1), True), (JOUR, False), (JOUR - timedelta(days=30), False)],
    ids=["a-venir", "en-cours", "a-cloturer"],
)
def test_ac_05_2_l_emprunteur_peut_seulement_annuler_avant_le_debut(
    client_bob: TestClient, aujourdhui: date, db: Session, item_velo: Item, bob: User,
    debut: date, annuler: bool,
) -> None:
    reserver(db, item_velo, bob, debut)

    assert actions(client_bob, item_velo.id) == permis(annuler=annuler)


@pytest.mark.parametrize("statut", ["active", "terminee", "annulee"])
def test_ac_05_3_un_tiers_ne_peut_rien(
    client_carol: TestClient, db: Session, reservation_active: Reservation, statut: str
) -> None:
    reservation_active.statut = statut
    db.flush()

    assert actions(client_carol, reservation_active.item_id) == permis()


@pytest.mark.parametrize("qui", ["client_alice", "client_bob"])
@pytest.mark.parametrize("statut", ["terminee", "annulee"])
def test_ac_05_4_terminee_ou_annulee_sans_action(
    request: pytest.FixtureRequest, db: Session, reservation_active: Reservation, qui: str, statut: str
) -> None:
    reservation_active.statut = statut
    db.flush()

    permises = actions(request.getfixturevalue(qui), reservation_active.item_id)

    assert not permises["peut_annuler"]
    assert not permises["peut_cloturer"]


def test_ac_05_5_l_emprunteur_peut_laisser_un_avis(
    client_bob: TestClient, pret_termine: Reservation
) -> None:
    assert actions(client_bob, pret_termine.item_id) == permis(avis=True)


@pytest.mark.parametrize("qui", ["client_alice", "client_carol"])
def test_ac_05_6_les_autres_ne_peuvent_pas_laisser_d_avis(
    request: pytest.FixtureRequest, pret_termine: Reservation, qui: str
) -> None:
    assert actions(request.getfixturevalue(qui), pret_termine.item_id) == permis()


def test_ac_05_7_avis_plus_permis_quand_il_est_deja_laisse(
    client_bob: TestClient, db: Session, pret_termine: Reservation
) -> None:
    noter(db, pret_termine)

    assert actions(client_bob, pret_termine.item_id) == permis()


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


CRENEAU_LIBRE = {"date_debut": "2026-10-01", "date_fin": "2026-10-03"}


def test_ac_05_10_le_proprietaire_ne_peut_pas_reserver_son_objet(
    client_alice: TestClient, client_bob: TestClient, client_carol: TestClient,
    db: Session, item_velo: Item,
) -> None:
    url = f"/items/{item_velo.id}/actions"
    assert client_alice.get(url).json() == {"peut_reserver": False}
    assert client_bob.get(url).json() == {"peut_reserver": True}
    assert client_carol.get(url).json() == {"peut_reserver": True}

    response = client_alice.post("/reservations", json={"item_id": item_velo.id, **CRENEAU_LIBRE})

    assert response.status_code == 409
    assert response.json() == {"detail": "Vous ne pouvez pas réserver votre propre matériel"}
    assert db.query(Reservation).count() == 0


def test_ac_05_11_un_objet_indisponible_ne_peut_pas_etre_reserve(
    client_alice: TestClient, client_bob: TestClient, db: Session, item_velo: Item
) -> None:
    item_velo.disponible = False
    db.flush()
    url = f"/items/{item_velo.id}/actions"
    assert client_alice.get(url).json() == {"peut_reserver": False}
    assert client_bob.get(url).json() == {"peut_reserver": False}

    demande = {"item_id": item_velo.id, **CRENEAU_LIBRE}
    refus_bob = client_bob.post("/reservations", json=demande)
    refus_alice = client_alice.post("/reservations", json=demande)

    assert refus_bob.status_code == 409
    assert refus_bob.json() == {"detail": "Ce matériel n'est pas disponible"}
    # Pour la propriétaire, c'est la première règle qui répond.
    assert refus_alice.status_code == 409
    assert refus_alice.json() == {"detail": "Vous ne pouvez pas réserver votre propre matériel"}
    assert db.query(Reservation).count() == 0


def test_actions_d_un_objet_anonyme_401_et_inconnu_404(
    client: TestClient, client_bob: TestClient, item_velo: Item
) -> None:
    assert client.get(f"/items/{item_velo.id}/actions").status_code == 401
    assert client_bob.get("/items/999999/actions").status_code == 404


# --- US-06 — Lire les avis d'un objet ----------------------------------------------------------


def test_ac_06_1_un_anonyme_lit_note_commentaire_et_date(
    client: TestClient, db: Session, pret_termine: Reservation
) -> None:
    # 22 h 30 UTC le 9 septembre : déjà le 10 à Paris (0 h 30)
    noter(db, pret_termine, 5, "Parfait",
          created_at=datetime(2026, 9, 9, 22, 30, tzinfo=timezone.utc))

    response = client.get(f"/items/{pret_termine.item_id}/avis")

    assert response.status_code == 200
    assert response.json() == [{"note": 5, "commentaire": "Parfait", "date_avis": "2026-09-10"}]


@pytest.mark.parametrize("qui", ["client", "client_alice", "client_bob", "client_carol"])
def test_ac_06_2_un_avis_public_ne_contient_ni_auteur_ni_reservation(
    request: pytest.FixtureRequest, db: Session, pret_termine: Reservation, qui: str
) -> None:
    noter(db, pret_termine)

    (avis,) = request.getfixturevalue(qui).get(f"/items/{pret_termine.item_id}/avis").json()

    assert set(avis) == {"note", "commentaire", "date_avis"}


def test_ac_06_3_tous_les_avis_du_plus_recent_au_plus_ancien(
    client: TestClient, db: Session, item_velo: Item, bob: User
) -> None:
    # L'avis le plus récent porte sur le prêt le plus ancien : c'est la date de l'avis qui compte.
    for i in range(105):
        pret = reserver(db, item_velo, bob, date(2026, 1, 1) - timedelta(days=3 * i), statut="terminee")
        noter(db, pret, 4, f"avis {i}",
              created_at=datetime(2026, 1, 10, 12, tzinfo=timezone.utc) + timedelta(days=i))

    avis = client.get(f"/items/{item_velo.id}/avis").json()

    assert [a["commentaire"] for a in avis] == [f"avis {i}" for i in reversed(range(105))]


def test_ac_06_4_un_avis_sans_commentaire(
    client: TestClient, db: Session, pret_termine: Reservation
) -> None:
    noter(db, pret_termine, 3, None, created_at=datetime(2026, 9, 10, 12, tzinfo=timezone.utc))

    assert client.get(f"/items/{pret_termine.item_id}/avis").json() == [
        {"note": 3, "commentaire": None, "date_avis": "2026-09-10"}
    ]


def test_ac_06_5_un_objet_sans_avis_renvoie_une_liste_vide(
    client: TestClient, pret_termine: Reservation
) -> None:
    response = client.get(f"/items/{pret_termine.item_id}/avis")

    assert (response.status_code, response.json()) == (200, [])


def test_ac_06_6_les_creneaux_n_indiquent_pas_l_avis(
    client_carol: TestClient, db: Session, pret_termine: Reservation
) -> None:
    url = f"/items/{pret_termine.item_id}/creneaux"
    sans_avis = client_carol.get(url).json()
    noter(db, pret_termine, 5, "Parfait")
    db.expire_all()

    # Rien ne change pour un tiers : il ne peut pas savoir quel créneau a été noté.
    assert client_carol.get(url).json() == sans_avis


def test_ac_06_7_les_avis_d_un_autre_objet_n_apparaissent_pas(
    client: TestClient, db: Session, pret_termine: Reservation, alice: User
) -> None:
    noter(db, pret_termine, 5, "Super vélo")
    perceuse = nouvel_item(db, alice, "Perceuse")

    assert client.get(f"/items/{perceuse.id}/avis").json() == []


def test_ac_06_9_les_avis_d_un_objet_inconnu_renvoient_404(client: TestClient) -> None:
    assert client.get("/items/999999/avis").status_code == 404


# --- À dates égales, le plus récemment créé d'abord (plan, section 2) ----------------------------


def test_reservations_aux_memes_dates_la_derniere_creee_d_abord(
    client_alice: TestClient, client_bob: TestClient, db: Session, item_velo: Item, bob: User
) -> None:
    # Bob annule un créneau puis réserve les mêmes dates, deux fois de suite.
    statuts = ["annulee", "annulee", "active"]
    ids = [reserver(db, item_velo, bob, date(2026, 9, 1), statut=s).id for s in statuts]
    attendu = ids[::-1]

    creneaux = client_bob.get(f"/items/{item_velo.id}/creneaux").json()
    (groupe,) = client_alice.get("/reservations/prets").json()
    emprunts = client_bob.get("/reservations/emprunts").json()

    assert [c["id"] for c in creneaux] == attendu
    assert [p["id"] for p in groupe["prets"]] == attendu
    assert [e["id"] for e in emprunts] == attendu


def test_avis_au_meme_instant_le_dernier_cree_d_abord(
    client: TestClient, db: Session, item_velo: Item, bob: User
) -> None:
    instant = datetime(2026, 9, 10, 12, tzinfo=timezone.utc)
    for i in range(3):
        pret = reserver(db, item_velo, bob, date(2026, 8, 1 + 5 * i), statut="terminee")
        noter(db, pret, 4, f"avis {i}", created_at=instant)

    avis = client.get(f"/items/{item_velo.id}/avis").json()

    assert [a["commentaire"] for a in avis] == ["avis 2", "avis 1", "avis 0"]
