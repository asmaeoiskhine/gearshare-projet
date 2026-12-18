"""Feature « mon compte » : un test par critère d'acceptation, plus les prérequis."""
from datetime import datetime, timedelta, timezone

import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models import User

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
