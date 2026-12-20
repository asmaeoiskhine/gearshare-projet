"""Fixtures communes.

Depuis la séance 4, l'état vit dans PostgreSQL : les tests tournent sur une base
dédiée (TEST_DATABASE_URL), jamais sur la base de développement. Chaque test
s'exécute dans une transaction annulée à la fin : c'est l'équivalent du
`storage.reset_all()` de la séance 2, garanti par le moteur.
"""
from collections.abc import Iterator
from datetime import date
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine, text
from sqlalchemy.orm import Session, sessionmaker

from app.api.deps import get_db
from app.core.config import settings
from app.core.horloge import get_aujourdhui
from app.core.security import create_access_token
from app.main import app
from app.models import Base, Item, Reservation, User


@pytest.fixture(scope="session")
def engine() -> Iterator[Engine]:
    if not settings.test_database_url:
        pytest.exit("TEST_DATABASE_URL n'est pas définie : les tests refusent de toucher la base de dev.")
    engine = create_engine(settings.test_database_url)
    with engine.begin() as connection:
        connection.execute(text("CREATE EXTENSION IF NOT EXISTS btree_gist"))
    # create_all : uniquement pour les tests. En vrai, ce sont les migrations Alembic qui font foi.
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    yield engine
    Base.metadata.drop_all(engine)
    engine.dispose()


@pytest.fixture
def db(engine: Engine) -> Iterator[Session]:
    """Une session par test, dans une transaction annulée à la fin."""
    connection = engine.connect()
    transaction = connection.begin()
    session = sessionmaker(
        bind=connection,
        autoflush=False,
        autocommit=False,
        join_transaction_mode="create_savepoint",
    )()

    yield session

    session.close()
    transaction.rollback()  # tout ce que le test a écrit disparaît
    connection.close()


@pytest.fixture
def client(db: Session) -> Iterator[TestClient]:
    # La route demande get_db ; pendant les tests, elle reçoit la session de test
    # (qui ne fait jamais de commit).
    app.dependency_overrides[get_db] = lambda: db
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


@pytest.fixture
def aujourdhui(client: TestClient) -> date:
    """Fixe la date du jour de l'API au 3 septembre 2026. `client` retire l'override à la fin."""
    jour = date(2026, 9, 3)
    app.dependency_overrides[get_aujourdhui] = lambda: jour
    return jour


@pytest.fixture
def avant_le_pret(client: TestClient) -> date:
    """Fixe la date du jour avant `reservation_active` : Bob peut encore annuler."""
    jour = date(2026, 8, 31)
    app.dependency_overrides[get_aujourdhui] = lambda: jour
    return jour


def _bearer(user: User) -> dict[str, str]:
    # On fabrique le jeton directement : le login a ses propres tests,
    # les autres tests n'ont pas à le rejouer.
    return {"Authorization": f"Bearer {create_access_token(user.id, user.token_version)}"}


@pytest.fixture
def client_alice(client: TestClient, alice: User) -> TestClient:
    # Dépend de `client` sans s'en servir : c'est `client` qui installe l'override
    # de get_db. Et c'est une instance DISTINCTE : `client` reste anonyme.
    return TestClient(app, headers=_bearer(alice))


@pytest.fixture
def client_bob(client: TestClient, bob: User) -> TestClient:
    return TestClient(app, headers=_bearer(bob))


@pytest.fixture
def client_carol(client: TestClient, carol: User) -> TestClient:
    return TestClient(app, headers=_bearer(carol))


# --- données ------------------------------------------------------------------


@pytest.fixture
def alice(db: Session) -> User:
    user = User(email="alice@esiee.fr", display_name="Alice", password_hash="x")
    db.add(user)
    db.flush()
    return user


@pytest.fixture
def bob(db: Session) -> User:
    user = User(email="bob@esiee.fr", display_name="Bob", password_hash="x")
    db.add(user)
    db.flush()
    return user


@pytest.fixture
def carol(db: Session) -> User:
    user = User(email="carol@esiee.fr", display_name="Carol", password_hash="x")
    db.add(user)
    db.flush()
    return user


@pytest.fixture
def item_velo(db: Session, alice: User) -> Item:
    """Un vélo disponible, qui appartient à Alice."""
    item = Item(
        owner_id=alice.id, titre="Vélo de ville", description="Trois vitesses",
        tarif_jour=Decimal("8.50"),
    )
    db.add(item)
    db.flush()
    return item


@pytest.fixture
def reservation_active(db: Session, item_velo: Item, bob: User) -> Reservation:
    """Bob a réservé le vélo d'Alice du 1er au 5 septembre."""
    reservation = Reservation(
        item_id=item_velo.id, borrower_id=bob.id,
        date_debut=date(2026, 9, 1), date_fin=date(2026, 9, 5), statut="active",
    )
    db.add(reservation)
    db.flush()
    return reservation


@pytest.fixture
def reservation_en_attente(db: Session, item_velo: Item, bob: User) -> Reservation:
    reservation = Reservation(
        item_id=item_velo.id, borrower_id=bob.id,
        date_debut=date(2026, 10, 1), date_fin=date(2026, 10, 5), statut="en_attente",
    )
    db.add(reservation)
    db.flush()
    return reservation


@pytest.fixture
def pret_termine(db: Session, reservation_active: Reservation) -> Reservation:
    """Le prêt du vélo d'Alice à Bob, clôturé (feature avis)."""
    reservation_active.statut = "terminee"
    db.flush()
    return reservation_active
