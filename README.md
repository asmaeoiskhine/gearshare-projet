# GearShare

Plateforme de prêt de matériel entre étudiants : on publie un objet, les autres demandent à
l'emprunter, le propriétaire accepte, l'emprunteur paie, puis laisse un avis.

Projet du cours « Fullstack data application » (ESIEE, E5), par Asmae Oiskhine et Assia Loubane.

## Stack

- **Backend** : Python 3.12, FastAPI, SQLAlchemy 2.0, Alembic, PostgreSQL 17, authentification JWT
- **Frontend** : FastAPI + Jinja2, qui parle au backend uniquement par l'API REST
- **Docker Compose** : `db`, `migrate` (applique les migrations puis s'arrête), `seed` (crée les
  données de démo puis s'arrête), `backend`, `frontend`
- **Tests** : pytest, côté backend et côté frontend

## Démarrer

```bash
git clone https://github.com/asmaeoiskhine/gearshare-projet.git
cd gearshare-projet
cp .env.example .env          # facultatif en local : remplacer JWT_SECRET par le résultat de openssl rand -hex 32
docker compose up --build
```

- Site : http://localhost:8080
- Documentation de l'API : http://localhost:8000/docs

Pour arrêter sans perdre les données : `docker compose down` (sans `-v`).

### Données de démo

Au démarrage, des données de démo sont créées automatiquement, après les migrations : trois
comptes, des annonces, des réservations et un avis. Rien n'est créé en double si on relance.

Pour se connecter, utiliser l'un de ces comptes, avec le mot de passe indiqué par
`DEMO_PASSWORD` dans le fichier `.env` :

- `alice.demo@example.com` (Alice Démo)
- `bastien.demo@example.com` (Bastien Démo)
- `camille.demo@example.com` (Camille Démo)

Ce mot de passe ne protège que ces comptes fictifs, sur votre machine.

Si votre `.env` date d'avant les données de démo, ajoutez-y `DEMO_PASSWORD` (voir
`.env.example`, au moins 12 caractères), puis relancez le seed : `docker compose run --rm seed`.

### Paiement Stripe (facultatif, mode test)

Sans clés Stripe, tout marche sauf le paiement. Pour le tester :

1. créer des clés **de test** dans le tableau de bord Stripe et les mettre dans `.env`
   (`STRIPE_SECRET_KEY`, puis `STRIPE_WEBHOOK_SECRET` donné par la commande suivante) ;
2. `stripe listen --forward-to localhost:8000/paiements/stripe/webhook` ;
3. payer avec la carte de test `4242 4242 4242 4242`.

Les clés restent dans `.env`, qui n'est jamais commité.

## Lancer les tests

```bash
docker compose run --rm backend pytest
docker compose run --rm --no-deps frontend pytest
```

## Fonctionnalités

**Socle (TP 1 à 6)** : objets, réservations, inscription et connexion, droits du propriétaire,
avis après un prêt.

**Ajoutées pendant le projet** (fiche et plan dans `docs/features/<nom>/`) :

| Feature | Dossier |
|---|---|
| Modifier son mot de passe, son email et son nom | `mon-compte` |
| Mes prêts et mes emprunts, réservations privées, avis publics | `mes-reservations` |
| Demandes de réservation (accepter, refuser) | `demandes-reservation` |
| Paiement par carte avec Stripe (mode test) | `paiement-stripe` |
| Historique des réservations | `historique-reservations` |
| Profil public | `profil-public` |
| Supprimer son compte | `supprimer-compte` |
| Rechercher et trier les annonces, avec des pages | `recherche-tri` |

## Organisation du code

- `backend/app/routers/` : HTTP ⇄ service ; `services/` : règles métier ; `repositories/` : requêtes
- `backend/alembic/versions/` : migrations ; `backend/tests/` : tests
- `frontend/app/api_client.py` : le seul fichier qui appelle le backend
- `docs/features/` : une fiche et un plan par feature ; `docs/templates/` : les modèles

## Travail avec un agent

- Agents : **Claude Code** et **GitHub Copilot**.
- Instructions du projet : `AGENTS.md`.
- Skill `fiche-feature` et agents `planificateur` et `relecteur`, dans `.claude/` et `.github/`.
- Démarche par feature : fiche → plan validé → un commit par étape, tests au vert → relecture →
  recette → pull request relue par l'autre → fusion.
- Ce que l'agent a fait, ses erreurs et nos corrections : `docs/traces.md`.
