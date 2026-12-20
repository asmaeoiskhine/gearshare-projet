"""Inscription, connexion, jeton et get_current_user (séance 5)."""
from datetime import datetime, timedelta, timezone

import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import create_access_token, verify_password
from app.models import User

ALICE = {"email": "alice@esiee.fr", "password": "motdepasse-alice", "display_name": "Alice"}


@pytest.fixture
def alice_inscrite(client: TestClient) -> dict:
    """Alice inscrite par l'API, avec un vrai mot de passe haché (pour tester le login)."""
    response = client.post("/auth/register", json=ALICE)
    assert response.status_code == 201
    return response.json()


def login(client: TestClient, email: str, password: str):
    return client.post("/auth/login", data={"username": email, "password": password})


# --- inscription -------------------------------------------------------------------


def test_inscription_valide_renvoie_201_sans_mot_de_passe(client: TestClient, db: Session) -> None:
    response = client.post("/auth/register", json=ALICE)

    corps = response.json()
    assert response.status_code == 201
    assert set(corps) == {"id", "email", "display_name", "establishment"}
    en_base = db.get(User, corps["id"])
    assert en_base.password_hash.startswith("pbkdf2_sha256$600000$")
    assert ALICE["password"] not in en_base.password_hash
    assert verify_password(ALICE["password"], en_base.password_hash)


def test_inscription_avec_un_email_deja_pris_renvoie_409(
    client: TestClient, alice_inscrite: dict
) -> None:
    response = client.post("/auth/register", json=ALICE)

    assert response.status_code == 409


@pytest.mark.parametrize(
    "champs",
    [
        {"email": "pas-un-email"},
        {"password": "abcd"},          # 4 caractères
        {"password": "a" * 200},       # 200 caractères
        {"display_name": "A"},
        {"role": "admin"},             # champ inconnu
    ],
)
def test_inscription_invalide_renvoie_422(client: TestClient, champs: dict) -> None:
    response = client.post("/auth/register", json={**ALICE, **champs})

    assert response.status_code == 422


# --- connexion -----------------------------------------------------------------------


def test_connexion_valide_renvoie_un_jeton(client: TestClient, alice_inscrite: dict) -> None:
    response = login(client, ALICE["email"], ALICE["password"])

    corps = response.json()
    assert response.status_code == 200
    assert corps["token_type"] == "bearer"
    assert corps["expires_in"] == settings.jwt_expire_minutes * 60


def test_le_payload_du_jeton_ne_contient_que_sub_ver_iat_exp(
    client: TestClient, alice_inscrite: dict
) -> None:
    jeton = login(client, ALICE["email"], ALICE["password"]).json()["access_token"]

    payload = jwt.decode(jeton, options={"verify_signature": False})  # lisible sans clé !
    assert set(payload) == {"sub", "ver", "iat", "exp"}
    assert payload["sub"] == str(alice_inscrite["id"])
    assert payload["ver"] == 0


@pytest.mark.parametrize(
    ("email", "password"),
    [
        ("alice@esiee.fr", "mauvais-mot-de-passe"),     # mauvais mot de passe
        ("personne@esiee.fr", "motdepasse-alice"),     # email inexistant
    ],
)
def test_echec_de_connexion_renvoie_toujours_le_meme_401(
    client: TestClient, alice_inscrite: dict, email: str, password: str
) -> None:
    response = login(client, email, password)

    assert response.status_code == 401
    assert response.headers["WWW-Authenticate"] == "Bearer"
    assert response.json() == {"detail": "Email ou mot de passe incorrect"}


def test_connexion_d_un_compte_au_condensat_malforme_renvoie_401_et_pas_500(
    client: TestClient, alice: User
) -> None:
    # la fixture alice a password_hash = "x", comme l'utilisateur de démo de la séance 4
    response = login(client, "alice@esiee.fr", "x")

    assert response.status_code == 401


# --- get_current_user --------------------------------------------------------------


def test_me_renvoie_l_utilisateur_connecte(client_alice: TestClient, alice: User) -> None:
    response = client_alice.get("/auth/me")

    assert response.status_code == 200
    assert response.json() == {
        "id": alice.id,
        "email": "alice@esiee.fr",
        "display_name": "Alice",
        "establishment": None,
    }


def _jeton(sub: str, *, minutes: int = 5, secret: str | None = None) -> str:
    now = datetime.now(timezone.utc)
    payload = {"sub": sub, "ver": 0, "iat": now, "exp": now + timedelta(minutes=minutes)}
    return jwt.encode(payload, secret or settings.jwt_secret, algorithm="HS256")


@pytest.mark.parametrize(
    "fabrique_en_tete",
    [
        lambda alice: {},                                                       # pas de jeton
        lambda alice: {"Authorization": "Bearer nimportequoi"},                 # malformé
        lambda alice: {"Authorization": f"Bearer {_jeton(str(alice.id), minutes=-1)}"},  # expiré
        lambda alice: {"Authorization": f"Bearer {_jeton(str(alice.id), secret='secret')}"},  # mauvaise signature
        lambda alice: {"Authorization": f"Bearer {_jeton('999999')}"},          # utilisateur disparu
        lambda alice: {"Authorization": f"Bearer {_jeton('abc')}"},             # sub non entier
    ],
    ids=["absent", "malforme", "expire", "mauvaise-signature", "utilisateur-disparu", "sub-invalide"],
)
def test_me_renvoie_le_meme_401_quelle_que_soit_la_cause(
    client: TestClient, alice: User, fabrique_en_tete
) -> None:
    response = client.get("/auth/me", headers=fabrique_en_tete(alice))

    assert response.status_code == 401
    assert response.headers["WWW-Authenticate"] == "Bearer"
    assert response.json() == {"detail": "Identifiants invalides"}


@pytest.mark.parametrize(
    ("avance", "attendu"),
    [(3, 200), (60, 401)],
    ids=["petit-recul-tolere", "trop-loin-dans-le-futur"],
)
def test_jeton_venu_du_futur(
    client: TestClient, alice: User, avance: int, attendu: int
) -> None:
    """L'horloge a reculé de `avance` secondes depuis la création du jeton."""
    iat = datetime.now(timezone.utc) + timedelta(seconds=avance)
    payload = {"sub": str(alice.id), "ver": 0, "iat": iat, "exp": iat + timedelta(minutes=5)}
    jeton = jwt.encode(payload, settings.jwt_secret, algorithm="HS256")

    response = client.get("/auth/me", headers={"Authorization": f"Bearer {jeton}"})

    assert response.status_code == attendu


def test_jeton_alg_none_refuse(client: TestClient, alice: User) -> None:
    jeton = jwt.encode(
        {"sub": str(alice.id), "ver": 0, "exp": 9999999999, "iat": 0}, key=None, algorithm="none"
    )

    response = client.get("/auth/me", headers={"Authorization": f"Bearer {jeton}"})

    assert response.status_code == 401


def test_utilisateur_supprime_apres_emission_du_jeton_renvoie_401(
    client: TestClient, db: Session, carol: User
) -> None:
    jeton = create_access_token(carol.id, carol.token_version)
    db.delete(carol)
    db.flush()

    response = client.get("/auth/me", headers={"Authorization": f"Bearer {jeton}"})

    assert response.status_code == 401
