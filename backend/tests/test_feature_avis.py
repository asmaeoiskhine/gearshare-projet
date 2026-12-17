"""Feature « avis » : un test par critère d'acceptation.

Rappel des fixtures : le vélo (`item_velo`) appartient à Alice ; Bob l'a réservé
(`reservation_active`) ; Carol n'a rien à voir avec ce prêt.
"""
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event
from sqlalchemy.orm import Session

from app.models import Avis, Item, Reservation, User
from app.repositories.avis import AvisRepository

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


def test_ac_01_3_un_non_proprietaire_est_refuse_meme_sur_une_reservation_annulee(
    client_bob: TestClient, reservation_active: Reservation, db: Session
) -> None:
    # Droits (403) avant statut (409).
    reservation_active.statut = "annulee"
    db.flush()

    response = client_bob.patch(f"/reservations/{reservation_active.id}", json=TERMINER)

    assert response.status_code == 403


def test_ac_01_5_cloturer_une_reservation_inexistante(client_alice: TestClient) -> None:
    response = client_alice.patch("/reservations/999999", json=TERMINER)

    assert response.status_code == 404


# --- US-02 — Laisser un avis ------------------------------------------------------------

AVIS = {"note": 4, "commentaire": "Vélo en très bon état, prêteuse ponctuelle."}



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


def test_ac_02_4_un_autre_utilisateur_est_refuse_avant_de_savoir_si_le_pret_est_termine(
    client_carol: TestClient, reservation_active: Reservation
) -> None:
    # Droits (403) avant statut (409). Carol ne doit rien apprendre du prêt.
    response = client_carol.post(f"/reservations/{reservation_active.id}/avis", json=AVIS)

    assert response.status_code == 403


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


def test_un_commentaire_de_plus_de_1000_caracteres_est_refuse(
    client_bob: TestClient, pret_termine: Reservation
) -> None:
    response = client_bob.post(
        f"/reservations/{pret_termine.id}/avis", json={"note": 4, "commentaire": "x" * 1001}
    )

    assert response.status_code == 422


def test_ac_02_8_avis_sur_une_reservation_inexistante(client_bob: TestClient) -> None:
    response = client_bob.post("/reservations/999999/avis", json=AVIS)

    assert response.status_code == 404


def test_ac_02_6_deux_envois_simultanes_donnent_un_409_et_pas_une_500(
    client_bob: TestClient, pret_termine: Reservation, db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Simule une course : un avis est déjà en base, mais la vérification du service
    # ne le voit pas (comme si les deux requêtes étaient arrivées en même temps).
    db.add(Avis(reservation_id=pret_termine.id, note=5))
    db.flush()
    monkeypatch.setattr(AvisRepository, "get_by_reservation", lambda self, reservation_id: None)

    response = client_bob.post(f"/reservations/{pret_termine.id}/avis", json={"note": 1})

    assert response.status_code == 409
    assert [a.note for a in db.query(Avis).all()] == [5]


def test_l_avis_apparait_dans_la_reservation(
    client_bob: TestClient, pret_termine: Reservation
) -> None:
    client_bob.post(f"/reservations/{pret_termine.id}/avis", json=AVIS)

    reservations = client_bob.get("/reservations", params={"item_id": pret_termine.item_id}).json()

    assert reservations[0]["avis"]["note"] == 4
    assert "commentaire" not in reservations[0]["avis"]  # pas affiché dans le MVP (V2)


def test_la_liste_des_reservations_avec_avis_reste_a_une_requete_par_table(
    client_bob: TestClient, db: Session, item_velo: Item, bob: User
) -> None:
    for mois in range(1, 6):
        reservation = Reservation(
            item_id=item_velo.id, borrower_id=bob.id, statut="terminee",
            date_debut=date(2025, mois, 1), date_fin=date(2025, mois, 3),
        )
        db.add(reservation)
        db.flush()
        db.add(Avis(reservation_id=reservation.id, note=4))
    db.flush()
    db.expunge_all()
    requetes: list[str] = []

    def compter(conn, cursor, statement, *args) -> None:
        requetes.append(statement)

    connexion = db.connection()
    event.listen(connexion, "before_cursor_execute", compter)
    try:
        response = client_bob.get("/reservations", params={"item_id": item_velo.id})
    finally:
        event.remove(connexion, "before_cursor_execute", compter)

    assert len(response.json()) == 5
    selects = [r for r in requetes if r.lstrip().upper().startswith("SELECT")]
    # 1 pour l'utilisateur du jeton, 1 pour les réservations, 1 pour leurs avis
    assert len(selects) == 3


# --- US-03 — Voir la réputation sur l'annonce ---------------------------------------------


@pytest.fixture
def velo_note_4_et_5(db: Session, item_velo: Item, bob: User, carol: User) -> Item:
    """Le vélo d'Alice a été prêté deux fois (à Bob, puis à Carol), noté 4 puis 5."""
    for emprunteur, note, debut in [(bob, 4, date(2026, 6, 1)), (carol, 5, date(2026, 7, 1))]:
        reservation = Reservation(
            item_id=item_velo.id, borrower_id=emprunteur.id, statut="terminee",
            date_debut=debut, date_fin=debut + timedelta(days=3),
        )
        db.add(reservation)
        db.flush()
        db.add(Avis(reservation_id=reservation.id, note=note))
    db.flush()
    return item_velo


def test_ac_03_1_moyenne_et_nombre_d_avis_sur_l_annonce(
    client_bob: TestClient, velo_note_4_et_5: Item
) -> None:
    detail = client_bob.get(f"/items/{velo_note_4_et_5.id}").json()
    dans_la_liste = client_bob.get("/items").json()[0]

    for annonce in (detail, dans_la_liste):
        assert (annonce["note_moyenne"], annonce["nombre_avis"]) == (4.5, 2)


def test_ac_03_2_sans_avis_pas_de_moyenne(client: TestClient, item_velo: Item) -> None:
    annonce = client.get(f"/items/{item_velo.id}").json()

    assert (annonce["note_moyenne"], annonce["nombre_avis"]) == (None, 0)


def test_ac_03_3_la_reputation_est_visible_sans_connexion(
    client: TestClient, velo_note_4_et_5: Item
) -> None:
    detail = client.get(f"/items/{velo_note_4_et_5.id}")
    dans_la_liste = client.get("/items").json()[0]

    assert detail.status_code == 200
    for annonce in (detail.json(), dans_la_liste):
        assert (annonce["note_moyenne"], annonce["nombre_avis"]) == (4.5, 2)


def test_ac_03_4_les_avis_d_un_autre_materiel_ne_comptent_pas(
    client: TestClient, client_alice: TestClient, velo_note_4_et_5: Item
) -> None:
    perceuse = client_alice.post("/items", json={"titre": "Perceuse", "tarif_jour": 5}).json()

    annonce = client.get(f"/items/{perceuse['id']}").json()

    assert (annonce["note_moyenne"], annonce["nombre_avis"]) == (None, 0)


def test_la_liste_avec_reputation_reste_a_deux_requetes_sql(
    client: TestClient, db: Session, velo_note_4_et_5: Item
) -> None:
    # Pas de N+1 : 10 objets de plus, chacun à un propriétaire différent,
    # toujours 2 requêtes (items avec leur réputation + propriétaires).
    for i in range(10):
        proprietaire = User(email=f"user{i}@esiee.fr", display_name=f"User {i}", password_hash="x")
        db.add(proprietaire)
        db.flush()
        db.add(Item(owner_id=proprietaire.id, titre=f"Objet {i}", tarif_jour=5))
    db.flush()
    db.expunge_all()  # sinon les propriétaires déjà en mémoire masqueraient un N+1
    requetes: list[str] = []

    def compter(conn, cursor, statement, *args) -> None:
        requetes.append(statement)

    connexion = db.connection()
    event.listen(connexion, "before_cursor_execute", compter)
    try:
        response = client.get("/items", params={"limit": 50})
    finally:
        event.remove(connexion, "before_cursor_execute", compter)

    assert len(response.json()) == 11
    selects = [r for r in requetes if r.lstrip().upper().startswith("SELECT")]
    assert len(selects) == 2
