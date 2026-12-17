from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from app.api_client import ApiError
from app.routers import items, reservations
from app.templating import BASE_DIR, templates

app = FastAPI(title="GearShare — frontend")
app.mount("/static", StaticFiles(directory=BASE_DIR / "static"), name="static")
app.include_router(items.router)
app.include_router(reservations.router)


@app.get("/")
def accueil() -> RedirectResponse:
    return RedirectResponse("/items", status_code=303)


@app.exception_handler(ApiError)
def api_error_page(request: Request, exc: ApiError) -> HTMLResponse:
    messages = {
        403: "Vous n'avez pas le droit de faire cette action.",
        404: "Cette page n'existe pas ou plus.",
        503: "Le service est momentanément indisponible. Réessayez dans un instant.",
    }
    message = messages.get(exc.status_code, "Une erreur est survenue.")
    # Une erreur 5xx du backend s'affiche comme « indisponible », sans détail technique
    status_code = exc.status_code if exc.status_code < 500 else 503
    if status_code == 503:
        message = messages[503]
    return templates.TemplateResponse(
        request, "erreur.html", {"message": message}, status_code=status_code
    )
