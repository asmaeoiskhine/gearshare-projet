# GearShare — instructions pour les agents

Plateforme de prêt de matériel entre étudiants. Ce fichier sert à Claude Code et à Copilot
(ne pas créer de `CLAUDE.md`). Skills et agents : `.claude/` pour Claude Code,
`.github/` pour Copilot. Les deux versions doivent dire la même chose.

## Stack

- Backend : Python 3.12, FastAPI, SQLAlchemy 2.0, Alembic, PostgreSQL 17, PyJWT
- Frontend : FastAPI + Jinja2, sans JavaScript, parle au backend uniquement par l'API REST
- Docker Compose : `db`, `migrate` (applique les migrations puis s'arrête), `seed` (crée les
  données de démo de `backend/scripts/seed_demo.py` puis s'arrête), `backend` (:8000),
  `frontend` (:8080)
- Tests : pytest. Backend : sur la base `gearshare_test`. Frontend : avec un faux backend

## Arborescence

- `backend/app/routers/` : traduit HTTP ⇄ service, rien d'autre
- `backend/app/services/` : toute la logique métier, lève les exceptions de `core/exceptions.py`
- `backend/app/repositories/` : les requêtes SQLAlchemy, jamais de `commit()`
- `backend/app/models/` : les tables ; `backend/app/schemas/` : le contrat de l'API (Pydantic)
- `backend/app/api/deps.py` : `get_db` (une transaction par requête), `CurrentUser`
- `backend/alembic/versions/` : les migrations ; `backend/tests/` : les tests
- `frontend/app/api_client.py` : le seul fichier qui appelle le backend
- `frontend/tests/` : les tests des pages (fixtures `faux_backend`, `visiteur`, `connecte`)
- `docs/features/<nom>/` : fiche et plan de chaque feature ; `docs/templates/` : les modèles

## Commandes

```bash
cp .env.example .env                       # puis mettre un vrai JWT_SECRET
docker compose up --build                  # tout démarrer
docker compose run --rm backend pytest     # tous les tests du backend
docker compose run --rm --no-deps frontend pytest          # tous les tests du frontend
docker compose run --rm backend pytest -k ac_02            # les tests d'un critère
docker compose run --rm backend alembic revision --autogenerate -m "message"
docker compose run --rm migrate            # appliquer les migrations
```

## Conventions

- Erreurs métier traduites en HTTP une seule fois (`STATUS_PAR_EXCEPTION` dans
  `backend/app/main.py`) : `RessourceIntrouvable` 404, `AccesRefuse` 403, `ConflitMetier` 409.
- Création 201, suppression 204, non connecté 401, données invalides 422 (Pydantic).
- Validation dans les schémas Pydantic, avec `extra="forbid"` sur les schémas d'entrée.
- Une règle qui peut l'être est aussi garantie par la base, avec une contrainte nommée.
- Pas de N+1 : `selectinload` sur les relations affichées dans une liste.
- Verrous : toujours dans l'ordre `users`, `items`, `reservations`, `payments`. Une route qui
  écrit pour l'utilisateur connecté prend `CurrentUserEcriture` (`api/deps.py`). Deux exceptions
  gardent `CurrentUser` : les routes `/auth/me`, dont le service verrouille déjà le compte, et
  `PATCH /reservations/{id}` et `POST /reservations/{id}/paiement`, protégées par le verrou de la
  réservation.
- Toute migration générée est relue avant d'être appliquée, avec un `downgrade()` qui marche.
- Un test par critère d'acceptation : `test_ac_<story>_<critère>_<description>`.
- Fixtures dans `tests/conftest.py` : `client` (anonyme), `client_alice`, `client_bob`,
  `client_carol`, `item_velo` (à Alice), `reservation_active` (Bob emprunte le vélo),
  `reservation_en_attente` (Bob demande le vélo), `pret_termine`, `aujourdhui` (date du jour fixée au 2026-09-03, pour les statuts affichés),
  `avant_le_pret` (2026-08-31 : Bob peut encore annuler).
- Une feature = une branche `feature/<nom>` et une pull request relue par l'autre.
- Une étape du plan = un commit, tests verts. Messages de commit courts et simples.

## Interdits

- Aucun secret dans le code ni dans un fichier commité (`.env` est ignoré par Git).
- Ne jamais modifier une migration déjà appliquée : en écrire une nouvelle.
- Ne jamais lire l'identité dans le corps d'une requête : elle vient du jeton (`CurrentUser`).
- Pas de `HTTPException` dans un service, pas de SQL dans un router, pas de f-string en SQL.
- Pas d'appel `httpx` hors de `frontend/app/api_client.py`, pas de `|safe` dans un template.
- Pas de nouvelle dépendance sans le justifier.
- Ne pas sortir du périmètre de la fiche feature.
