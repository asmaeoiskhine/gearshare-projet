"""Hachage des mots de passe et jetons JWT.

Hachage : PBKDF2-HMAC-SHA256 de la bibliothèque standard, 600 000 itérations,
sel aléatoire de 16 octets. Le condensat stocké est auto-descriptif :

    pbkdf2_sha256$600000$<sel en hexa>$<condensat en hexa>
    └── algorithme ┘└ coût ┘└──── sel ────┘└──── condensat ────┘
"""
import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone

import jwt  # PyJWT

from app.core.config import settings

ALGORITHM = "pbkdf2_sha256"
ITERATIONS = 600_000
SALT_BYTES = 16

JWT_ALGORITHM = "HS256"
# Tolérance sur les dates du jeton : l'horloge peut reculer un peu (vu sous WSL : 2 s).
JWT_LEEWAY_SECONDS = 5


# --- mots de passe ---------------------------------------------------------------


def hash_password(password: str, iterations: int = ITERATIONS) -> str:
    salt = secrets.token_bytes(SALT_BYTES)  # secrets, pas random : imprévisible
    dk = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, iterations)
    return f"{ALGORITHM}${iterations}${salt.hex()}${dk.hex()}"


def verify_password(plain: str, stored: str | None) -> bool:
    if stored is None:
        return False  # compte supprimé : plus de condensat
    try:
        algorithm, iterations_txt, salt_hex, hash_hex = stored.split("$")
        salt, expected = bytes.fromhex(salt_hex), bytes.fromhex(hash_hex)
        iterations = int(iterations_txt)  # le coût est relu dans la chaîne, pas dans la constante
    except ValueError:
        return False  # condensat malformé (ex. "x") : on refuse, sans erreur 500
    if algorithm != ALGORITHM or iterations < 1:
        return False
    dk = hashlib.pbkdf2_hmac("sha256", plain.encode(), salt, iterations)
    return hmac.compare_digest(dk, expected)  # comparaison en temps constant


# --- jetons JWT ------------------------------------------------------------------


def create_access_token(user_id: int, token_version: int) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(user_id),  # la spécification exige une chaîne
        "ver": token_version,  # comparée à celle de l'utilisateur : dépassée, session coupée
        "iat": now,
        "exp": now + timedelta(minutes=settings.jwt_expire_minutes),
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm=JWT_ALGORITHM)


def decode_access_token(token: str) -> tuple[int, int]:
    """Renvoie l'identifiant de l'utilisateur et la version du jeton.

    Lève jwt.PyJWTError si le jeton est invalide (signature, format, expiré :
    `exp` est vérifié par jwt.decode), KeyError / ValueError si `sub` ou
    `ver` manque ou n'est pas un entier.
    """
    payload = jwt.decode(
        token,
        settings.jwt_secret,
        algorithms=[JWT_ALGORITHM],  # liste explicite : pas d'"alg: none"
        options={"require": ["exp", "iat", "sub", "ver"]},
        leeway=JWT_LEEWAY_SECONDS,  # vaut pour `iat` et pour `exp`
    )
    return int(payload["sub"]), int(payload["ver"])
