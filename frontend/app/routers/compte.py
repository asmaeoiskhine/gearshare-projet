from typing import Annotated, Any

from fastapi import APIRouter, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response

from app.api_client import ApiError, api_client
from app.auth import COOKIE_JETON, Token
from app.templating import templates

router = APIRouter()

# Refus à afficher dans la page : mot de passe actuel erroné, conflit, saisie invalide.
# Le reste (401, 503...) part au gestionnaire global.
REFUS = (403, 409, 422)


def render_compte(
    request: Request,
    token: str | None,
    *,
    status_code: int = 200,
    formulaire: str | None = None,
    erreurs: list[str] | None = None,
    saisie: dict[str, str] | None = None,
    reservations: list[dict[str, Any]] | None = None,
) -> HTMLResponse:
    """Affiche la page. `formulaire` dit au-dessus duquel afficher les erreurs.
    Aucun mot de passe saisi ne doit être passé au template."""
    return templates.TemplateResponse(
        request,
        "compte.html",
        {
            "compte": api_client.get_me(token),
            "formulaire": formulaire,
            "erreurs": erreurs,
            "saisie": saisie or {},
            "reservations": reservations or [],  # ce qui empêche de supprimer le compte
        },
        status_code=status_code,
    )


@router.get("/compte", response_class=HTMLResponse)
def compte_page(request: Request, token: Token) -> HTMLResponse:
    return render_compte(request, token)


@router.post("/compte/mot-de-passe")
def changer_mot_de_passe(
    request: Request,
    token: Token,
    current_password: Annotated[str, Form()] = "",
    new_password: Annotated[str, Form()] = "",
    new_password_confirmation: Annotated[str, Form()] = "",
) -> Response:
    try:
        api_client.change_password(
            token, current_password, new_password, new_password_confirmation
        )
    except ApiError as exc:
        if exc.status_code not in REFUS:
            raise
        return render_compte(
            request,
            token,
            status_code=exc.status_code,
            formulaire="mot-de-passe",
            erreurs=exc.messages(),
        )
    # Le backend a coupé toutes les sessions, celle-ci comprise : il faut se reconnecter.
    response = RedirectResponse("/connexion?mot_de_passe=ok", status_code=303)
    response.delete_cookie(COOKIE_JETON)
    return response


@router.post("/compte/email")
def changer_email(
    request: Request,
    token: Token,
    email: Annotated[str, Form()] = "",
    current_password: Annotated[str, Form()] = "",
) -> Response:
    try:
        api_client.change_email(token, email, current_password)
    except ApiError as exc:
        if exc.status_code not in REFUS:
            raise
        return render_compte(
            request,
            token,
            status_code=exc.status_code,
            formulaire="email",
            erreurs=exc.messages(),
            saisie={"email": email},  # jamais le mot de passe
        )
    return RedirectResponse("/compte?email=ok", status_code=303)


@router.post("/compte/nom")
def changer_nom(
    request: Request,
    token: Token,
    display_name: Annotated[str, Form()] = "",
) -> Response:
    try:
        api_client.change_display_name(token, display_name)
    except ApiError as exc:
        if exc.status_code not in REFUS:
            raise
        return render_compte(
            request,
            token,
            status_code=exc.status_code,
            formulaire="nom",
            erreurs=exc.messages(),
            saisie={"display_name": display_name},
        )
    return RedirectResponse("/compte?nom=ok", status_code=303)


@router.post("/compte/etablissement")
def changer_etablissement(
    request: Request,
    token: Token,
    establishment: Annotated[str, Form()] = "",
) -> Response:
    try:
        api_client.change_establishment(token, establishment.strip() or None)
    except ApiError as exc:
        if exc.status_code not in REFUS:
            raise
        return render_compte(
            request,
            token,
            status_code=exc.status_code,
            formulaire="etablissement",
            erreurs=exc.messages(),
            saisie={"establishment": establishment},
        )
    return RedirectResponse("/compte?etablissement=ok", status_code=303)


@router.post("/compte/suppression")
def supprimer_compte(
    request: Request,
    token: Token,
    current_password: Annotated[str, Form()] = "",
    # Une case non cochée n'envoie rien : c'est le backend qui refuse.
    confirmation: Annotated[bool, Form()] = False,
) -> Response:
    try:
        api_client.delete_account(token, current_password, confirmation)
    except ApiError as exc:
        if exc.status_code not in REFUS:
            raise
        return render_compte(
            request,
            token,
            status_code=exc.status_code,
            formulaire="suppression",
            erreurs=exc.messages(),
            reservations=exc.reservations,
        )
    response = RedirectResponse("/connexion?compte=supprime", status_code=303)
    response.delete_cookie(COOKIE_JETON)
    return response
