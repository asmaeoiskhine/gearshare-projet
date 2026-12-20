"""Feature « Supprimer mon compte » : docs/features/supprimer-compte/."""
import logging
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.db.session import engine as engine_de_l_application
from app.models import Avis, Item, Payment, Reservation, User
from app.repositories.item import ItemRepository
from app.repositories.reservation import ReservationRepository
from app.repositories.user import UserRepository
from app.services.compte import CompteService
from app.services.suppression_compte import SuppressionCompteService

JOUR = date(2026, 9, 3)  # la date du jour fixée par la fixture `aujourdhui`
SUPPRIME_LE = datetime(2026, 9, 1, tzinfo=timezone.utc)
MOT_DE_PASSE = "motdepasse-de-test"


def marquer_supprime(db: Session, user: User) -> None:
    """Pose en base l'état final d'un compte supprimé, sans passer par la suppression."""
    user.email = user.password_hash = user.establishment = None
    user.display_name = "Utilisateur supprimé"
    user.deleted_at = SUPPRIME_LE
    db.flush()


def suppression(session: Session) -> SuppressionCompteService:
    users = UserRepository(session)
    return SuppressionCompteService(
        CompteService(users), users, ItemRepository(session), ReservationRepository(session)
    )


def donner_mot_de_passe(db: Session, *users: User) -> None:
    """Les fixtures ont un faux condensat ("x"). Peu d'itérations : le test reste rapide."""
    for user in users:
        user.password_hash = hash_password(MOT_DE_PASSE, iterations=1_000)
    db.flush()


def nouvel_item(db: Session, proprietaire: User, titre: str, **champs: Any) -> Item:
    item = Item(owner_id=proprietaire.id, titre=titre, tarif_jour=Decimal("5.00"), **champs)
    db.add(item)
    db.flush()
    return item


def reserver(
    db: Session, item: Item, emprunteur: User, debut: date, *, jours: int = 4, statut: str = "active"
) -> Reservation:
    reservation = Reservation(
        item_id=item.id, borrower_id=emprunteur.id, statut=statut,
        date_debut=debut, date_fin=debut + timedelta(days=jours),
    )
    db.add(reservation)
    db.flush()
    return reservation


def payer(db: Session, reservation: Reservation) -> Payment:
    paiement = Payment(
        reservation_id=reservation.id, attempt=1, amount_cents=3400, currency="eur", status="payee"
    )
    db.add(paiement)
    db.flush()
    return paiement


def noter(db: Session, reservation: Reservation, note: int = 4, commentaire: str = "Parfait") -> Avis:
    avis = Avis(reservation_id=reservation.id, note=note, commentaire=commentaire)
    db.add(avis)
    db.flush()
    return avis


def demande_pour(item: Item) -> dict[str, Any]:
    return {"item_id": item.id, "date_debut": "2026-10-01", "date_fin": "2026-10-05"}


# --- la base : un compte est soit actif et complet, soit supprimé et anonyme ------------------


def test_un_nouveau_compte_est_actif(alice: User) -> None:
    assert alice.deleted_at is None
    assert alice.supprime is False


@pytest.mark.parametrize("champ", ["email", "password_hash"])
def test_la_base_refuse_un_compte_actif_sans_email_ou_sans_mot_de_passe(
    db: Session, alice: User, champ: str
) -> None:
    setattr(alice, champ, None)

    with pytest.raises(IntegrityError, match="ck_users_compte_actif_complet"):
        db.flush()
    db.rollback()


@pytest.mark.parametrize(
    "reste", [{"email": "a@esiee.fr"}, {"password_hash": "x"}, {"establishment": "ESIEE"}]
)
def test_la_base_refuse_un_compte_supprime_avec_des_donnees_personnelles(
    db: Session, reste: dict[str, Any]
) -> None:
    db.add(User(display_name="Utilisateur supprimé", deleted_at=SUPPRIME_LE, **reste))

    with pytest.raises(IntegrityError, match="ck_users_compte_supprime_anonyme"):
        db.flush()
    db.rollback()


def test_deux_comptes_supprimes_peuvent_coexister(db: Session) -> None:
    db.add_all(
        User(display_name="Utilisateur supprimé", deleted_at=SUPPRIME_LE) for _ in range(2)
    )
    db.flush()

    assert all(user.supprime for user in db.query(User).all())


# --- un compte supprimé est traité comme un compte inexistant ---------------------------------


def test_un_jeton_a_la_bonne_version_d_un_compte_supprime_est_refuse(
    client_alice: TestClient, db: Session, alice: User
) -> None:
    marquer_supprime(db, alice)  # token_version ne change pas : seule la date compte ici

    response = client_alice.get("/auth/me")

    assert response.status_code == 401
    assert response.json() == {"detail": "Identifiants invalides"}


def test_ac_03_7_le_profil_d_un_compte_supprime_est_introuvable(
    client: TestClient, db: Session, alice: User
) -> None:
    assert client.get(f"/users/{alice.id}/profile").status_code == 200
    marquer_supprime(db, alice)

    response = client.get(f"/users/{alice.id}/profile")
    inconnu = client.get("/users/999999/profile")

    assert response.status_code == inconnu.status_code == 404
    assert response.json()["detail"].replace(str(alice.id), "999999") == inconnu.json()["detail"]


def test_un_utilisateur_nomme_utilisateur_supprime_reste_actif(
    client: TestClient, db: Session, bob: User
) -> None:
    bob.display_name = "Utilisateur supprimé"
    bob.password_hash = hash_password(MOT_DE_PASSE, iterations=1_000)
    db.flush()

    profil = client.get(f"/users/{bob.id}/profile")
    connexion = client.post("/auth/login", data={"username": bob.email, "password": MOT_DE_PASSE})

    assert profil.status_code == 200
    assert connexion.status_code == 200


# --- US-03 — Ne plus voir les annonces d'un prêteur parti -------------------------------------


@pytest.mark.parametrize("qui", ["client", "client_bob"])
@pytest.mark.parametrize("params", [{}, {"q": "vélo"}, {"disponible": True}])
def test_ac_03_1_les_objets_d_un_preteur_parti_quittent_la_liste(
    request: pytest.FixtureRequest, db: Session, item_velo: Item, alice: User, carol: User,
    qui: str, params: dict[str, Any],
) -> None:
    reste = nouvel_item(db, carol, "Vélo de course")
    client = request.getfixturevalue(qui)
    assert [i["id"] for i in client.get("/items", params=params).json()] == [reste.id, item_velo.id]

    marquer_supprime(db, alice)

    assert [i["id"] for i in client.get("/items", params=params).json()] == [reste.id]


def test_la_pagination_ne_compte_pas_les_objets_retires(
    client: TestClient, db: Session, item_velo: Item, alice: User, carol: User
) -> None:
    restants = [nouvel_item(db, carol, f"Tente {i}").id for i in range(3)]
    restants.reverse()  # la liste commence par les plus récents
    marquer_supprime(db, alice)

    pages = [
        [i["id"] for i in client.get("/items", params={"skip": skip, "limit": 2}).json()]
        for skip in (0, 2)
    ]

    assert pages == [restants[:2], restants[2:]]


def test_ac_03_6_un_anonyme_ne_peut_pas_reserver_un_objet_retire(
    client: TestClient, db: Session, item_velo: Item, alice: User
) -> None:
    marquer_supprime(db, alice)

    response = client.post("/reservations", json=demande_pour(item_velo))

    assert response.status_code == 401
    assert db.query(Reservation).count() == 0


def test_un_objet_retire_n_est_pas_reservable(
    client_bob: TestClient, db: Session, item_velo: Item, alice: User
) -> None:
    assert client_bob.get(f"/items/{item_velo.id}").json()["retire"] is False
    marquer_supprime(db, alice)

    response = client_bob.post("/reservations", json=demande_pour(item_velo))

    assert client_bob.get(f"/items/{item_velo.id}").json()["retire"] is True
    assert client_bob.get(f"/items/{item_velo.id}/actions").json() == {"peut_reserver": False}
    assert response.status_code == 409
    assert response.json() == {"detail": "Cet objet n'est plus proposé"}
    assert db.query(Reservation).count() == 0


def test_l_objet_d_un_homonyme_d_utilisateur_supprime_reste_en_ligne(
    client_bob: TestClient, db: Session, item_velo: Item, alice: User
) -> None:
    alice.display_name = "Utilisateur supprimé"
    db.flush()

    (item,) = client_bob.get("/items").json()

    assert item["retire"] is False
    assert client_bob.post("/reservations", json=demande_pour(item_velo)).status_code == 201


# --- US-05 — Garder un objet tant qu'une réservation est engagée ------------------------------

ENGAGEES = pytest.mark.parametrize(
    ("statut", "debut"),
    [
        ("a_payer", JOUR + timedelta(days=5)),
        ("active", JOUR + timedelta(days=5)),
        ("active", JOUR - timedelta(days=1)),
        ("active", JOUR - timedelta(days=30)),
    ],
    ids=["paiement-requis", "a-venir", "en-cours", "a-cloturer"],
)


@ENGAGEES
def test_ac_05_1_un_objet_avec_une_reservation_engagee_ne_peut_pas_etre_supprime(
    client_alice: TestClient, aujourdhui: date, db: Session, item_velo: Item, bob: User,
    statut: str, debut: date,
) -> None:
    ancien = reserver(db, item_velo, bob, date(2026, 1, 1), statut="terminee")
    paiement, avis = payer(db, ancien), noter(db, ancien)
    engagee = reserver(db, item_velo, bob, debut, statut=statut)

    response = client_alice.delete(f"/items/{item_velo.id}")

    assert response.status_code == 409
    assert "ne peut pas être supprimé" in response.json()["detail"]
    db.expire_all()
    assert db.get(Item, item_velo.id) is not None
    assert db.get(Reservation, engagee.id).statut == statut
    assert db.get(Payment, paiement.id) is not None
    assert db.get(Avis, avis.id) is not None


@pytest.mark.parametrize("statut", [None, "en_attente", "refusee", "annulee", "terminee"])
def test_ac_05_2_un_objet_sans_reservation_engagee_est_supprime(
    client_alice: TestClient, db: Session, item_velo: Item, bob: User, statut: str | None
) -> None:
    if statut is not None:
        reserver(db, item_velo, bob, date(2026, 10, 1), statut=statut)

    response = client_alice.delete(f"/items/{item_velo.id}")

    assert response.status_code == 204
    assert client_alice.get(f"/items/{item_velo.id}").status_code == 404
    assert db.query(Reservation).count() == 0


def test_ac_05_3_un_anonyme_ne_peut_pas_supprimer_un_objet(
    client: TestClient, db: Session, reservation_active: Reservation
) -> None:
    response = client.delete(f"/items/{reservation_active.item_id}")

    assert response.status_code == 401
    assert db.query(Item).count() == 1


def test_ac_05_4_le_refus_a_un_tiers_ne_revele_pas_la_reservation(
    client_carol: TestClient, db: Session, item_velo: Item, bob: User
) -> None:
    sans = client_carol.delete(f"/items/{item_velo.id}")
    reserver(db, item_velo, bob, JOUR)
    avec = client_carol.delete(f"/items/{item_velo.id}")

    assert sans.status_code == avec.status_code == 403
    assert sans.json() == avec.json()
    assert db.query(Item).count() == 1


def test_ac_05_5_supprimer_un_objet_inexistant(client_alice: TestClient) -> None:
    assert client_alice.delete("/items/999999").status_code == 404


# --- US-06 — Ne pas laisser un emprunteur annuler un prêt commencé ----------------------------

COMMENCE = pytest.mark.parametrize(
    "debut",
    [JOUR, JOUR - timedelta(days=2), JOUR - timedelta(days=30)],
    ids=["commence-aujourd-hui", "en-cours", "a-cloturer"],
)


def changer_statut(client: TestClient, reservation: Reservation, statut: str) -> Any:
    return client.patch(f"/reservations/{reservation.id}", json={"statut": statut})


@COMMENCE
def test_ac_06_1_l_emprunteur_ne_peut_pas_annuler_un_pret_commence(
    client_bob: TestClient, aujourdhui: date, db: Session, item_velo: Item, bob: User, debut: date
) -> None:
    pret = reserver(db, item_velo, bob, debut)

    response = changer_statut(client_bob, pret, "annulee")

    assert response.status_code == 409
    assert response.json()["detail"].startswith("Ce prêt a commencé")
    db.refresh(pret)
    assert pret.statut == "active"


@COMMENCE
def test_ac_06_2_annuler_n_est_plus_propose_a_l_emprunteur(
    client_bob: TestClient, aujourdhui: date, db: Session, item_velo: Item, bob: User, debut: date
) -> None:
    reserver(db, item_velo, bob, debut)

    (creneau,) = client_bob.get(f"/items/{item_velo.id}/creneaux").json()

    assert creneau["peut_annuler"] is False


def test_ac_06_3_l_emprunteur_annule_avant_le_debut(
    client_bob: TestClient, client_carol: TestClient, aujourdhui: date, db: Session,
    item_velo: Item, bob: User,
) -> None:
    pret = reserver(db, item_velo, bob, JOUR + timedelta(days=1))
    creneau = {
        "item_id": item_velo.id,
        "date_debut": str(pret.date_debut), "date_fin": str(pret.date_fin),
    }

    assert changer_statut(client_bob, pret, "annulee").json()["statut"] == "annulee"
    assert client_carol.post("/reservations", json=creneau).status_code == 201


@COMMENCE
@pytest.mark.parametrize("statut", ["annulee", "terminee"])
def test_ac_06_4_le_preteur_annule_ou_cloture_un_pret_commence(
    client_alice: TestClient, aujourdhui: date, db: Session, item_velo: Item, bob: User,
    debut: date, statut: str,
) -> None:
    pret = reserver(db, item_velo, bob, debut)

    (creneau,) = client_alice.get(f"/items/{item_velo.id}/creneaux").json()
    response = changer_statut(client_alice, pret, statut)

    assert creneau["peut_annuler"] and creneau["peut_cloturer"]
    assert response.status_code == 200
    assert response.json()["statut"] == statut


def test_ac_06_5_un_anonyme_ne_peut_pas_annuler(
    client: TestClient, aujourdhui: date, db: Session, reservation_active: Reservation
) -> None:
    response = changer_statut(client, reservation_active, "annulee")

    assert response.status_code == 401
    db.refresh(reservation_active)
    assert reservation_active.statut == "active"


def test_ac_06_6_le_refus_a_un_tiers_ne_revele_pas_l_etat(
    client_carol: TestClient, aujourdhui: date, db: Session, item_velo: Item, bob: User
) -> None:
    commence = reserver(db, item_velo, bob, JOUR)
    a_venir = reserver(db, item_velo, bob, JOUR + timedelta(days=20))

    reponses = [changer_statut(client_carol, pret, "annulee") for pret in (commence, a_venir)]

    assert [r.status_code for r in reponses] == [403, 403]
    assert reponses[0].json() == reponses[1].json()


def test_ac_06_7_annuler_une_reservation_inexistante(client_bob: TestClient) -> None:
    response = client_bob.patch("/reservations/999999", json={"statut": "annulee"})

    assert response.status_code == 404


def test_ac_06_8_une_demande_en_attente_se_retire_meme_apres_sa_date_de_debut(
    client_bob: TestClient, aujourdhui: date, db: Session, item_velo: Item, bob: User
) -> None:
    demande = reserver(db, item_velo, bob, JOUR - timedelta(days=10), statut="en_attente")

    response = changer_statut(client_bob, demande, "annulee")

    assert response.status_code == 200
    assert response.json()["statut"] == "annulee"


# --- la suppression elle-même, dans le service ------------------------------------------------


def test_le_compte_est_anonymise_en_base(db: Session, alice: User) -> None:
    donner_mot_de_passe(db, alice)
    alice.establishment = "ESIEE"
    db.flush()
    version = alice.token_version

    suppression(db).supprimer(alice, mot_de_passe=MOT_DE_PASSE, aujourdhui=JOUR)

    db.expire_all()
    assert alice.display_name == "Utilisateur supprimé"
    assert (alice.email, alice.password_hash, alice.establishment) == (None, None, None)
    assert alice.deleted_at is not None
    assert alice.token_version == version + 1
    assert alice.profile_updated_at is None  # ce n'est pas une modification du profil


def test_les_objets_sans_demande_sont_effaces_et_les_autres_perdent_leur_description(
    db: Session, alice: User, bob: User, item_velo: Item
) -> None:
    donner_mot_de_passe(db, alice)
    jamais_demande = nouvel_item(db, alice, "Perceuse", description="Appelez Alice").id
    chez_bob = nouvel_item(db, bob, "Tente", description="Deux places")
    reserver(db, item_velo, bob, date(2026, 1, 1), statut="annulee")

    suppression(db).supprimer(alice, mot_de_passe=MOT_DE_PASSE, aujourdhui=JOUR)

    db.expire_all()
    assert db.get(Item, jamais_demande) is None
    assert (item_velo.titre, item_velo.description) == ("Vélo de ville", None)
    assert chez_bob.description == "Deux places"


# --- DELETE /auth/me --------------------------------------------------------------------------


@pytest.fixture
def comptes(db: Session, aujourdhui: date, alice: User, bob: User, carol: User) -> None:
    """Alice, Bob et Carol ont un vrai mot de passe, et la date du jour est fixée."""
    donner_mot_de_passe(db, alice, bob, carol)


avec_comptes = pytest.mark.usefixtures("comptes")


def supprimer(client: TestClient, **corps: Any) -> Any:
    corps = {"current_password": MOT_DE_PASSE, "confirmation": True, **corps}
    return client.request("DELETE", "/auth/me", json=corps)


def verifier_intact(db: Session, user: User, nom: str) -> None:
    db.expire_all()
    assert user.deleted_at is None
    assert (user.display_name, user.email) == (nom, f"{nom.lower()}@esiee.fr")
    assert user.token_version == 0


def bloquantes(response: Any) -> list[tuple[int, str, str]]:
    assert response.status_code == 409
    return [(r["id"], r["statut"], r["role"]) for r in response.json()["reservations"]]


# --- US-01 — Supprimer mon compte -------------------------------------------------------------


@avec_comptes
def test_ac_01_1_la_suppression_repond_204(
    client_alice: TestClient, db: Session, alice: User
) -> None:
    response = supprimer(client_alice)

    assert response.status_code == 204
    db.refresh(alice)
    assert alice.supprime


@avec_comptes
def test_ac_01_2_connexion_refusee_comme_pour_un_compte_inconnu(
    client: TestClient, client_alice: TestClient
) -> None:
    identifiants = {"username": "alice@esiee.fr", "password": MOT_DE_PASSE}
    assert client.post("/auth/login", data=identifiants).status_code == 200
    supprimer(client_alice)

    response = client.post("/auth/login", data=identifiants)
    inconnu = client.post("/auth/login", data={**identifiants, "username": "inconnu@esiee.fr"})

    assert response.status_code == inconnu.status_code == 401
    assert response.json() == inconnu.json()


@avec_comptes
def test_ac_01_3_les_deux_sessions_sont_coupees(
    client: TestClient, client_alice: TestClient
) -> None:
    jeton = client.post(
        "/auth/login", data={"username": "alice@esiee.fr", "password": MOT_DE_PASSE}
    ).json()["access_token"]
    second_appareil = {"Authorization": f"Bearer {jeton}"}
    assert client.get("/auth/me", headers=second_appareil).status_code == 200

    supprimer(client_alice)

    assert client.get("/auth/me", headers=second_appareil).status_code == 401
    assert client_alice.get("/auth/me").status_code == 401


@avec_comptes
def test_ac_01_4_nom_email_et_etablissement_n_apparaissent_plus(
    client_alice: TestClient, client_bob: TestClient, db: Session, item_velo: Item,
    alice: User, bob: User,
) -> None:
    alice.establishment = "ESIEE Paris"
    tente = nouvel_item(db, bob, "Tente")
    reserver(db, item_velo, bob, date(2026, 1, 1), statut="terminee")
    reserver(db, tente, alice, date(2026, 2, 1), statut="terminee")
    urls = [
        "/items", f"/items/{item_velo.id}", f"/items/{item_velo.id}/creneaux",
        "/reservations/prets", "/reservations/emprunts",
    ]
    assert "Alice" in "".join(client_bob.get(url).text for url in urls)

    supprimer(client_alice)

    reponses = [client_bob.get(url) for url in urls]
    assert [r.status_code for r in reponses] == [200] * len(urls)
    tout = "".join(r.text for r in reponses)
    for donnee in ("Alice", "alice@esiee.fr", "ESIEE Paris"):
        assert donnee not in tout


@avec_comptes
def test_ac_01_5_reinscription_avec_le_meme_email_et_un_compte_vide(
    client: TestClient, client_alice: TestClient, db: Session, item_velo: Item,
    alice: User, bob: User,
) -> None:
    noter(db, reserver(db, item_velo, bob, date(2026, 1, 1), statut="terminee"))
    supprimer(client_alice)
    identifiants = {"username": "alice@esiee.fr", "password": MOT_DE_PASSE}

    inscription = client.post("/auth/register", json={
        "email": "alice@esiee.fr", "password": MOT_DE_PASSE, "display_name": "Alice",
    })
    jeton = client.post("/auth/login", data=identifiants).json()["access_token"]
    entetes = {"Authorization": f"Bearer {jeton}"}

    assert inscription.status_code == 201
    nouvel_id = inscription.json()["id"]
    assert nouvel_id != alice.id
    assert db.query(Item).filter_by(owner_id=nouvel_id).count() == 0
    for url in ("/reservations", "/reservations/prets", "/reservations/emprunts"):
        assert client.get(url, headers=entetes).json() == []
    assert client.get(f"/users/{nouvel_id}/profile").json()["avis"] == []


@avec_comptes
def test_ac_01_6_ma_demande_en_attente_est_annulee_et_le_creneau_libere(
    client_bob: TestClient, client_carol: TestClient, db: Session,
    reservation_en_attente: Reservation,
) -> None:
    creneau = demande_pour(reservation_en_attente.item)
    assert client_carol.post("/reservations", json=creneau).status_code == 409

    assert supprimer(client_bob).status_code == 204

    db.refresh(reservation_en_attente)
    assert reservation_en_attente.statut == "annulee"
    assert client_carol.post("/reservations", json=creneau).status_code == 201


@avec_comptes
def test_ac_01_7_un_anonyme_ne_peut_pas_supprimer_de_compte(
    client: TestClient, db: Session
) -> None:
    assert supprimer(client).status_code == 401
    assert db.query(User).filter(User.deleted_at.is_not(None)).count() == 0


@avec_comptes
def test_ac_01_8_mot_de_passe_errone(client_alice: TestClient, db: Session, alice: User) -> None:
    response = supprimer(client_alice, current_password="pas-le-bon")

    assert response.status_code == 403
    assert response.json() == {"detail": "Le mot de passe actuel est incorrect"}
    verifier_intact(db, alice, "Alice")
    assert client_alice.get("/auth/me").status_code == 200  # toujours connectée


@avec_comptes
@pytest.mark.parametrize(
    "corps",
    [
        {"confirmation": True},
        {"current_password": "", "confirmation": True},
        {"current_password": MOT_DE_PASSE},
        {"current_password": MOT_DE_PASSE, "confirmation": False},
        {"current_password": MOT_DE_PASSE, "confirmation": "oui"},
    ],
    ids=["sans-mdp", "mdp-vide", "sans-case", "case-non-cochee", "case-pas-un-booleen"],
)
def test_ac_01_9_mot_de_passe_absent_ou_case_non_cochee(
    client_alice: TestClient, db: Session, alice: User, corps: dict[str, Any]
) -> None:
    response = client_alice.request("DELETE", "/auth/me", json=corps)

    assert response.status_code == 422
    verifier_intact(db, alice, "Alice")


@avec_comptes
def test_ac_01_10_supprimer_le_compte_d_un_autre_est_refuse(
    client_alice: TestClient, db: Session, alice: User, bob: User
) -> None:
    assert supprimer(client_alice, user_id=bob.id).status_code == 422
    verifier_intact(db, alice, "Alice")
    verifier_intact(db, bob, "Bob")


@avec_comptes
def test_ac_01_11_une_seconde_suppression_donne_401_et_ne_change_rien(
    client_alice: TestClient, db: Session, alice: User
) -> None:
    supprimer(client_alice)
    db.refresh(alice)
    avant = (alice.deleted_at, alice.token_version)

    response = supprimer(client_alice)

    assert response.status_code == 401
    db.refresh(alice)
    assert (alice.deleted_at, alice.token_version) == avant


@avec_comptes
def test_ac_01_12_un_refus_donne_la_raison_sans_le_mot_de_passe(
    client_bob: TestClient, reservation_active: Reservation
) -> None:
    refus = [
        supprimer(client_bob, current_password="secret-errone"),
        supprimer(client_bob, confirmation=False),
        supprimer(client_bob),
    ]

    assert [r.status_code for r in refus] == [403, 422, 409]
    for response in refus:
        assert response.json()["detail"]
        assert "secret-errone" not in response.text
        assert MOT_DE_PASSE not in response.text


@avec_comptes
def test_ac_01_13_mot_de_passe_errone_sans_la_liste_de_ce_qui_bloque(
    client_bob: TestClient, reservation_active: Reservation
) -> None:
    response = supprimer(client_bob, current_password="pas-le-bon")

    assert response.status_code == 403
    assert response.json() == {"detail": "Le mot de passe actuel est incorrect"}


# --- US-02 — Savoir ce qui bloque la suppression ----------------------------------------------


@avec_comptes
def test_ac_02_1_un_emprunt_en_cours_bloque(
    client_bob: TestClient, db: Session, bob: User, reservation_active: Reservation
) -> None:
    assert bloquantes(supprimer(client_bob)) == [(reservation_active.id, "en_cours", "emprunteur")]
    verifier_intact(db, bob, "Bob")


@avec_comptes
def test_ac_02_2_un_pret_en_cours_bloque(
    client_alice: TestClient, db: Session, alice: User, reservation_active: Reservation
) -> None:
    assert bloquantes(supprimer(client_alice)) == [(reservation_active.id, "en_cours", "preteur")]
    verifier_intact(db, alice, "Alice")


@avec_comptes
def test_ac_02_3_un_pret_a_cloturer_bloque_le_preteur(
    client_alice: TestClient, db: Session, item_velo: Item, alice: User, bob: User
) -> None:
    pret = reserver(db, item_velo, bob, JOUR - timedelta(days=30))

    assert bloquantes(supprimer(client_alice)) == [(pret.id, "a_cloturer", "preteur")]
    verifier_intact(db, alice, "Alice")


@avec_comptes
def test_ac_02_4_un_pret_a_cloturer_bloque_l_emprunteur(
    client_bob: TestClient, db: Session, item_velo: Item, bob: User
) -> None:
    pret = reserver(db, item_velo, bob, JOUR - timedelta(days=30))

    assert bloquantes(supprimer(client_bob)) == [(pret.id, "a_cloturer", "emprunteur")]
    verifier_intact(db, bob, "Bob")


LES_DEUX = pytest.mark.parametrize(
    ("qui", "role"), [("client_alice", "preteur"), ("client_bob", "emprunteur")]
)


@avec_comptes
@LES_DEUX
def test_ac_02_5_une_reservation_a_venir_bloque_les_deux(
    request: pytest.FixtureRequest, db: Session, item_velo: Item, alice: User, bob: User,
    qui: str, role: str,
) -> None:
    a_venir = reserver(db, item_velo, bob, JOUR + timedelta(days=1))

    response = supprimer(request.getfixturevalue(qui))

    assert bloquantes(response) == [(a_venir.id, "a_venir", role)]
    verifier_intact(db, alice, "Alice")
    verifier_intact(db, bob, "Bob")


@avec_comptes
@LES_DEUX
def test_ac_02_6_paiement_requis_bloque_les_deux(
    request: pytest.FixtureRequest, db: Session, item_velo: Item, alice: User, bob: User,
    qui: str, role: str,
) -> None:
    a_payer = reserver(db, item_velo, bob, JOUR + timedelta(days=1), statut="a_payer")

    response = supprimer(request.getfixturevalue(qui))

    assert bloquantes(response) == [(a_payer.id, "a_payer", role)]
    verifier_intact(db, alice, "Alice")
    verifier_intact(db, bob, "Bob")


@avec_comptes
def test_ac_02_7_toutes_les_reservations_bloquantes_sont_listees(
    client_alice: TestClient, db: Session, item_velo: Item, bob: User, alice: User
) -> None:
    tente = nouvel_item(db, bob, "Tente")
    a_venir = reserver(db, item_velo, bob, JOUR + timedelta(days=10))
    a_cloturer = reserver(db, tente, alice, JOUR - timedelta(days=30))
    reserver(db, item_velo, bob, JOUR + timedelta(days=40), statut="en_attente")
    reserver(db, item_velo, bob, date(2026, 1, 1), statut="terminee")

    response = supprimer(client_alice)

    assert response.status_code == 409
    assert response.json() == {
        "detail": "Des réservations empêchent la suppression de votre compte.",
        "reservations": [
            {
                "id": a_cloturer.id, "item": {"id": tente.id, "titre": "Tente"},
                "date_debut": "2026-08-04", "date_fin": "2026-08-08",
                "statut": "a_cloturer", "role": "emprunteur",
            },
            {
                "id": a_venir.id, "item": {"id": item_velo.id, "titre": "Vélo de ville"},
                "date_debut": "2026-09-13", "date_fin": "2026-09-17",
                "statut": "a_venir", "role": "preteur",
            },
        ],
    }


@avec_comptes
def test_ac_02_8_un_refus_ne_change_ni_compte_ni_annonces_ni_demandes(
    client_alice: TestClient, db: Session, item_velo: Item, alice: User, bob: User,
    reservation_active: Reservation, reservation_en_attente: Reservation,
) -> None:
    envoyee = reserver(
        db, nouvel_item(db, bob, "Tente"), alice, date(2026, 11, 1), statut="en_attente"
    )
    jamais_demande = nouvel_item(db, alice, "Perceuse")

    assert supprimer(client_alice).status_code == 409

    verifier_intact(db, alice, "Alice")
    assert item_velo.description == "Trois vitesses"
    assert db.get(Item, jamais_demande.id) is not None
    assert (reservation_en_attente.statut, envoyee.statut) == ("en_attente", "en_attente")


@avec_comptes
def test_ac_02_9_suppression_possible_une_fois_tout_regle(
    client_alice: TestClient, db: Session, item_velo: Item, bob: User,
    reservation_active: Reservation,
) -> None:
    a_venir = reserver(db, item_velo, bob, JOUR + timedelta(days=10))
    assert len(bloquantes(supprimer(client_alice))) == 2

    assert changer_statut(client_alice, reservation_active, "terminee").status_code == 200
    assert changer_statut(client_alice, a_venir, "annulee").status_code == 200

    assert supprimer(client_alice).status_code == 204


@avec_comptes
def test_ac_02_10_le_pret_d_un_autre_ne_bloque_pas_et_n_est_jamais_montre(
    client_alice: TestClient, db: Session, item_velo: Item, bob: User, carol: User
) -> None:
    a_moi = reserver(db, item_velo, carol, JOUR)
    reserver(db, nouvel_item(db, carol, "Tente"), bob, JOUR)  # entre Carol et Bob

    # Alice a un prêt en cours : elle ne voit que celui-là.
    assert bloquantes(supprimer(client_alice)) == [(a_moi.id, "en_cours", "preteur")]

    # Une fois le sien clôturé, celui des deux autres ne la bloque pas.
    changer_statut(client_alice, a_moi, "terminee")
    assert supprimer(client_alice).status_code == 204


# --- US-03 — Ne plus voir les annonces d'un prêteur parti (après une vraie suppression) -------


@avec_comptes
@pytest.mark.parametrize("statut", ["en_attente", "refusee", "annulee", "terminee"])
def test_ac_03_2_un_objet_avec_demande_est_garde_sans_description(
    client: TestClient, client_alice: TestClient, db: Session, item_velo: Item, bob: User,
    statut: str,
) -> None:
    reserver(db, item_velo, bob, date(2026, 10, 1), statut=statut)

    assert supprimer(client_alice).status_code == 204

    item = client.get(f"/items/{item_velo.id}").json()
    assert (item["titre"], item["description"], item["retire"]) == ("Vélo de ville", None, True)
    assert item["owner"]["display_name"] == "Utilisateur supprimé"


@avec_comptes
def test_ac_03_3_un_objet_sans_demande_n_existe_plus(
    client: TestClient, client_alice: TestClient, item_velo: Item
) -> None:
    item_id = item_velo.id

    supprimer(client_alice)

    assert client.get(f"/items/{item_id}").status_code == 404


@avec_comptes
def test_ac_03_4_ma_demande_en_attente_est_refusee(
    client_alice: TestClient, client_bob: TestClient, reservation_en_attente: Reservation
) -> None:
    supprimer(client_alice)

    (emprunt,) = client_bob.get("/reservations/emprunts").json()
    assert (emprunt["id"], emprunt["statut"]) == (reservation_en_attente.id, "refusee")


@avec_comptes
@pytest.mark.parametrize(("deja_demande", "attendu"), [(True, 409), (False, 404)])
def test_ac_03_5_une_demande_apres_le_depart_est_refusee(
    client_alice: TestClient, client_bob: TestClient, db: Session, item_velo: Item, bob: User,
    deja_demande: bool, attendu: int,
) -> None:
    if deja_demande:
        reserver(db, item_velo, bob, date(2026, 1, 1), statut="terminee")
    corps, avant = demande_pour(item_velo), db.query(Reservation).count()
    supprimer(client_alice)

    response = client_bob.post("/reservations", json=corps)

    assert response.status_code == attendu
    assert response.json()["detail"]
    assert db.query(Reservation).count() == avant


# --- US-04 — Garder mon historique quand l'autre est parti ------------------------------------


@avec_comptes
def test_ac_04_1_mon_emprunt_termine_reste_visible(
    client_alice: TestClient, client_bob: TestClient, pret_termine: Reservation
) -> None:
    supprimer(client_alice)

    (emprunt,) = client_bob.get("/reservations/emprunts").json()
    assert emprunt["item"]["titre"] == "Vélo de ville"
    assert (emprunt["date_debut"], emprunt["date_fin"]) == ("2026-09-01", "2026-09-05")
    assert (emprunt["statut"], emprunt["proprietaire"]) == ("terminee", "Utilisateur supprimé")


@avec_comptes
def test_ac_04_2_mon_pret_termine_reste_visible(
    client_alice: TestClient, client_bob: TestClient, pret_termine: Reservation
) -> None:
    supprimer(client_bob)

    (groupe,) = client_alice.get("/reservations/prets").json()
    (pret,) = groupe["prets"]
    assert (pret["date_debut"], pret["date_fin"]) == ("2026-09-01", "2026-09-05")
    assert (pret["statut"], pret["emprunteur"]) == ("terminee", "Utilisateur supprimé")


@avec_comptes
def test_ac_04_3_l_avis_et_la_moyenne_ne_changent_pas(
    client: TestClient, client_bob: TestClient, db: Session, pret_termine: Reservation
) -> None:
    noter(db, pret_termine)
    db.expire_all()
    url = f"/items/{pret_termine.item_id}"
    avant = (client.get(url).json(), client.get(f"{url}/avis").json())

    supprimer(client_bob)

    db.expire_all()
    assert (client.get(url).json(), client.get(f"{url}/avis").json()) == avant
    assert (avant[0]["note_moyenne"], avant[1][0]["commentaire"]) == (4.0, "Parfait")


@avec_comptes
def test_ac_04_4_mon_avis_reste_sur_l_objet_et_dans_mes_emprunts(
    client_alice: TestClient, client_bob: TestClient, db: Session, pret_termine: Reservation
) -> None:
    noter(db, pret_termine)

    supprimer(client_alice)

    db.expire_all()
    (avis,) = client_bob.get(f"/items/{pret_termine.item_id}/avis").json()
    (emprunt,) = client_bob.get("/reservations/emprunts").json()
    assert (avis["note"], avis["commentaire"]) == (4, "Parfait")
    assert emprunt["avis"] == {"note": 4, "commentaire": "Parfait"}


@avec_comptes
@pytest.mark.parametrize("qui", ["client_alice", "client_bob"])
def test_ac_04_5_la_trace_du_paiement_est_conservee(
    request: pytest.FixtureRequest, db: Session, pret_termine: Reservation, qui: str
) -> None:
    paiement = payer(db, pret_termine)

    assert supprimer(request.getfixturevalue(qui)).status_code == 204

    db.expire_all()
    paiement = db.get(Payment, paiement.id)
    assert (paiement.reservation_id, paiement.amount_cents, paiement.status) == (
        pret_termine.id, 3400, "payee",
    )


@avec_comptes
def test_ac_04_6_un_tiers_n_accede_toujours_pas_au_pret(
    client_alice: TestClient, client_carol: TestClient, pret_termine: Reservation
) -> None:
    url = f"/reservations/{pret_termine.id}"
    avant = client_carol.get(url)
    supprimer(client_alice)

    apres = client_carol.get(url)

    assert avant.status_code == apres.status_code == 403
    assert avant.json() == apres.json()


@avec_comptes
def test_ac_04_7_un_avis_reste_possible_apres_le_depart_du_preteur(
    client_alice: TestClient, client_bob: TestClient, pret_termine: Reservation
) -> None:
    supprimer(client_alice)

    response = client_bob.post(f"/reservations/{pret_termine.id}/avis", json={"note": 5})

    assert response.status_code == 201
    (avis,) = client_bob.get(f"/items/{pret_termine.item_id}/avis").json()
    assert avis["note"] == 5


@avec_comptes
def test_les_journaux_ne_contiennent_aucune_donnee_personnelle(
    client_alice: TestClient, client_bob: TestClient, client_carol: TestClient,
    reservation_active: Reservation, caplog: pytest.LogCaptureFixture,
) -> None:
    with caplog.at_level(logging.DEBUG, logger="app"):
        codes = [
            supprimer(client_carol).status_code,
            supprimer(client_alice, current_password="secret-errone").status_code,
            supprimer(client_bob).status_code,
        ]

    assert codes == [204, 403, 409]
    for donnee in ("Alice", "Bob", "Carol", "@esiee.fr", "secret-errone", MOT_DE_PASSE):
        assert donnee not in caplog.text


def test_les_erreurs_sql_n_affichent_pas_les_valeurs() -> None:
    # Sinon une erreur 500 écrirait dans les journaux l'email ou le nom envoyés à la base.
    assert engine_de_l_application.hide_parameters is True
