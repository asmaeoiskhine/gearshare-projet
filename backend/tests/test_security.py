"""Tests du hachage : ni base, ni client HTTP."""
import time

from app.core.security import ITERATIONS, hash_password, verify_password


def test_deux_hachages_du_meme_mot_de_passe_sont_differents() -> None:
    # le sel est tiré au hasard à chaque fois
    assert hash_password("motdepasse-alice") != hash_password("motdepasse-alice")


def test_le_bon_mot_de_passe_est_accepte() -> None:
    stocke = hash_password("motdepasse-alice")

    assert verify_password("motdepasse-alice", stocke) is True


def test_un_mauvais_mot_de_passe_est_refuse() -> None:
    stocke = hash_password("motdepasse-alice")

    assert verify_password("motdepasse-bob", stocke) is False


def test_le_condensat_contient_algorithme_cout_sel_et_condensat() -> None:
    algorithme, cout, sel, condensat = hash_password("motdepasse-alice").split("$")

    assert (algorithme, int(cout)) == ("pbkdf2_sha256", ITERATIONS)
    assert len(bytes.fromhex(sel)) == 16
    assert len(bytes.fromhex(condensat)) == 32  # SHA-256


def test_le_mot_de_passe_n_apparait_pas_dans_le_condensat() -> None:
    assert "motdepasse-alice" not in hash_password("motdepasse-alice")


def test_un_condensat_malforme_est_refuse_sans_erreur() -> None:
    # c'est le cas de l'utilisateur de démo de la séance 4 (password_hash = 'x')
    for malforme in ["x", "", "pbkdf2_sha256$abc$00$00", "a$b$c", "md5$1$zz$zz"]:
        assert verify_password("nimportequoi", malforme) is False


def test_un_condensat_vide_est_refuse_sans_erreur() -> None:
    # c'est le cas d'un compte supprimé
    assert verify_password("nimportequoi", None) is False


def test_un_condensat_avec_un_autre_nombre_d_iterations_reste_verifiable() -> None:
    ancien = hash_password("motdepasse-alice", iterations=1_000)

    assert ancien.split("$")[1] == "1000"
    assert verify_password("motdepasse-alice", ancien) is True


def test_le_hachage_prend_un_temps_mesurable() -> None:
    # Le coût est l'objectif : lent pour un attaquant qui essaie des milliards de mots de passe.
    debut = time.perf_counter()
    hash_password("motdepasse-alice")
    duree = time.perf_counter() - debut

    assert duree > 0.01
