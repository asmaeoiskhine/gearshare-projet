"""Feature « Supprimer mon compte » : ce qui se passe quand deux actions se croisent.

Il faut deux vraies transactions, donc de vrais commits : la fixture `db` n'en fait pas.
Aucun thread : l'ordre des opérations est fixé, le résultat est toujours le même.

Un objet « lu avant » est gardé dans une variable et relu par une assertion : sans référence,
SQLAlchemy l'oublie et relit une valeur fraîche, et le test passerait même sans verrou.
"""
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Any

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import Engine, delete, text
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.api.deps import get_current_user_ecriture, get_db
from app.core.exceptions import (
    CompteSupprime,
    ConflitMetier,
    RessourceIntrouvable,
    SuppressionBloquee,
)
from app.core.security import create_access_token, hash_password
from app.main import app
from app.models import Item, Reservation, User
from app.repositories.item import ItemRepository
from app.repositories.reservation import ReservationRepository
from app.repositories.user import UserRepository
from app.services.compte import CompteService
from app.services.item import ItemService
from app.services.reservation import ReservationService
from tests.test_feature_supprimer_compte import MOT_DE_PASSE, marquer_supprime, suppression


@dataclass(frozen=True)
class Ids:
    preteur: int
    emprunteur: int
    item: int
    demande: int


@pytest.fixture
def ids(engine: Engine) -> Iterator[Ids]:
    """Emma prête une tente. Fred l'a demandée, la demande est en attente."""
    condensat = hash_password(MOT_DE_PASSE, iterations=1_000)
    with Session(engine) as session:
        emma = User(email="emma@esiee.fr", display_name="Emma", password_hash=condensat)
        fred = User(email="fred@esiee.fr", display_name="Fred", password_hash=condensat)
        session.add_all([emma, fred])
        session.flush()
        tente = Item(owner_id=emma.id, titre="Tente", tarif_jour=Decimal("5.00"))
        session.add(tente)
        session.flush()
        demande = Reservation(
            item_id=tente.id, borrower_id=fred.id,
            date_debut=date(2026, 10, 1), date_fin=date(2026, 10, 5),
        )
        session.add(demande)
        session.commit()
        ids = Ids(emma.id, fred.id, tente.id, demande.id)
    yield ids
    with Session(engine) as session:
        session.execute(delete(Item).where(Item.owner_id == ids.preteur))  # et ses réservations
        session.execute(delete(User).where(User.id.in_([ids.preteur, ids.emprunteur])))
        session.commit()


def reservations(session: Session) -> ReservationService:
    return ReservationService(ReservationRepository(session), ItemRepository(session))


def items(session: Session) -> ItemService:
    return ItemService(ItemRepository(session), ReservationRepository(session))


def verifier_l_attente(session: Session, action: Callable[[], object]) -> None:
    """L'action attend un verrou tenu par l'autre session : on abandonne au bout de 200 ms."""
    session.execute(text("SET LOCAL lock_timeout = '200ms'"))
    with pytest.raises(OperationalError, match="lock timeout"):
        action()
    session.rollback()


def test_accepter_relit_la_demande_apres_un_refus_concurrent(engine: Engine, ids: Ids) -> None:
    with Session(engine) as lente, Session(engine) as rapide:
        lue_avant = lente.get(Reservation, ids.demande)
        assert lue_avant.statut == "en_attente"
        reservations(rapide).refuser(ids.demande, current_user_id=ids.preteur)
        rapide.commit()

        with pytest.raises(ConflitMetier):
            reservations(lente).accepter(ids.demande, current_user_id=ids.preteur)

    with Session(engine) as session:
        assert session.get(Reservation, ids.demande).statut == "refusee"


def reserver(session: Session, ids: Ids) -> Reservation:
    return reservations(session).creer(
        item_id=ids.item, borrower_id=ids.emprunteur,
        debut=date(2026, 11, 1), fin=date(2026, 11, 3),
    )


def test_reserver_relit_l_objet_et_son_proprietaire(engine: Engine, ids: Ids) -> None:
    with Session(engine) as lente, Session(engine) as rapide:
        lu_avant = lente.get(Item, ids.item)
        assert lu_avant.owner.supprime is False
        marquer_supprime(rapide, rapide.get(User, ids.preteur))
        rapide.commit()

        with pytest.raises(ConflitMetier, match="n'est plus proposé"):
            reserver(lente, ids)


def test_reserver_un_objet_efface_entre_temps_leve_introuvable(engine: Engine, ids: Ids) -> None:
    with Session(engine) as lente, Session(engine) as rapide:
        lu_avant = lente.get(Item, ids.item)
        assert lu_avant.titre == "Tente"
        rapide.delete(rapide.get(Item, ids.item))
        rapide.commit()

        with pytest.raises(RessourceIntrouvable):
            reserver(lente, ids)


def test_une_ecriture_en_cours_d_un_compte_supprime_est_refusee(engine: Engine, ids: Ids) -> None:
    with Session(engine) as lente, Session(engine) as rapide:
        lu_avant = lente.get(User, ids.preteur)
        marquer_supprime(rapide, rapide.get(User, ids.preteur))
        rapide.commit()

        with pytest.raises(HTTPException) as refus:
            get_current_user_ecriture(lu_avant, lente)

    assert refus.value.status_code == 401


NOUVEL_OBJET = {"titre": "Perceuse", "tarif_jour": "5.00"}
CRENEAU = {"date_debut": "2026-11-01", "date_fin": "2026-11-03"}


@pytest.mark.parametrize(
    ("qui", "methode", "chemin", "corps"),
    [
        ("preteur", "POST", "/items", NOUVEL_OBJET),
        ("preteur", "PUT", "/items/{item}", NOUVEL_OBJET),
        ("preteur", "PATCH", "/items/{item}", {"description": "Appelez Emma"}),
        ("preteur", "DELETE", "/items/{item}", None),
        ("emprunteur", "POST", "/reservations", CRENEAU),
        ("emprunteur", "POST", "/reservations/{demande}/avis", {"note": 5, "commentaire": "Fred"}),
    ],
    ids=["creer-objet", "remplacer-objet", "modifier-objet", "supprimer-objet", "reserver", "avis"],
)
def test_chaque_route_d_ecriture_refuse_un_compte_supprime_pendant_la_requete(
    engine: Engine, ids: Ids, monkeypatch: pytest.MonkeyPatch,
    qui: str, methode: str, chemin: str, corps: dict[str, Any] | None,
) -> None:
    """Le compte est supprimé juste après la vérification du jeton, par une autre session."""
    user_id = getattr(ids, qui)
    with Session(engine) as session:
        session.get(Reservation, ids.demande).statut = "terminee"  # pour pouvoir laisser un avis
        session.commit()
    monkeypatch.setattr("app.api.deps.SessionLocal", lambda: Session(engine))
    lire = UserRepository.get

    def lire_puis_supprimer(self: UserRepository, demande: int) -> User | None:
        user = lire(self, demande)
        with Session(engine) as autre:
            marquer_supprime(autre, autre.get(User, user_id))
            autre.commit()
        return user

    monkeypatch.setattr(UserRepository, "get", lire_puis_supprimer)
    if chemin == "/reservations":
        corps = {**corps, "item_id": ids.item}

    with TestClient(app) as client:
        response = client.request(
            methode, chemin.format(item=ids.item, demande=ids.demande), json=corps,
            headers={"Authorization": f"Bearer {create_access_token(user_id, 0)}"},
        )

    assert response.status_code == 401
    with Session(engine) as session:
        assert [i.description for i in session.query(Item).filter_by(owner_id=ids.preteur)] == [None]
        (reservation,) = session.query(Reservation).filter_by(item_id=ids.item)
        assert reservation.avis is None


@pytest.mark.parametrize(
    "changer",
    [
        lambda service, user: service.changer_nom(user, nom="Emma"),
        lambda service, user: service.changer_etablissement(user, establishment="ESIEE"),
    ],
    ids=["nom", "etablissement"],
)
def test_changer_son_nom_ou_son_etablissement_apres_suppression_est_refuse(
    engine: Engine, ids: Ids, changer: Callable
) -> None:
    with Session(engine) as lente, Session(engine) as rapide:
        lu_avant = lente.get(User, ids.preteur)
        marquer_supprime(rapide, rapide.get(User, ids.preteur))
        rapide.commit()

        with pytest.raises(CompteSupprime):
            changer(CompteService(UserRepository(lente)), lu_avant)

    with Session(engine) as session:
        user = session.get(User, ids.preteur)
        assert (user.display_name, user.establishment) == ("Utilisateur supprimé", None)


# --- supprimer un objet (US-05) ---------------------------------------------------------------


def test_supprimer_un_objet_attend_l_acceptation_en_cours(engine: Engine, ids: Ids) -> None:
    with Session(engine) as acceptation, Session(engine) as autre:
        reservations(acceptation).accepter(ids.demande, current_user_id=ids.preteur)

        def supprimer() -> None:
            items(autre).supprimer(ids.item, current_user_id=ids.preteur)

        verifier_l_attente(autre, supprimer)
        acceptation.commit()

        with pytest.raises(ConflitMetier):
            supprimer()


def test_aucune_demande_n_arrive_pendant_la_suppression_d_un_objet(
    engine: Engine, ids: Ids, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Entre la vérification des réservations et l'effacement, une demande doit attendre. Sinon
    elle pourrait être envoyée et acceptée, puis effacée avec l'objet."""
    verifier = ReservationRepository.list_ouvertes_de_l_item_for_update
    demandes_bloquees = []

    def verifier_puis_demander(self: ReservationRepository, item_id: int) -> list[Reservation]:
        ouvertes = verifier(self, item_id)
        with Session(engine) as demande:
            verifier_l_attente(demande, lambda: reserver(demande, ids))
        demandes_bloquees.append(True)
        return ouvertes

    monkeypatch.setattr(
        ReservationRepository, "list_ouvertes_de_l_item_for_update", verifier_puis_demander
    )

    with Session(engine) as autre:
        items(autre).supprimer(ids.item, current_user_id=ids.preteur)
        autre.commit()

    assert demandes_bloquees == [True]


def test_accepter_une_demande_dont_l_objet_vient_d_etre_supprime(engine: Engine, ids: Ids) -> None:
    with Session(engine) as acceptation, Session(engine) as autre:
        lue_avant = acceptation.get(Reservation, ids.demande)
        assert lue_avant.statut == "en_attente"
        items(autre).supprimer(ids.item, current_user_id=ids.preteur)
        autre.commit()

        with pytest.raises(RessourceIntrouvable):
            reservations(acceptation).accepter(ids.demande, current_user_id=ids.preteur)


# --- supprimer son compte ---------------------------------------------------------------------


def supprimer_compte(session: Session, user_id: int) -> None:
    suppression(session).supprimer(
        session.get(User, user_id), mot_de_passe=MOT_DE_PASSE, aujourdhui=date(2026, 9, 3)
    )


def statuts(engine: Engine, ids: Ids) -> list[str]:
    with Session(engine) as session:
        return [r.statut for r in session.query(Reservation).filter_by(item_id=ids.item)]


def test_la_suppression_attend_une_acceptation_en_cours_puis_est_refusee(
    engine: Engine, ids: Ids
) -> None:
    with Session(engine) as acceptation, Session(engine) as depart:
        reservations(acceptation).accepter(ids.demande, current_user_id=ids.preteur)

        verifier_l_attente(depart, lambda: supprimer_compte(depart, ids.preteur))
        acceptation.commit()

        with pytest.raises(SuppressionBloquee) as refus:
            supprimer_compte(depart, ids.preteur)

    assert [(r.id, r.statut) for r in refus.value.reservations] == [(ids.demande, "a_payer")]


def test_la_suppression_attend_une_demande_en_cours_puis_la_refuse(
    engine: Engine, ids: Ids
) -> None:
    with Session(engine) as demande, Session(engine) as depart:
        reserver(demande, ids)

        verifier_l_attente(depart, lambda: supprimer_compte(depart, ids.preteur))
        demande.commit()
        supprimer_compte(depart, ids.preteur)
        depart.commit()

    assert statuts(engine, ids) == ["refusee", "refusee"]


def test_la_suppression_de_l_emprunteur_attend_sa_demande_en_cours_puis_l_annule(
    engine: Engine, ids: Ids
) -> None:
    with Session(engine) as demande, Session(engine) as depart:
        get_current_user_ecriture(demande.get(User, ids.emprunteur), demande)
        reserver(demande, ids)

        verifier_l_attente(depart, lambda: supprimer_compte(depart, ids.emprunteur))
        demande.commit()
        supprimer_compte(depart, ids.emprunteur)
        depart.commit()

    assert statuts(engine, ids) == ["annulee", "annulee"]


def test_accepter_apres_la_suppression_est_refuse(engine: Engine, ids: Ids) -> None:
    with Session(engine) as acceptation, Session(engine) as depart:
        lue_avant = acceptation.get(Reservation, ids.demande)
        assert lue_avant.statut == "en_attente"
        supprimer_compte(depart, ids.preteur)
        depart.commit()

        with pytest.raises(ConflitMetier):
            reservations(acceptation).accepter(ids.demande, current_user_id=ids.preteur)

    assert statuts(engine, ids) == ["refusee"]


def test_la_suppression_attend_un_paiement_en_cours_puis_est_refusee(
    engine: Engine, ids: Ids
) -> None:
    with Session(engine) as paiement, Session(engine) as depart:
        reservations(paiement).accepter(ids.demande, current_user_id=ids.preteur)
        paiement.commit()
        # Ce que fait le webhook Stripe : verrouiller la réservation, puis la rendre active.
        ReservationRepository(paiement).get_for_update(ids.demande).statut = "active"
        paiement.flush()

        verifier_l_attente(depart, lambda: supprimer_compte(depart, ids.emprunteur))
        paiement.commit()

        with pytest.raises(SuppressionBloquee) as refus:
            supprimer_compte(depart, ids.emprunteur)

    assert [r.statut for r in refus.value.reservations] == ["a_venir"]


def test_deux_suppressions_simultanees_du_meme_compte(engine: Engine, ids: Ids) -> None:
    with Session(engine) as premiere, Session(engine) as seconde:
        lu_avant = seconde.get(User, ids.preteur)
        assert lu_avant.supprime is False
        supprimer_compte(premiere, ids.preteur)
        premiere.commit()

        with pytest.raises(CompteSupprime):
            supprimer_compte(seconde, ids.preteur)


def test_la_liste_de_ce_qui_bloque_est_lisible_apres_le_rollback(
    engine: Engine, ids: Ids, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Avec le vrai get_db : le refus annule la transaction avant la construction de la réponse."""
    with Session(engine) as session:
        session.get(Reservation, ids.demande).statut = "a_payer"
        session.commit()
    monkeypatch.setattr("app.api.deps.SessionLocal", lambda: Session(engine))
    assert get_db not in app.dependency_overrides

    with TestClient(app) as client:
        response = client.request(
            "DELETE", "/auth/me",
            headers={"Authorization": f"Bearer {create_access_token(ids.preteur, 0)}"},
            json={"current_password": MOT_DE_PASSE, "confirmation": True},
        )

    assert response.status_code == 409
    (bloquante,) = response.json()["reservations"]
    assert bloquante["item"] == {"id": ids.item, "titre": "Tente"}
