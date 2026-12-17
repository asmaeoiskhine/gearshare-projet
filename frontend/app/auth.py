import os
from typing import Annotated

from fastapi import Depends, Request

COOKIE_JETON = "access_token"
# false en local (HTTP), true dès que le site est servi en HTTPS.
# Par défaut true : un oubli de configuration donne un cookie trop protégé, pas l'inverse.
COOKIE_SECURE = os.environ.get("COOKIE_SECURE", "true").lower() == "true"


def get_token(request: Request) -> str | None:
    """Le jeton appartient à la requête du navigateur (son cookie), pas au client d'API.
    Le frontend ne le vérifie jamais : pour lui, c'est une chaîne opaque."""
    return request.cookies.get(COOKIE_JETON)


Token = Annotated[str | None, Depends(get_token)]
