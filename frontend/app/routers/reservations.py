from datetime import date
from typing import Annotated

from fastapi import APIRouter, Form, Request
from fastapi.responses import RedirectResponse, Response

from app.api_client import ApiError, api_client
from app.auth import Token
from app.routers.items import render_detail

router = APIRouter()


@router.post("/items/{item_id}/reservations")
def reserver(
    request: Request,
    item_id: int,
    token: Token,
    date_debut: Annotated[date, Form()],
    date_fin: Annotated[date, Form()],
) -> Response:
    try:
        api_client.create_reservation(token, item_id, date_debut, date_fin)
    except ApiError as exc:
        # 409 (créneau pris, objet indisponible) et 422 (dates invalides) :
        # message sur le formulaire. Le reste part au gestionnaire global.
        if exc.status_code not in (409, 422):
            raise  # 404, 503... : le gestionnaire global s'en charge
        return render_detail(
            request,
            item_id,
            status_code=exc.status_code,
            erreurs=exc.messages(),
            saisie={"date_debut": date_debut, "date_fin": date_fin},
        )
    return RedirectResponse(f"/items/{item_id}?reservation=ok", status_code=303)


@router.post("/reservations/{reservation_id}")
def changer_statut(
    reservation_id: int,
    token: Token,
    item_id: Annotated[int, Form()],
    statut: Annotated[str, Form()],
) -> Response:
    # Un formulaire HTML ne sait envoyer que GET ou POST : le frontend reçoit
    # un POST et appelle PATCH sur l'API. Il transmet le statut sans le juger :
    # c'est le backend qui décide si le changement est permis.
    try:
        api_client.change_reservation_statut(token, reservation_id, statut)
    except ApiError as exc:
        if exc.status_code != 409:
            raise  # 401, 403, 404... : le gestionnaire global s'en charge
        if statut in ("active", "refusee"):
            return RedirectResponse(f"/items/{item_id}?demande=impossible", status_code=303)
        if statut == "terminee":
            return RedirectResponse(f"/items/{item_id}?cloture=impossible", status_code=303)
        return RedirectResponse(f"/items/{item_id}?annulation=deja", status_code=303)
    if statut == "active":
        return RedirectResponse(f"/items/{item_id}?demande=acceptee", status_code=303)
    if statut == "refusee":
        return RedirectResponse(f"/items/{item_id}?demande=refusee", status_code=303)
    if statut == "terminee":
        return RedirectResponse(f"/items/{item_id}?cloture=ok", status_code=303)
    return RedirectResponse(f"/items/{item_id}?annulation=ok", status_code=303)


@router.post("/items/{item_id}/reservations/{reservation_id}/payer")
def payer_reservation(
    item_id: int,
    reservation_id: int,
    token: Token,
) -> Response:
    try:
        checkout = api_client.create_payment_checkout(token, reservation_id)
    except ApiError as exc:
        if exc.status_code == 409:
            return RedirectResponse(
                f"/items/{item_id}?paiement=impossible", status_code=303
            )
        raise
    return RedirectResponse(checkout["checkout_url"], status_code=303)


@router.post("/reservations/{reservation_id}/avis")
def laisser_avis(
    request: Request,
    reservation_id: int,
    token: Token,
    item_id: Annotated[int, Form()],
    note: Annotated[str, Form()] = "",
    commentaire: Annotated[str, Form()] = "",
) -> Response:
    # Le navigateur envoie du texte : on le convertit en entier quand c'est possible,
    # sinon on le transmet tel quel et c'est le backend qui le refuse (422).
    try:
        note_envoyee: int | str = int(note)
    except ValueError:
        note_envoyee = note
    try:
        api_client.create_avis(token, reservation_id, note_envoyee, commentaire or None)
    except ApiError as exc:
        # 409 (prêt non terminé, avis déjà laissé) et 422 (note invalide) : sur la page
        if exc.status_code not in (409, 422):
            raise
        return render_detail(
            request,
            item_id,
            status_code=exc.status_code,
            erreurs_avis=exc.messages(),
            saisie_avis={"reservation_id": reservation_id, "note": note, "commentaire": commentaire},
        )
    return RedirectResponse(f"/items/{item_id}?avis=ok", status_code=303)
