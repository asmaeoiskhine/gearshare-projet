from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.core.exceptions import (
    AccesRefuse,
    CompteSupprime,
    ConflitMetier,
    DomainError,
    EmailDejaUtilise,
    PaiementIndisponible,
    RessourceIntrouvable,
    SuppressionBloquee,
    WebhookInvalide,
)
from app.routers import auth, avis, items, payments, profils, reservations
from app.schemas.reservation import SuppressionRefusee

app = FastAPI(title="GearShare API", version="0.3.0")
app.include_router(auth.router)
app.include_router(items.router)
app.include_router(reservations.router)
app.include_router(payments.checkout_router)
app.include_router(payments.webhook_router)
app.include_router(avis.router)
app.include_router(profils.router)

# Un seul endroit fait la correspondance exception métier -> code HTTP.
STATUS_PAR_EXCEPTION: dict[type[DomainError], int] = {
    RessourceIntrouvable: 404,
    ConflitMetier: 409,
    EmailDejaUtilise: 409,
    SuppressionBloquee: 409,
    PaiementIndisponible: 503,
    WebhookInvalide: 400,
    AccesRefuse: 403,
    CompteSupprime: 401,
}


@app.exception_handler(DomainError)
def handle_domain_error(request: Request, exc: DomainError) -> JSONResponse:
    status = STATUS_PAR_EXCEPTION.get(type(exc), 400)
    headers = {"WWW-Authenticate": "Bearer"} if status == 401 else None
    return JSONResponse(status_code=status, content={"detail": exc.message}, headers=headers)


@app.exception_handler(SuppressionBloquee)
def handle_suppression_bloquee(request: Request, exc: SuppressionBloquee) -> JSONResponse:
    # La seule erreur métier qui porte plus qu'un message : la liste de ce qui bloque.
    corps = SuppressionRefusee.model_validate(
        {"detail": exc.message, "reservations": exc.reservations}
    )
    return JSONResponse(
        status_code=STATUS_PAR_EXCEPTION[SuppressionBloquee], content=corps.model_dump(mode="json")
    )


@app.exception_handler(RequestValidationError)
def handle_validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
    # Le format de FastAPI, sans "input" : il recopie la saisie, mots de passe compris.
    erreurs = [{k: v for k, v in erreur.items() if k != "input"} for erreur in exc.errors()]
    # jsonable_encoder : "ctx" peut contenir une exception, que JSON ne sait pas écrire.
    return JSONResponse(status_code=422, content={"detail": jsonable_encoder(erreurs)})


@app.get("/health", tags=["monitoring"])
def health() -> dict[str, str]:
    return {"status": "ok"}
