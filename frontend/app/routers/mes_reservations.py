from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse

from app.api_client import ApiError, api_client
from app.auth import Token
from app.templating import templates

# Pages en lecture seule : annuler, clôturer et laisser un avis se font sur la page de l'objet.
# Sans jeton, le backend répond 401 et le gestionnaire global renvoie vers la connexion.
router = APIRouter(prefix="/mes-reservations")


@router.get("", response_class=HTMLResponse)
def mes_reservations_page(request: Request, token: Token) -> HTMLResponse:
    # Cette page n'appelle pas l'API : sans cookie, c'est elle qui demande la connexion.
    # Un cookie invalide ne donne accès qu'à deux liens, et chacun mène à la connexion.
    if token is None:
        raise ApiError(401, "Connexion requise")
    return templates.TemplateResponse(request, "mes_reservations/index.html")


@router.get("/prets", response_class=HTMLResponse)
def mes_prets_page(request: Request, token: Token) -> HTMLResponse:
    return templates.TemplateResponse(
        request, "mes_reservations/prets.html", {"groupes": api_client.list_prets(token)}
    )


@router.get("/emprunts", response_class=HTMLResponse)
def mes_emprunts_page(request: Request, token: Token) -> HTMLResponse:
    return templates.TemplateResponse(
        request, "mes_reservations/emprunts.html", {"emprunts": api_client.list_emprunts(token)}
    )
