# Plan d'implémentation — Historique des réservations

**Fiche** : [fiche.md](fiche.md)
**Statut** : livré

## 1. Rappel du périmètre

- User story couverte : US-01.
- L'historique regroupe les réservations terminées, annulées et refusées, en tant que prêteur comme emprunteur.
- Hors plan : réservations encore actives ou à clôturer, filtres, pagination, export et conservation après suppression d'un objet.

## 2. Décisions retenues

- Route frontend `GET /mes-reservations/historique`, accessible uniquement aux utilisateurs connectés.
- Réutiliser `GET /reservations/prets` et `GET /reservations/emprunts` : ces contrats fournissent déjà les informations et respectent l'autorisation par utilisateur.
- Filtrer dans le frontend les statuts terminaux `terminee`, `annulee` et `refusee`. `a_cloturer` reste une action à traiter et ne fait donc pas partie de l'historique.
- Aucun changement de schéma, migration ou règle métier.

## 3. Étapes

### Étape 1 — Documenter la feature

- **Objectif** : fixer le périmètre, les critères d'acceptation et les décisions.
- **Fichiers touchés** : `docs/features/historique-reservations/fiche.md`, `plan.md`.
- **Changements** : décrire l'historique en lecture seule et les statuts inclus.
- **Tests à écrire** : aucun.
- **Critères d'acceptation couverts** : cadrage de US-01.
- **Vérification** : relire les deux documents et vérifier leur cohérence avec les contrats existants.

### Étape 2 — Ajouter la page d'historique

- **Objectif** : donner accès à un historique unique réunissant prêts et emprunts terminés, refusés ou annulés.
- **Fichiers touchés** :
  - `frontend/app/routers/mes_reservations.py`
  - `frontend/app/templates/mes_reservations/index.html`
  - `frontend/app/templates/mes_reservations/historique.html`
  - `frontend/tests/test_mes_reservations.py`
- **Changements** :
  - Charger les deux listes existantes avec le jeton de l'utilisateur, puis ne garder que les statuts terminaux.
  - Présenter pour chaque entrée le rôle, l'objet, les dates et le statut ; permettre de retrouver la page de l'objet.
  - Ajouter un lien depuis l'accueil « Mes réservations » et un état vide explicite.
- **Tests à écrire** :
  - `test_ac_01_1_l_historique_reunit_prets_et_emprunts_terminaux`
  - `test_ac_01_2_aucune_reservation_active_dans_l_historique`
  - `test_ac_01_3_aucun_historique_affiche_un_message`
  - `test_ac_01_3_la_connexion_ramene_a_la_page_demandee` (paramétré sur la nouvelle route)
- **Critères d'acceptation couverts** : AC-01.1 à AC-01.5.
- **Vérification** :

  ```bash
  docker compose run --rm --no-deps frontend pytest tests/test_mes_reservations.py
  ```

## 4. Traçabilité critères → tests

| Critère | Test | Étape |
|---|---|---|
| AC-01.1 | `test_ac_01_1_l_historique_reunit_prets_et_emprunts_terminaux` | 2 |
| AC-01.2 | `test_ac_01_2_aucune_reservation_active_dans_l_historique` | 2 |
| AC-01.3 | `test_ac_01_3_aucun_historique_affiche_un_message` | 2 |
| AC-01.4 | `test_ac_01_3_la_connexion_ramene_a_la_page_demandee` | 2 |
| AC-01.5 | `test_ac_01_1_l_historique_reunit_prets_et_emprunts_terminaux` | 2 |

## 5. Migration et retour arrière

- Aucune migration : les données et contrats d'API existants suffisent.
- Le retour arrière consiste à retirer la route, le lien et le template ; aucune donnée n'est supprimée.

## 6. Recette manuelle

1. Connecté, ouvrir « Mes réservations », puis « Historique ».
2. Vérifier qu'un prêt terminé, annulé ou refusé apparaît avec ses dates et son statut, dans chacun des deux rôles.
3. Vérifier qu'une réservation en attente, à payer, à venir, en cours ou à clôturer n'apparaît pas.
4. Ouvrir un objet depuis l'historique, puis vérifier l'état vide sans réservation archivée.
5. Se déconnecter et vérifier que l'accès à la page demande une connexion.
