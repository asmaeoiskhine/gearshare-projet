"""Feature « Supprimer mon compte » : docs/features/supprimer-compte/."""
from datetime import datetime, timezone
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.models import User

SUPPRIME_LE = datetime(2026, 9, 1, tzinfo=timezone.utc)
MOT_DE_PASSE = "motdepasse-de-test"


def marquer_supprime(db: Session, user: User) -> None:
    """Pose en base l'état final d'un compte supprimé, sans passer par la suppression."""
    user.email = user.password_hash = user.establishment = None
    user.display_name = "Utilisateur supprimé"
    user.deleted_at = SUPPRIME_LE
    db.flush()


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
