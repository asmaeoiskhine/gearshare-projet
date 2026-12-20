"""Feature « mon compte » : un test par critère d'acceptation, plus les prérequis."""
from collections.abc import Callable, Iterator
from datetime import datetime, timedelta, timezone

import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, select, update
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.exceptions import AccesRefuse
from app.core.security import hash_password, verify_password
from app.models import Avis, Item, Reservation, User
from app.repositories.user import UserRepository
from app.services.compte import CompteService

MDP_ALICE = "motdepasse-alice"
MDP_BOB = "motdepasse-bob-1"
NOUVEAU = "nouveau-motdepasse"
CHANGER_MDP = {
    "current_password": MDP_ALICE,
    "new_password": NOUVEAU,
    "new_password_confirmation": NOUVEAU,
}


@pytest.fixture(autouse=True)
def vrais_mots_de_passe(db: Session, alice: User, bob: User) -> None:
    """Les fixtures communes ont un condensat "x", qui ne correspond à aucun mot de passe.
    Peu d'itérations : le coût réel est testé ailleurs."""
    alice.password_hash = hash_password(MDP_ALICE, iterations=1_000)
    bob.password_hash = hash_password(MDP_BOB, iterations=1_000)
    db.flush()


def login(client: TestClient, email: str, password: str):
    return client.post("/auth/login", data={"username": email, "password": password})


def en_tete(client: TestClient, email: str, password: str) -> dict[str, str]:
    """Ouvre une session par l'API et renvoie son en-tête."""
    response = login(client, email, password)
    assert response.status_code == 200
    return {"Authorization": f"Bearer {response.json()['access_token']}"}

# --- prérequis : les colonnes de users --------------------------------------------------


def test_un_nouveau_compte_a_la_version_0_et_aucune_date_de_modification(
    db: Session, alice: User
) -> None:
    db.refresh(alice)

    assert alice.token_version == 0
    assert alice.profile_updated_at is None


# --- prérequis : la version du jeton ----------------------------------------------------


@pytest.mark.parametrize(
    ("methode", "url"), [("GET", "/auth/me"), ("POST", "/items"), ("GET", "/reservations")]
)
def test_ac_01_2_un_jeton_d_une_version_depassee_est_refuse(
    client_alice: TestClient, alice: User, db: Session, methode: str, url: str
) -> None:
    assert client_alice.get("/auth/me").status_code == 200
    alice.token_version += 1
    db.flush()

    response = client_alice.request(methode, url)

    assert response.status_code == 401
    assert response.json() == {"detail": "Identifiants invalides"}


def test_un_jeton_sans_version_est_refuse(client: TestClient, alice: User) -> None:
    # Un jeton émis avant la mise en production : bien signé, pas expiré, mais sans "ver".
    now = datetime.now(timezone.utc)
    payload = {"sub": str(alice.id), "iat": now, "exp": now + timedelta(minutes=5)}
    jeton = jwt.encode(payload, settings.jwt_secret, algorithm="HS256")

    response = client.get("/auth/me", headers={"Authorization": f"Bearer {jeton}"})

    assert response.status_code == 401


# --- prérequis : les réponses 422 -------------------------------------------------------


@pytest.mark.parametrize(
    "corps",
    [
        {"email": "dora@esiee.fr", "password": "secret-123", "display_name": "Dora"},  # trop court
        {"email": "dora@esiee.fr", "password": "secret-123-long"},  # display_name absent
    ],
    ids=["mot-de-passe-trop-court", "champ-absent"],
)
def test_une_erreur_422_ne_renvoie_pas_le_mot_de_passe_saisi(
    client: TestClient, corps: dict
) -> None:
    response = client.post("/auth/register", json=corps)

    assert response.status_code == 422
    assert "secret-123" not in response.text


def test_une_erreur_422_garde_le_champ_et_le_message(
    client: TestClient, client_bob: TestClient, item_velo: Item
) -> None:
    inscription = client.post(
        "/auth/register",
        json={"email": "dora@esiee.fr", "password": "court", "display_name": "Dora"},
    )
    # erreur d'un model_validator : elle porte sur tout le corps
    reservation = client_bob.post(
        "/reservations",
        json={"item_id": item_velo.id, "date_debut": "2026-10-05", "date_fin": "2026-10-01"},
    )

    assert inscription.status_code == reservation.status_code == 422
    [erreur] = inscription.json()["detail"]
    assert erreur["loc"] == ["body", "password"]
    assert erreur["msg"] == "String should have at least 12 characters"
    [erreur] = reservation.json()["detail"]
    assert erreur["loc"] == ["body"]
    assert "date_fin doit être postérieure à date_debut" in erreur["msg"]


# --- US-01 — Changer mon mot de passe ---------------------------------------------------


def test_ac_01_1_connexion_avec_le_nouveau_mot_de_passe_et_plus_avec_l_ancien(
    client: TestClient, client_alice: TestClient, alice: User
) -> None:
    response = client_alice.put("/auth/me/password", json=CHANGER_MDP)

    assert response.status_code == 204
    assert login(client, alice.email, NOUVEAU).status_code == 200
    assert login(client, alice.email, MDP_ALICE).status_code == 401


def test_ac_01_2_changer_de_mot_de_passe_coupe_les_deux_sessions(
    client: TestClient, alice: User
) -> None:
    telephone = en_tete(client, alice.email, MDP_ALICE)
    ordinateur = en_tete(client, alice.email, MDP_ALICE)

    response = client.put("/auth/me/password", json=CHANGER_MDP, headers=telephone)

    assert response.status_code == 204
    assert client.get("/auth/me", headers=telephone).status_code == 401
    assert client.get("/auth/me", headers=ordinateur).status_code == 401
    nouvelle = en_tete(client, alice.email, NOUVEAU)
    assert client.get("/auth/me", headers=nouvelle).status_code == 200


def test_ac_01_3_le_changement_repond_204_sans_contenu(client_alice: TestClient) -> None:
    response = client_alice.put("/auth/me/password", json=CHANGER_MDP)

    assert response.status_code == 204
    assert response.content == b""


def test_ac_01_4_un_anonyme_ne_peut_pas_changer_de_mot_de_passe(
    client: TestClient, alice: User, db: Session
) -> None:
    avant = alice.password_hash

    response = client.put("/auth/me/password", json=CHANGER_MDP)

    assert response.status_code == 401
    db.refresh(alice)
    assert alice.password_hash == avant


@pytest.mark.parametrize(
    ("actuel", "code"),
    [("mauvais-mot-de-passe", 403), ("", 422), (None, 422)],
    ids=["errone", "vide", "absent"],
)
def test_ac_01_5_mot_de_passe_actuel_errone_ou_absent(
    client_alice: TestClient, alice: User, db: Session, actuel: str | None, code: int
) -> None:
    avant = alice.password_hash
    corps = {**CHANGER_MDP, "current_password": actuel}
    if actuel is None:
        del corps["current_password"]

    response = client_alice.put("/auth/me/password", json=corps)

    assert response.status_code == code
    if code == 403:
        assert response.json() == {"detail": "Le mot de passe actuel est incorrect"}
    db.refresh(alice)
    assert alice.password_hash == avant
    assert client_alice.get("/auth/me").status_code == 200  # toujours connectée


def test_ac_01_6_les_deux_saisies_sont_differentes(
    client_alice: TestClient, alice: User, db: Session
) -> None:
    avant = alice.password_hash

    response = client_alice.put(
        "/auth/me/password", json={**CHANGER_MDP, "new_password_confirmation": NOUVEAU + "x"}
    )

    assert response.status_code == 422
    assert "Les deux saisies du nouveau mot de passe sont différentes" in response.text
    db.refresh(alice)
    assert alice.password_hash == avant


def test_ac_01_7_nouveau_mot_de_passe_identique_a_l_actuel(
    client_alice: TestClient, alice: User, db: Session
) -> None:
    avant = alice.password_hash

    response = client_alice.put(
        "/auth/me/password",
        json={
            "current_password": MDP_ALICE,
            "new_password": MDP_ALICE,
            "new_password_confirmation": MDP_ALICE,
        },
    )

    assert response.status_code == 409
    assert response.json() == {
        "detail": "Le nouveau mot de passe doit être différent du mot de passe actuel"
    }
    db.refresh(alice)
    assert alice.password_hash == avant
    assert client_alice.get("/auth/me").status_code == 200  # toujours connectée


@pytest.mark.parametrize(("longueur", "code"), [(11, 422), (12, 204), (128, 204), (129, 422)])
def test_ac_01_8_longueur_du_nouveau_mot_de_passe(
    client_alice: TestClient, alice: User, db: Session, longueur: int, code: int
) -> None:
    avant = alice.password_hash
    nouveau = "n" * longueur

    response = client_alice.put(
        "/auth/me/password",
        json={
            "current_password": MDP_ALICE,
            "new_password": nouveau,
            "new_password_confirmation": nouveau,
        },
    )

    assert response.status_code == code
    db.refresh(alice)
    assert (alice.password_hash == avant) == (code == 422)


def test_ac_01_9_changer_le_mot_de_passe_d_un_autre_est_refuse(
    client_alice: TestClient, alice: User, bob: User, db: Session
) -> None:
    avant = (alice.password_hash, bob.password_hash)

    response = client_alice.put("/auth/me/password", json={**CHANGER_MDP, "user_id": bob.id})

    assert response.status_code == 422
    db.refresh(alice)
    db.refresh(bob)
    assert (alice.password_hash, bob.password_hash) == avant


def test_ac_01_10_la_session_d_un_autre_utilisateur_reste_ouverte(
    client_alice: TestClient, client_bob: TestClient
) -> None:
    assert client_alice.put("/auth/me/password", json=CHANGER_MDP).status_code == 204

    assert client_bob.get("/auth/me").status_code == 200


def test_la_version_est_augmentee_par_la_base(db: Session, alice: User) -> None:
    # Un autre changement est passé entre la lecture d'Alice (version 0) et l'écriture.
    db.execute(
        update(User).where(User.id == alice.id).values(token_version=5),
        execution_options={"synchronize_session": False},
    )
    assert alice.token_version == 0

    UserRepository(db).update(alice, couper_sessions=True, password_hash="y")

    assert alice.token_version == 6


def test_changer_de_mot_de_passe_enregistre_la_date_de_modification(
    client_alice: TestClient, alice: User, db: Session
) -> None:
    client_alice.put("/auth/me/password", json=CHANGER_MDP)

    db.refresh(alice)
    assert alice.profile_updated_at is not None


# --- demandes simultanées (relecture) ---------------------------------------------------
#
# Il faut deux vraies transactions, donc de vrais commits : la fixture `db` n'en fait pas.
# Aucun thread : l'ordre des opérations est fixé, le résultat est toujours le même.


@pytest.fixture
def id_compte_commite(engine: Engine) -> Iterator[int]:
    with Session(engine) as session:
        user = User(
            email="dora@esiee.fr",
            display_name="Dora",
            password_hash=hash_password(MDP_ALICE, iterations=1_000),
        )
        session.add(user)
        session.commit()
        user_id = user.id
    yield user_id
    with Session(engine) as session:
        session.delete(session.get(User, user_id))
        session.commit()


DEMANDES_AVEC_ANCIEN_MDP = pytest.mark.parametrize(
    "demande",
    [
        lambda service, user: service.changer_email(
            user, email="intrus@esiee.fr", mot_de_passe=MDP_ALICE
        ),
        lambda service, user: service.changer_mot_de_passe(
            user, actuel=MDP_ALICE, nouveau="motdepasse-intrus"
        ),
    ],
    ids=["email", "mot-de-passe"],
)


@DEMANDES_AVEC_ANCIEN_MDP
def test_une_demande_en_cours_avec_l_ancien_mot_de_passe_est_refusee(
    engine: Engine, id_compte_commite: int, demande: Callable
) -> None:
    with Session(engine) as intrus, Session(engine) as titulaire:
        lu_par_l_intrus = intrus.get(User, id_compte_commite)  # avant le changement
        CompteService(UserRepository(titulaire)).changer_mot_de_passe(
            titulaire.get(User, id_compte_commite), actuel=MDP_ALICE, nouveau=NOUVEAU
        )
        titulaire.commit()

        with pytest.raises(AccesRefuse):
            demande(CompteService(UserRepository(intrus)), lu_par_l_intrus)

    with Session(engine) as session:
        user = session.get(User, id_compte_commite)
        assert user.email == "dora@esiee.fr"
        assert verify_password(NOUVEAU, user.password_hash)


@DEMANDES_AVEC_ANCIEN_MDP
def test_le_compte_est_verrouille_pendant_la_verification_du_mot_de_passe(
    engine: Engine, id_compte_commite: int, demande: Callable, monkeypatch: pytest.MonkeyPatch
) -> None:
    verrouille = []

    def verifier_et_tester_le_verrou(mot_de_passe: str, condensat: str) -> bool:
        # Une autre session tente de prendre la ligne, sans attendre.
        with Session(engine) as autre:
            try:
                autre.scalars(
                    select(User).where(User.id == id_compte_commite).with_for_update(nowait=True)
                ).one()
                verrouille.append(False)
            except OperationalError:
                verrouille.append(True)
        return verify_password(mot_de_passe, condensat)

    monkeypatch.setattr("app.services.compte.verify_password", verifier_et_tester_le_verrou)

    with Session(engine) as session:
        demande(CompteService(UserRepository(session)), session.get(User, id_compte_commite))
        session.rollback()

    assert verrouille == [True]


# --- US-02 — Changer mon email ----------------------------------------------------------

NOUVEL_EMAIL = "alice.b@esiee.fr"
CHANGER_EMAIL = {"email": NOUVEL_EMAIL, "current_password": MDP_ALICE}
EMAIL_PRIS = {"detail": "Un compte existe déjà avec cet email"}


def test_ac_02_1_connexion_avec_la_nouvelle_adresse_et_plus_avec_l_ancienne(
    client: TestClient, client_alice: TestClient, alice: User, db: Session
) -> None:
    ancienne = alice.email

    response = client_alice.put("/auth/me/email", json=CHANGER_EMAIL)

    assert response.status_code == 200
    assert response.json() == {
        "id": alice.id,
        "email": NOUVEL_EMAIL,
        "display_name": "Alice",
        "establishment": None,
    }
    assert login(client, NOUVEL_EMAIL, MDP_ALICE).status_code == 200
    assert login(client, ancienne, MDP_ALICE).status_code == 401
    db.refresh(alice)
    assert alice.profile_updated_at is not None


def test_ac_02_2_objets_reservations_et_avis_restent_rattaches(
    client_alice: TestClient,
    client_bob: TestClient,
    alice: User,
    bob: User,
    item_velo: Item,
    pret_termine: Reservation,
    db: Session,
) -> None:
    # Alice prête le vélo ; Bob l'a emprunté et a laissé un avis.
    avis = Avis(reservation_id=pret_termine.id, note=5)
    db.add(avis)
    db.flush()

    alice_change = client_alice.put("/auth/me/email", json=CHANGER_EMAIL)
    bob_change = client_bob.put(
        "/auth/me/email", json={"email": "bob.b@esiee.fr", "current_password": MDP_BOB}
    )

    assert alice_change.status_code == bob_change.status_code == 200
    # toujours les mêmes comptes, et pas de nouveaux avec la nouvelle adresse
    assert alice_change.json()["id"] == alice.id
    assert bob_change.json()["id"] == bob.id
    for ligne in (item_velo, pret_termine, avis):
        db.refresh(ligne)
    assert item_velo.owner_id == alice.id
    assert pret_termine.borrower_id == bob.id
    assert avis.reservation_id == pret_termine.id


def test_ac_02_3_les_deux_sessions_restent_ouvertes(client: TestClient, alice: User) -> None:
    telephone = en_tete(client, alice.email, MDP_ALICE)
    ordinateur = en_tete(client, alice.email, MDP_ALICE)

    response = client.put("/auth/me/email", json=CHANGER_EMAIL, headers=telephone)

    assert response.status_code == 200
    for session in (telephone, ordinateur):
        assert client.get("/auth/me", headers=session).json()["email"] == NOUVEL_EMAIL


def test_ac_02_4_l_ancienne_adresse_redevient_libre(
    client: TestClient, client_alice: TestClient, alice: User
) -> None:
    ancienne = alice.email
    assert client_alice.put("/auth/me/email", json=CHANGER_EMAIL).status_code == 200

    response = client.post(
        "/auth/register",
        json={"email": ancienne, "password": NOUVEAU, "display_name": "Autre Alice"},
    )

    assert response.status_code == 201
    assert response.json()["id"] != alice.id


def test_ac_02_5_un_anonyme_ne_peut_pas_changer_d_email(
    client: TestClient, alice: User, db: Session
) -> None:
    response = client.put("/auth/me/email", json=CHANGER_EMAIL)

    assert response.status_code == 401
    db.refresh(alice)
    assert alice.email == "alice@esiee.fr"


@pytest.mark.parametrize(
    ("corps", "code"),
    [
        ({"email": NOUVEL_EMAIL, "current_password": "mauvais-mot-de-passe"}, 403),
        # adresse prise : sans le bon mot de passe, on ne l'apprend pas
        ({"email": "bob@esiee.fr", "current_password": "mauvais-mot-de-passe"}, 403),
        ({"email": NOUVEL_EMAIL, "current_password": ""}, 422),
        ({"email": NOUVEL_EMAIL}, 422),
    ],
    ids=["errone", "errone-et-adresse-prise", "vide", "absent"],
)
def test_ac_02_6_mot_de_passe_actuel_errone_ou_absent(
    client_alice: TestClient, alice: User, db: Session, corps: dict, code: int
) -> None:
    response = client_alice.put("/auth/me/email", json=corps)

    assert response.status_code == code
    if code == 403:
        assert response.json() == {"detail": "Le mot de passe actuel est incorrect"}
    db.refresh(alice)
    assert alice.email == "alice@esiee.fr"
    assert client_alice.get("/auth/me").status_code == 200  # toujours connectée


@pytest.mark.parametrize("email", ["bob@esiee.fr", "BOB@Esiee.FR"])
def test_ac_02_7_adresse_deja_prise(
    client_alice: TestClient, alice: User, db: Session, email: str
) -> None:
    response = client_alice.put(
        "/auth/me/email", json={"email": email, "current_password": MDP_ALICE}
    )

    assert response.status_code == 409
    assert response.json() == EMAIL_PRIS
    db.refresh(alice)
    assert alice.email == "alice@esiee.fr"


def test_ac_02_7_deux_demandes_simultanees_donnent_un_409_et_pas_une_500(
    client_alice: TestClient, alice: User, db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Simule une course : l'adresse est prise, mais la vérification du service ne le voit pas.
    monkeypatch.setattr(UserRepository, "get_by_email", lambda self, email: None)

    response = client_alice.put(
        "/auth/me/email", json={"email": "bob@esiee.fr", "current_password": MDP_ALICE}
    )

    assert response.status_code == 409
    assert response.json() == EMAIL_PRIS
    db.refresh(alice)
    assert alice.email == "alice@esiee.fr"
    assert alice.profile_updated_at is None


@pytest.mark.parametrize("email", ["", "pas-un-email", "alice@"])
def test_ac_02_8_adresse_vide_ou_mal_formee(
    client_alice: TestClient, alice: User, db: Session, email: str
) -> None:
    response = client_alice.put(
        "/auth/me/email", json={"email": email, "current_password": MDP_ALICE}
    )

    assert response.status_code == 422
    db.refresh(alice)
    assert alice.email == "alice@esiee.fr"


@pytest.mark.parametrize("email", ["alice@esiee.fr", "ALICE@Esiee.FR"])
def test_ac_02_9_mon_adresse_actuelle_ne_change_rien(
    client_alice: TestClient, alice: User, db: Session, email: str
) -> None:
    response = client_alice.put(
        "/auth/me/email", json={"email": email, "current_password": MDP_ALICE}
    )

    assert response.status_code == 200
    assert response.json()["email"] == "alice@esiee.fr"
    db.refresh(alice)
    assert alice.email == "alice@esiee.fr"
    assert alice.profile_updated_at is None  # pas une modification


def test_ac_02_10_changer_l_email_d_un_autre_est_refuse(
    client_alice: TestClient, alice: User, bob: User, db: Session
) -> None:
    response = client_alice.put("/auth/me/email", json={**CHANGER_EMAIL, "user_id": bob.id})

    assert response.status_code == 422
    db.refresh(alice)
    db.refresh(bob)
    assert (alice.email, bob.email) == ("alice@esiee.fr", "bob@esiee.fr")


# --- US-03 — Changer mon nom affiché ----------------------------------------------------


def changer_nom(client: TestClient, nom: str):
    return client.put("/auth/me/display-name", json={"display_name": nom})


def test_ac_03_1_le_nouveau_nom_apparait_sur_l_annonce(
    client: TestClient, client_alice: TestClient, alice: User, item_velo: Item, db: Session
) -> None:
    response = changer_nom(client_alice, "Alice B.")

    assert response.status_code == 200
    assert response.json()["display_name"] == "Alice B."
    [annonce] = client.get("/items").json()
    assert annonce["owner"]["display_name"] == "Alice B."
    detail = client.get(f"/items/{item_velo.id}").json()
    assert detail["owner"]["display_name"] == "Alice B."
    db.refresh(alice)
    assert alice.profile_updated_at is not None


def test_ac_03_2_les_espaces_autour_du_nom_sont_retires(
    client_bob: TestClient, bob: User, db: Session
) -> None:
    response = changer_nom(client_bob, "   Robert   ")

    assert response.status_code == 200
    db.refresh(bob)
    assert bob.display_name == "Robert"


def test_ac_03_3_deux_utilisateurs_peuvent_avoir_le_meme_nom(
    client_bob: TestClient, alice: User, bob: User, db: Session
) -> None:
    response = changer_nom(client_bob, "Alice")

    assert response.status_code == 200
    db.refresh(bob)
    assert bob.display_name == alice.display_name == "Alice"


def test_ac_03_4_mon_nom_actuel_ne_change_rien(
    client_alice: TestClient, alice: User, db: Session
) -> None:
    response = changer_nom(client_alice, "Alice")

    assert response.status_code == 200
    db.refresh(alice)
    assert alice.display_name == "Alice"
    assert alice.profile_updated_at is None  # pas une modification


def test_ac_03_5_un_anonyme_ne_peut_pas_changer_de_nom(
    client: TestClient, alice: User, db: Session
) -> None:
    response = changer_nom(client, "Pirate")

    assert response.status_code == 401
    db.refresh(alice)
    assert alice.display_name == "Alice"


@pytest.mark.parametrize("nom", ["", "     "], ids=["vide", "espaces"])
def test_ac_03_6_nom_vide_ou_compose_d_espaces(
    client_alice: TestClient, alice: User, db: Session, nom: str
) -> None:
    response = changer_nom(client_alice, nom)

    assert response.status_code == 422
    db.refresh(alice)
    assert alice.display_name == "Alice"


@pytest.mark.parametrize(("longueur", "code"), [(1, 422), (2, 200), (80, 200), (81, 422)])
def test_ac_03_7_longueur_du_nom_sans_les_espaces_autour(
    client_alice: TestClient, alice: User, db: Session, longueur: int, code: int
) -> None:
    nom = "n" * longueur

    response = changer_nom(client_alice, f"   {nom}   ")

    assert response.status_code == code
    db.refresh(alice)
    assert alice.display_name == (nom if code == 200 else "Alice")


def test_un_nom_avec_un_caractere_nul_est_refuse(
    client_alice: TestClient, alice: User, db: Session
) -> None:
    # PostgreSQL ne sait pas stocker ce caractère : sans contrôle, c'est une erreur 500.
    response = changer_nom(client_alice, "Al\x00ice")

    assert response.status_code == 422
    db.refresh(alice)
    assert alice.display_name == "Alice"


def test_ac_03_8_changer_le_nom_d_un_autre_est_refuse(
    client_alice: TestClient, alice: User, bob: User, db: Session
) -> None:
    response = client_alice.put(
        "/auth/me/display-name", json={"display_name": "Pirate", "user_id": bob.id}
    )

    assert response.status_code == 422
    db.refresh(alice)
    db.refresh(bob)
    assert (alice.display_name, bob.display_name) == ("Alice", "Bob")


# --- US-04 — Accéder à la page « Mon compte » -------------------------------------------


@pytest.mark.parametrize(
    ("champs", "code"),
    [
        ({"current_password": "secret-errone"}, 403),
        ({"new_password": MDP_ALICE, "new_password_confirmation": MDP_ALICE}, 409),
        ({"new_password_confirmation": "secret-different"}, 422),
    ],
)
def test_ac_04_2_un_refus_donne_la_raison_sans_aucun_mot_de_passe(
    client_alice: TestClient, champs: dict, code: int
) -> None:
    corps = {**CHANGER_MDP, **champs}

    response = client_alice.put("/auth/me/password", json=corps)

    assert response.status_code == code
    assert response.json()["detail"]
    for mot_de_passe in corps.values():
        assert mot_de_passe not in response.text


def test_ac_04_1_me_donne_le_nom_et_l_email_a_jour(client_alice: TestClient, alice: User) -> None:
    changer_nom(client_alice, "Alice B.")
    client_alice.put("/auth/me/email", json=CHANGER_EMAIL)

    response = client_alice.get("/auth/me")

    assert response.status_code == 200
    assert response.json() == {
        "id": alice.id,
        "email": NOUVEL_EMAIL,
        "display_name": "Alice B.",
        "establishment": None,
    }


def test_ac_04_3_un_anonyme_ne_lit_aucune_information_de_compte(client: TestClient) -> None:
    response = client.get("/auth/me")

    assert response.status_code == 401
    assert response.json() == {"detail": "Identifiants invalides"}


@pytest.mark.parametrize(
    ("methode", "url", "corps"),
    [
        ("GET", "/auth/me", None),
        ("PUT", "/auth/me/password", CHANGER_MDP),
        ("PUT", "/auth/me/email", CHANGER_EMAIL),
        ("PUT", "/auth/me/display-name", {"display_name": "Alice B."}),
    ],
)
def test_ac_04_4_un_compte_disparu_est_traite_comme_non_connecte(
    client_alice: TestClient, alice: User, db: Session, methode: str, url: str, corps: dict | None
) -> None:
    db.delete(alice)
    db.flush()

    response = client_alice.request(methode, url, json=corps)

    assert response.status_code == 401
    assert response.json() == {"detail": "Identifiants invalides"}
