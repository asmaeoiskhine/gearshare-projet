"""Fixtures des tests du frontend.

Le backend est remplacé par un faux, au niveau du transport HTTP : les vraies méthodes
d'`api_client.py` sont exécutées (adresse, paramètres, jeton). Ces tests prouvent ce que la
page affiche, pas ce que le vrai backend répond : il a ses propres tests.
"""
import re
from collections.abc import Iterator
from html import unescape
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient

from app.api_client import api_client
from app.auth import COOKIE_JETON
from app.main import app

JETON = "jeton-de-test"


class FauxBackend:
    def __init__(self) -> None:
        self.reponses: dict[tuple[str, str], tuple[int, Any]] = {}
        self.appels: list[httpx.Request] = []

    def repond(self, methode: str, chemin: str, corps: Any, status: int = 200) -> None:
        self.reponses[(methode, chemin)] = (status, corps)

    def chemins(self) -> list[str]:
        return [appel.url.path for appel in self.appels]

    def __call__(self, requete: httpx.Request) -> httpx.Response:
        self.appels.append(requete)
        cle = (requete.method, requete.url.path)
        # Un appel non prévu fait échouer le test au lieu de passer inaperçu.
        assert cle in self.reponses, f"appel non prévu au backend : {cle}"
        status, corps = self.reponses[cle]
        return httpx.Response(status, json=corps)


@pytest.fixture
def faux_backend(monkeypatch: pytest.MonkeyPatch) -> Iterator[FauxBackend]:
    faux = FauxBackend()
    with httpx.Client(base_url="http://backend", transport=httpx.MockTransport(faux)) as http:
        monkeypatch.setattr(api_client, "_http", http)
        yield faux


@pytest.fixture
def visiteur(faux_backend: FauxBackend) -> TestClient:
    """Un navigateur sans cookie."""
    return TestClient(app, follow_redirects=False)


@pytest.fixture
def connecte(faux_backend: FauxBackend) -> TestClient:
    """Un navigateur avec un cookie de connexion."""
    return TestClient(app, follow_redirects=False, cookies={COOKIE_JETON: JETON})


def texte(html: str) -> str:
    """Le texte lu par l'utilisateur : sans balises, espaces regroupés."""
    return " ".join(unescape(re.sub(r"<[^>]*>", " ", html)).split())


def lignes(html: str) -> list[str]:
    """Le texte de chaque ligne de tableau, sans les en-têtes."""
    return [texte(ligne) for ligne in re.findall(r"<tr>(.*?)</tr>", html, re.S) if "<td" in ligne]
