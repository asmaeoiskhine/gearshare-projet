"""Feature « mon compte » : un test par critère d'acceptation, plus les prérequis."""
from datetime import datetime, timedelta, timezone

import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import update
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import hash_password
from app.models import Item, User
from app.repositories.user import UserRepository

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
