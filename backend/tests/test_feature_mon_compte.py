"""Feature « mon compte » : un test par critère d'acceptation, plus les prérequis."""
from sqlalchemy.orm import Session

from app.models import User

# --- prérequis : les colonnes de users --------------------------------------------------


def test_un_nouveau_compte_a_la_version_0_et_aucune_date_de_modification(
    db: Session, alice: User
) -> None:
    db.refresh(alice)

    assert alice.token_version == 0
    assert alice.profile_updated_at is None
