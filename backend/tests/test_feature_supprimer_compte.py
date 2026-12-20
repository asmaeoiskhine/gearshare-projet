"""Feature « Supprimer mon compte » : docs/features/supprimer-compte/."""
from datetime import datetime, timezone
from typing import Any

import pytest
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import User

SUPPRIME_LE = datetime(2026, 9, 1, tzinfo=timezone.utc)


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
