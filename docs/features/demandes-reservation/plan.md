# Plan d'implémentation — Demandes de réservation avec validation du prêteur

**Fiche** : [fiche.md](fiche.md)
**Statut** : livré

## 1. Rappel du périmètre

- User stories couvertes : US-01 (demander une réservation), US-02 (traiter une demande),
  US-03 (suivre ou retirer une demande).
- Hors plan : notifications, expiration automatique, modification des dates, calendrier de
  disponibilité et changement des règles d'annulation d'une réservation active.

## 2. Décisions retenues

Décisions proposées dans la fiche :

- Une demande est créée au statut `en_attente`; l'emprunteur et le prêteur voient son statut.
- Une demande `en_attente` bloque immédiatement son créneau, au même titre qu'une réservation
  `active`. Les intervalles restent semi-ouverts `[date_debut, date_fin)` : deux créneaux
  adjacents sont permis.
- Le propriétaire peut faire passer `en_attente` à `active` ou `refusee`. Seul l'emprunteur
  peut annuler une demande `en_attente`.
- Les statuts `annulee`, `refusee` et `terminee` ne peuvent pas être réouverts.
- La règle actuelle d'annulation d'une réservation `active` reste inchangée : emprunteur ou
  propriétaire. Seul le propriétaire peut la clôturer (`terminee`).
- Une réservation n'est consultable que par l'emprunteur et le propriétaire ; les autres
  utilisateurs connectés voient les dates et le statut, sans l'emprunteur. Le backend indique les
  actions permises et refuse les autres (modifié à l'intégration de
  [mes-reservations](../mes-reservations/integration.md)).

Décisions techniques proposées :

- Utiliser `PATCH /reservations/{id}` avec `statut: active` pour accepter, `refusee` pour
  refuser et `annulee` pour annuler. Aucune nouvelle route n'est nécessaire.
- Étendre la contrainte nommée `ck_reservations_statut` aux statuts `en_attente` et `refusee`;
  le défaut côté application et base devient `en_attente`. Le service continue de renseigner
  explicitement les statuts des transitions.
- Garantir les chevauchements en base par une contrainte PostgreSQL `EXCLUDE USING gist`
  nommée `ex_reservations_item_creneau`, sur l'égalité de `item_id` et le chevauchement de
  `daterange(date_debut, date_fin, '[)')`, limitée aux statuts `en_attente` et `active`.
  L'extension `btree_gist` est nécessaire pour l'opérateur GiST sur l'identifiant entier.
- Le service conserve une vérification préalable pour un message d'erreur utile, puis traduit
  uniquement une violation de `ex_reservations_item_creneau` en `ConflitMetier` (409). Les
  autres `IntegrityError` remontent sans être masquées.
- Une migration avant d'ajouter la contrainte vérifie qu'aucune donnée existante ne contient
  déjà deux réservations `active` qui se chevauchent. Elle ne modifie pas automatiquement ces
  réservations : il faut résoudre tout conflit avant la migration.
- Au `downgrade`, les lignes `en_attente` et `refusee` deviennent `annulee` avant le retour à
  l'ancienne contrainte. Aucune ligne n'est supprimée ; la distinction entre refus et attente
  n'est toutefois pas représentable par l'ancien schéma. L'extension `btree_gist` reste
  installée, car elle peut être partagée avec d'autres contraintes.

## 3. Étapes

### Étape 1 — Schéma et garantie contre les chevauchements

- **Objectif** : stocker les nouveaux statuts et faire refuser par PostgreSQL les créneaux
  qui se chevauchent, même si deux requêtes arrivent en même temps.
- **Fichiers touchés** :
  - `backend/app/models/reservation.py`
  - `backend/alembic/versions/<rev>_demandes_reservation.py` (nouvelle migration)
  - `backend/tests/conftest.py` (installer `btree_gist` avant `Base.metadata.create_all`)
  - `backend/tests/test_reservation_constraints.py` (nouveau)
- **Changements** :
  - Ajouter `en_attente` et `refusee` à `STATUTS` et à `ck_reservations_statut`.
  - Définir le défaut ORM et serveur à `en_attente`.
  - Déclarer la contrainte d'exclusion avec la plage `[date_debut, date_fin)` et le filtre
    `statut IN ('en_attente', 'active')`.
  - Dans la migration, créer `btree_gist` si nécessaire et vérifier les chevauchements actifs
    préexistants avant de créer la contrainte.
  - Écrire un `downgrade()` qui supprime la contrainte, convertit les deux nouveaux statuts en
    `annulee`, puis restaure l'ancien `CHECK` et le défaut `active`.
- **Tests à écrire** :
  - `test_la_base_refuse_deux_reservations_actives_qui_se_chevauchent` : violation nommée de
    la contrainte d'exclusion.
  - `test_la_base_refuse_une_demande_en_attente_qui_chevauche_un_creneau_actif`.
  - `test_deux_creneaux_adjacents_ne_se_chevauchent_pas`.
  - Vérifier les statuts permis/interdits et exécuter la migration aller-retour sur une base
    de test dédiée.
- **Critères couverts** : AC-01.5, AC-01.6 (garantie au niveau base).
- **Vérification** :

  ```bash
  docker compose run --rm backend pytest tests/test_reservation_constraints.py
  docker compose run --rm backend alembic upgrade head
  docker compose run --rm backend alembic downgrade -1
  docker compose run --rm backend alembic upgrade head
  ```

### Étape 2 — Cycle de vie métier et contrat de l'API

- **Objectif** : créer les demandes en attente et appliquer chaque transition selon l'identité
  authentifiée et l'état courant.
- **Fichiers touchés** :
  - `backend/app/repositories/reservation.py`
  - `backend/app/services/reservation.py`
  - `backend/app/schemas/reservation.py`
  - `backend/app/routers/reservations.py`
  - `backend/tests/test_reservations.py`
  - `backend/tests/test_feature_demandes_reservation.py` (nouveau)
  - `backend/tests/conftest.py` (fixture `reservation_en_attente`)
- **Changements** :
  - La création utilise explicitement le statut `en_attente`.
  - Inclure `en_attente` et `active` dans la recherche applicative de chevauchements.
  - Autoriser dans le schéma de mise à jour seulement `active`, `annulee`, `refusee` et
    `terminee`. Le service impose les transitions :
    `en_attente → active|refusee|annulee`, `active → annulee|terminee`.
  - Vérifier la ressource, les droits puis la transition, pour ne pas révéler l'état à un
    utilisateur sans autorisation.
  - Convertir une collision détectée lors du `flush()` en 409 uniquement si le nom de
    contrainte est `ex_reservations_item_creneau`; laisser remonter toute autre erreur SQL.
  - Préserver les règles existantes : annulation d'une réservation active par son emprunteur
    ou son propriétaire ; clôture d'une active par son propriétaire.
- **Tests à écrire** :
  - `test_ac_01_1_creer_une_demande_en_attente`.
  - `test_ac_01_2_un_anonyme_ne_peut_pas_demander`.
  - `test_ac_01_3_une_periode_invalide_est_refusee`.
  - `test_ac_01_4_un_utilisateur_ne_peut_pas_demander_son_propre_item`.
  - `test_ac_01_5_un_chevauchement_actif_ou_en_attente_est_refuse`.
  - `test_ac_01_6_une_collision_de_base_est_traduite_en_409` : simuler la course en faisant
    ignorer au contrôle applicatif le chevauchement déjà garanti par PostgreSQL.
  - Maintenir un test de non-régression pour l'annulation d'une réservation active.
- **Critères couverts** : AC-01.1 à AC-01.6.
- **Vérification** :

  ```bash
  docker compose run --rm backend pytest -k "ac_01 or annuler_une_reservation_active"
  docker compose run --rm backend pytest
  ```

### Étape 3 — Acceptation, refus et annulation d'une demande

- **Objectif** : permettre les transitions de l'emprunteur et du propriétaire, sans modifier
  l'état en cas de refus.
- **Fichiers touchés** :
  - `backend/app/services/reservation.py`
  - `backend/app/routers/reservations.py` (uniquement si le dispatch de statut doit évoluer)
  - `backend/tests/test_feature_demandes_reservation.py`
- **Tests à écrire** :
  - `test_ac_02_1_le_proprietaire_accepte_une_demande`.
  - `test_ac_02_2_le_proprietaire_refuse_une_demande_et_libere_le_creneau`.
  - `test_ac_02_3_un_non_proprietaire_ne_peut_pas_traiter_la_demande` (emprunteur et autre
    utilisateur).
  - `test_ac_02_4_traiter_une_demande_inexistante_renvoie_404`.
  - `test_ac_02_5_seule_une_demande_en_attente_peut_etre_traitee`.
  - `test_ac_02_6_un_anonyme_ne_peut_pas_traiter_une_demande`.
  - `test_ac_03_1_le_statut_de_la_demande_est_visible`.
  - `test_ac_03_2_l_emprunteur_annule_sa_demande_en_attente_et_libere_le_creneau`.
  - `test_ac_03_3_un_autre_emprunteur_ne_peut_pas_annuler_la_demande`.
  - `test_ac_03_4_une_demande_refusee_ou_annulee_ne_peut_pas_etre_retiree_a_nouveau`.
- **Critères couverts** : AC-02.1 à AC-02.6 et AC-03.1 à AC-03.4.
- **Vérification** :

  ```bash
  docker compose run --rm backend pytest -k "ac_02 or ac_03"
  docker compose run --rm backend pytest
  ```

### Étape 4 — Parcours frontend

- **Objectif** : rendre les demandes, leur statut et les actions accessibles depuis la page
  du matériel.
- **Fichiers touchés** :
  - `frontend/app/api_client.py` (types/documentation des statuts si nécessaire)
  - `frontend/app/routers/reservations.py`
  - `frontend/app/templates/items/detail.html`
- **Changements** :
  - Après l'envoi d'une demande, rediriger en 303 avec un message indiquant qu'elle attend la
    réponse du prêteur.
  - Afficher les statuts existants ; sur une demande en attente, afficher les formulaires
    accepter, refuser et annuler seulement si le backend indique que l'action est permise
    (`peut_accepter`, `peut_refuser`, `peut_annuler`).
  - Afficher les messages de succès et de conflit après une transition. Conserver les
    formulaires d'annulation active et de clôture d'un prêt.
  - Ne pas ajouter de logique métier, d'appel HTTP hors de `api_client.py`, de JavaScript ou
    de `|safe`.
- **Critères couverts** : parcours navigateur de AC-01.1, AC-02.1, AC-02.2, AC-03.1 et AC-03.2.
- **Vérification manuelle** : connecter deux comptes distincts, envoyer une demande, vérifier
  qu'elle est en attente, l'accepter/refuser comme prêteur, puis la retirer comme emprunteur ;
  vérifier les messages de refus d'accès avec le mauvais compte.

### Étape 5 — Recette de non-régression

- **Objectif** : vérifier que les transitions existantes, les autorisations et les avis restent
  opérationnels.
- **Vérification** :

  ```bash
  docker compose run --rm backend pytest
  docker compose run --rm backend alembic upgrade head
  ```

  Jouer aussi la recette manuelle complète de la section 6 après une migration depuis une base
  contenant des réservations existantes.

## 4. Traçabilité critères → tests

| Critère | Test | Étape |
|---|---|---|
| AC-01.1 | `test_ac_01_1_creer_une_demande_en_attente` | 2 |
| AC-01.2 | `test_ac_01_2_un_anonyme_ne_peut_pas_demander` | 2 |
| AC-01.3 | `test_ac_01_3_une_periode_invalide_est_refusee` | 2 |
| AC-01.4 | `test_ac_01_4_un_utilisateur_ne_peut_pas_demander_son_propre_item` | 2 |
| AC-01.5 | `test_ac_01_5_un_chevauchement_actif_ou_en_attente_est_refuse` + `test_la_base_refuse_une_demande_en_attente_qui_chevauche_un_creneau_actif` | 1, 2 |
| AC-01.6 | `test_la_base_refuse_deux_reservations_actives_qui_se_chevauchent` + `test_ac_01_6_une_collision_de_base_est_traduite_en_409` | 1, 2 |
| AC-02.1 | `test_ac_02_1_le_proprietaire_accepte_une_demande` | 3 |
| AC-02.2 | `test_ac_02_2_le_proprietaire_refuse_une_demande_et_libere_le_creneau` | 3 |
| AC-02.3 | `test_ac_02_3_un_non_proprietaire_ne_peut_pas_traiter_la_demande` | 3 |
| AC-02.4 | `test_ac_02_4_traiter_une_demande_inexistante_renvoie_404` | 3 |
| AC-02.5 | `test_ac_02_5_seule_une_demande_en_attente_peut_etre_traitee` | 3 |
| AC-02.6 | `test_ac_02_6_un_anonyme_ne_peut_pas_traiter_une_demande` | 3 |
| AC-03.1 | `test_ac_03_1_le_statut_de_la_demande_est_visible` | 3 |
| AC-03.2 | `test_ac_03_2_l_emprunteur_annule_sa_demande_en_attente_et_libere_le_creneau` | 3 |
| AC-03.3 | `test_ac_03_3_un_autre_emprunteur_ne_peut_pas_annuler_la_demande` | 3 |
| AC-03.4 | `test_ac_03_4_une_demande_refusee_ou_annulee_ne_peut_pas_etre_retiree_a_nouveau` | 3 |

## 5. Migration et retour arrière

- `upgrade()` étend la contrainte de statut, change le défaut et ajoute l'exclusion GiST après
  avoir vérifié l'absence de chevauchements actifs préexistants.
- La migration ne supprime ni ne réécrit les réservations existantes. Les lignes `active`,
  `annulee` et `terminee` gardent leur statut.
- `downgrade()` retire la contrainte d'exclusion, transforme `en_attente` et `refusee` en
  `annulee`, puis rétablit l'ancien `CHECK` et le défaut `active`. Les réservations restent
  présentes ; la distinction entre une demande refusée et annulée est perdue lors du retour
  arrière.
- L'extension `btree_gist` n'est pas supprimée au downgrade.

## 6. Recette manuelle

1. Se connecter avec Alice (propriétaire) et Bob (emprunteur).
2. En Bob, demander le vélo d'Alice sur un créneau libre : la page affiche « en attente ».
3. Envoyer une seconde demande qui chevauche le créneau, depuis Carol : elle est refusée.
4. En Carol, la page ne propose aucun bouton sur la demande de Bob. Dans
   `http://localhost:8000/docs`, avec son compte, tenter de l'accepter puis de la refuser : 403,
   statut inchangé.
5. En Alice, refuser la demande de Bob : le statut devient « refusée » et le créneau redevient
   disponible.
6. Refaire une demande depuis Bob, puis l'accepter depuis Alice : le statut devient
   « Paiement requis ». Après le paiement de Bob, la réservation est confirmée.
7. Envoyer une autre demande depuis Bob. En Carol, tenter de l'annuler dans `/docs` : 403. Puis la
   retirer en Bob avec « Retirer la demande ».
8. Rejouer l'annulation et la clôture d'une réservation active, puis vérifier qu'une réservation
   terminée ne bloque pas son créneau.
