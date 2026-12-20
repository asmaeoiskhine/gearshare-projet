from pathlib import Path

from fastapi.templating import Jinja2Templates

BASE_DIR = Path(__file__).parent

templates = Jinja2Templates(directory=BASE_DIR / "templates")

# Le backend renvoie un code, la page affiche un libellé.
templates.env.globals["LIBELLES_STATUT"] = {
    "en_attente": "En attente",
    "a_payer": "Paiement requis",
    "a_venir": "À venir",
    "en_cours": "En cours",
    "a_cloturer": "À clôturer",
    "refusee": "Refusée",
    "annulee": "Annulée",
    "terminee": "Terminée",
}

# Ce qu'il faut faire avant de pouvoir supprimer son compte, selon l'état de la réservation
# et le rôle de l'utilisateur.
ANNULER_D_ABORD = "Annulez d'abord cette réservation. L'annulation ne rembourse pas."
templates.env.globals["CONSIGNES_SUPPRESSION"] = {
    "a_cloturer": {
        "preteur": "Clôturez d'abord ce prêt.",
        "emprunteur": "Le prêteur doit d'abord clôturer ce prêt.",
    },
    "a_venir": {"preteur": ANNULER_D_ABORD, "emprunteur": ANNULER_D_ABORD},
    "en_cours": {
        "preteur": "Clôturez ce prêt quand l'objet est revenu.",
        "emprunteur": "Rendez l'objet ; le prêteur devra ensuite clôturer ce prêt.",
    },
    "a_payer": {
        "preteur": "L'emprunteur doit d'abord payer. "
        "Cette réservation ne peut pas être annulée pour le moment.",
        "emprunteur": "Vous devez d'abord payer. "
        "Cette réservation ne peut pas être annulée pour le moment.",
    },
}
