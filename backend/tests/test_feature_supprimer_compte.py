"""Feature « Supprimer mon compte » : docs/features/supprimer-compte/."""
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.security import hash_password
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
    assert [i["id"] for i in client.get("/items", params=params).json()] == [item_velo.id, reste.id]

    marquer_supprime(db, alice)

    assert [i["id"] for i in client.get("/items", params=params).json()] == [reste.id]


def test_la_pagination_ne_compte_pas_les_objets_retires(
    client: TestClient, db: Session, item_velo: Item, alice: User, carol: User
) -> None:
    restants = [nouvel_item(db, carol, f"Tente {i}").id for i in range(3)]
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
