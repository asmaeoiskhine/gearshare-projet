# Plan d'implémentation — Supprimer mon compte

**Fiche** : [fiche.md](fiche.md)
**Statut** : validé

## 1. Rappel du périmètre

- User stories couvertes par ce plan : US-01 à US-06, livrées ensemble (50 critères).
- Hors plan : toute la section 5 de la fiche, notamment l'annulation des réservations « paiement requis », les remboursements, la restauration d'un compte, l'export, l'email de confirmation et l'effacement chez Stripe.
- La branche n'est fusionnée qu'une fois complète. Entre les étapes 8 et 10, l'API sait supprimer un compte, mais le site ne le propose pas encore.

## 2. Décisions retenues

### 2.1. Reprises de la fiche (section 7)

- On anonymise le compte : il devient « Utilisateur supprimé », immédiatement et sans retour.
- Les réservations « paiement requis », à venir, en cours et à clôturer bloquent la suppression.
- Les demandes en attente envoyées sont annulées, celles reçues sont refusées.
- Les objets sans aucune demande sont effacés. Les autres sont gardés sans description.
- Il faut le mot de passe et la case cochée. Un mot de passe erroné ne montre rien d'autre.
- Le compte supprimé se reconnaît à sa date de suppression, **jamais** à son nom.

### 2.2. Base : `NULL` ou valeur neutre ?

Le marqueur est `users.deleted_at` (`DateTime(timezone=True)`, `NULL` = compte actif).

| | `NULL` (**recommandé**) | Valeur neutre (`supprime-12@….invalid`, `!`) |
|---|---|---|
| Unicité (`uq_users_email`) | PostgreSQL accepte plusieurs `NULL` | Une adresse différente par compte à fabriquer |
| Ce que dit la base | Il n'y a plus d'email | Un faux email, qui ressemble à un vrai |
| Garantie par `CHECK` | Simple : vide si et seulement si supprimé | Il faut reconnaître un format de texte |
| Connexion | `get_by_email` ne trouve jamais `NULL` : même chemin qu'un compte inconnu | La fausse adresse existe, mais son condensat est refusé |
| `verify_password` | `None.split` lèverait `AttributeError`, donc une erreur 500 : à corriger | Renvoie déjà `False` |
| `UserRead` (`EmailStr`) | Échouerait sur `None`, mais un compte supprimé n'est jamais renvoyé (401 avant) | Même risque : `.invalid` est un domaine réservé |
| `downgrade()` | Doit remplir les `NULL` avant de remettre `NOT NULL` | Rien à faire sur ces colonnes |

**Choix : `NULL`**. Rien ne reste, et la base le garantit. Le coût est limité à `verify_password` et au `downgrade()`.

- `email` et `password_hash` deviennent facultatifs, et deux contraintes les protègent :
  - `ck_users_compte_actif_complet` : `deleted_at IS NOT NULL OR (email IS NOT NULL AND password_hash IS NOT NULL)`
  - `ck_users_compte_supprime_anonyme` : `deleted_at IS NULL OR (email IS NULL AND password_hash IS NULL AND establishment IS NULL)`
- `display_name` reste obligatoire et reçoit « Utilisateur supprimé ». Toutes les pages qui lisent ce nom marchent donc sans changement. Le texte n'est pas dans une contrainte : le modifier demanderait une migration.
- `UserRead` ne change pas.

### 2.3. Migration

- **Une seule tête aujourd'hui : `b4c7e9a1d2f3`**. La fusion `7d672a9bc297` réunit déjà `053ce71f8c32` et `c13d7ab2184e`, puis viennent `e82f0615a910` et `b4c7e9a1d2f3`.
- Donc `down_revision = "b4c7e9a1d2f3"`.
- L'autogénération d'Alembic ne voit pas les `CHECK` : les deux contraintes s'écrivent à la main.
- Aucune nouvelle table.

### 2.4. Reconnaître un objet retiré

**Choix : déduit du propriétaire**, sans colonne sur `items`. Un objet est retiré si `owner.deleted_at` n'est pas vide. Un marqueur propre répéterait la même information et pourrait la contredire.

- `User.supprime` et `Item.retire` sont des propriétés Python des modèles.
- `ItemRead` gagne `retire: bool`. `OwnerRead` ne change pas : `test_la_representation_du_proprietaire_ne_fuit_ni_email_ni_hash` fixe ses champs exacts.
- `list_all` fait une jointure sur le propriétaire et filtre `deleted_at IS NULL`, avec ou sans recherche. `selectinload(Item.owner)` reste : toujours 2 requêtes.
- `verifier_reservation` refuse un objet retiré (409, « Cet objet n'est plus proposé »). `peut_reserver` passe par la même règle.
- `disponible` n'est pas modifié à la suppression : ce n'est pas le critère.

### 2.5. API

| Cas de `DELETE /auth/me` | Code |
|---|---|
| Compte supprimé | 204 |
| Pas de jeton, jeton coupé, compte déjà supprimé | 401 |
| Mot de passe vide ou absent, case non cochée, champ inconnu (`user_id`…) | 422 |
| Mot de passe erroné | 403, « Le mot de passe actuel est incorrect » |
| Réservations bloquantes | 409, avec la liste |

- Le corps contient `current_password` et `confirmation`. Aucun identifiant n'apparaît dans l'URL ni dans le corps : viser un autre compte est impossible.
- Un corps dans un `DELETE` est inhabituel, mais FastAPI et `httpx.request` le permettent, et le frontend appelle le backend directement.
- Un mot de passe erroné n'est jamais un 401 : le gestionnaire de `frontend/app/main.py` efface le cookie sur tout 401.
- **Ordre** : 422, puis verrou du compte, puis mot de passe (403), puis réservations (409), puis écritures. Rien n'est modifié avant la dernière vérification.

**Forme du refus 409.** `detail` reste une chaîne et la liste est à côté :

```json
{"detail": "Des réservations empêchent la suppression de votre compte.",
 "reservations": [{"id": 12, "item": {"id": 7, "titre": "Vélo"}, "date_debut": "2026-09-01",
                   "date_fin": "2026-09-05", "statut": "a_cloturer", "role": "preteur"}]}
```

- Mettre la liste dans `detail` casserait `ApiError.messages()`, qui afficherait le dictionnaire brut, ou lirait la liste comme des erreurs 422.
- Backend : `SuppressionBloquee(ConflitMetier)` porte la liste. Elle a son propre gestionnaire dans `main.py`, qui utilise le schéma `SuppressionRefusee`.
- **Piège** : `STATUS_PAR_EXCEPTION` cherche avec `type(exc)`, sans tenir compte de l'héritage. Sans ligne dédiée, la sous-classe donnerait 400.
- Frontend : `ApiError` gagne `reservations`, une liste vide par défaut. `messages()` ne change pas.
- Le backend envoie `statut` et `role` (`preteur` ou `emprunteur`). Le frontend choisit la consigne dans `templating.py`, comme pour `LIBELLES_STATUT`.

**Compte supprimé pendant une requête.** La nouvelle exception `CompteSupprime` donne 401, avec le message « Identifiants invalides » et l'en-tête `WWW-Authenticate`. Un service ne lève pas de `HTTPException`.

### 2.6. Concurrence

**Ce qui existe** :

- `UserRepository.verrouiller` : `refresh(..., with_for_update=True)`, qui relit bien la ligne.
- `ReservationRepository.get_for_update`, utilisé **seulement** par le paiement et le webhook. Il n'a pas `populate_existing` : une réservation déjà en mémoire garderait son ancien statut.
- `accepter`, `refuser`, `annuler`, `terminer` et `creer` ne verrouillent **rien**. `changer_nom`, `changer_etablissement` et les écritures sur les objets non plus.

**Ordre unique des verrous : `users`, puis `items`, puis `reservations`, puis `payments`, par `id` croissant dans chaque table.**

| Action | Verrous, dans l'ordre |
|---|---|
| Supprimer son compte | son compte `FOR UPDATE`, ses objets `FOR UPDATE`, ses réservations ouvertes `FOR UPDATE` |
| Envoyer une demande | son compte `FOR SHARE`, l'objet `FOR SHARE` |
| Créer ou modifier un objet | son compte `FOR SHARE` |
| Laisser un avis | son compte `FOR SHARE` |
| Supprimer un objet | son compte `FOR SHARE`, l'objet `FOR UPDATE`, ses réservations ouvertes `FOR UPDATE` |
| Accepter, refuser, annuler, clôturer | la réservation `FOR UPDATE` |
| Payer, webhook Stripe (inchangé) | la réservation `FOR UPDATE`, puis le paiement |
| Changer son nom ou son établissement | son compte `FOR UPDATE` |

**Ce que cela donne** :

| Pendant la suppression du compte | L'autre action passe d'abord | La suppression passe d'abord |
|---|---|---|
| Nouvelle demande sur un de mes objets | La suppression attend l'objet, voit la demande et la refuse | La demande reçoit 409, ou 404 si l'objet est effacé |
| J'envoie une demande ailleurs | La suppression attend mon compte, puis annule la demande | 401 |
| Acceptation | La suppression attend, voit `a_payer` et est refusée | L'acceptation voit `refusee` ou `annulee` : 409 |
| Webhook Stripe | `a_payer` devient `active` : les deux bloquent | Impossible : `a_payer` bloque déjà |
| Je change mon nom ou un objet | La suppression attend, puis efface | 401, aucune donnée ne revient |

Pour un objet supprimé pendant une acceptation : si l'acceptation passe d'abord, la suppression est refusée (409). Sinon, l'acceptation reçoit 404.

**Pas d'interblocage** : personne ne remonte l'ordre. Une acceptation ne prend que sa réservation. Une demande lit le propriétaire **sans** le verrouiller. Deux suppressions croisées prennent leurs réservations communes dans le même ordre.

**Règles d'écriture** :

- Toute lecture verrouillée utilise `populate_existing=True`. Sinon, SQLAlchemy rend l'objet déjà en mémoire avec ses anciennes valeurs.
- L'objet d'une demande est lu avec `selectinload(Item.owner)`. Le propriétaire est donc relu après l'attente.
- `with_for_update(of=...)` limite le verrou à la table voulue.
- Les réservations sont lues dans une requête **séparée**, après les verrous sur les objets. En `READ COMMITTED`, elle voit ce qui vient d'être validé.
- `CurrentUserEcriture` (`api/deps.py`) prend le compte en `FOR SHARE` et le relit. Elle répond 401 s'il est supprimé ou si sa version a changé.
- Ne pas l'utiliser sur les routes qui prennent ensuite le compte en `FOR UPDATE` : deux requêtes simultanées se bloqueraient.

Tout se passe dans la transaction de `get_db`, sans `commit()` dans un repository. `creer_checkout` garde son verrou pendant l'appel à Stripe. Une suppression peut donc attendre, mais elle sera refusée de toute façon.

### 2.7. Autres décisions

- **Sessions** : `token_version + 1`, calculé par la base. `get_current_user` refuse aussi un compte dont `deleted_at` est rempli.
- **Service séparé** : `SuppressionCompteService` reçoit `CompteService` et réutilise sa vérification du mot de passe, rendue publique (`verifier_mot_de_passe`). Le constructeur de `CompteService` ne change pas : des tests l'appellent directement.
- **`anonymiser` n'utilise pas `update`** : `update` écrit `profile_updated_at`, et la métrique de « Mon compte » compterait la suppression comme une modification.
- **Annulation d'un prêt commencé (US-06)** : `verifier_annulation` reçoit `aujourdhui`. Ordre : le droit (403), le statut (409), puis la date (409) si l'emprunteur annule une réservation `active` avec `aujourdhui >= date_debut`. Message : « Ce prêt a commencé : seul le propriétaire du matériel peut maintenant l'annuler ou le clôturer ». C'est un 409, car l'emprunteur a le droit d'annuler avant cette date ; le site affiche déjà « Cette demande ou réservation ne peut plus être annulée. » pour ce code.
- **Objet effacé pendant que sa page était ouverte (AC-03.5)** : la page générale « Cette page n'existe pas ou plus. » reste inchangée.
- **Profil public** : 404, avec le même message que pour un identifiant inconnu.
- **Liens vers un profil** : le seul lien vers le profil d'un autre est dans `items/detail.html`. Les prêts, les emprunts, l'historique et la liste affichent un nom sans lien. Des tests le garantissent.
- **Journaux** : l'application n'écrit ni email ni nom. `SQL_ECHO=true` afficherait les paramètres SQL : à laisser à `false`, sa valeur par défaut, hors développement.
- **Aucun JavaScript et aucune nouvelle dépendance.**

### 2.8. Tests existants concernés

| Test | Effet |
|---|---|
| `test_autorisations.py` : `test_supprimer_l_item_d_un_autre_leve_acces_refuse` et `test_modifier_l_item_d_un_autre_leve_acces_refuse` | **À adapter** : `ItemService` reçoit aussi `ReservationRepository` (étape 5) |
| `test_autorisations.py` : `test_ecriture_sur_un_item` (`delete`), et `test_items.py` : suppression d'un objet | Restent verts : le vélo n'y a aucune réservation |
| `db.delete(user)` dans `test_auth.py` et `test_feature_mon_compte.py` | Restent verts : ces comptes n'ont ni objet ni réservation, et effacer une ligne reste possible en base |
| `test_avis_contraintes.py` : `db.delete(pret_termine)` | Reste vert : il ne passe pas par le service |
| `test_la_liste_avec_reputation_reste_a_deux_requetes_sql` | Doit rester à 2 requêtes malgré le filtre |
| `test_le_compte_est_verrouille_pendant_la_verification_du_mot_de_passe` | Remplace `app.services.compte.verify_password` : garder cet import dans `compte.py` |
| `test_ac_01_6_une_collision_de_base_est_traduite_en_409` | Remplace `find_chevauchements` : garder l'appel avec des arguments positionnels |
| `test_reservations.py` : `test_annuler_une_reservation_renvoie_200_et_statut_annulee`, `test_annuler_une_reservation_deja_annulee_renvoie_409` ; `test_autorisations.py` : `test_annuler_une_reservation` (emprunteur) ; `test_feature_demandes_reservation.py` : `test_annuler_une_reservation_active_conserve_la_regle_existante` ; `test_integration_demandes.py` : `test_l_action_annoncee_est_celle_que_l_api_accepte` (Bob, réservation active) | **À adapter** (étape 6) : Bob y annule un prêt de septembre ou d'octobre 2026, à la vraie date du jour. Fixer la date avant le 1er septembre |
| `test_reservation_service.py` : `test_une_reservation_annulee_ne_bloque_plus_le_creneau`, `test_annuler_deux_fois_leve_un_conflit` ; `test_autorisations.py` : `test_annuler_la_reservation_d_un_autre_leve_acces_refuse` | **À adapter** (étape 6) : `annuler` demande aussi `aujourdhui` |
| `test_feature_mes_reservations.py` : `test_ac_05_2_l_emprunteur_peut_seulement_annuler`, devenu `..._annuler_avant_le_debut` | **À modifier** (étape 6) : la règle change. « Annuler » avant le début, aucune action ensuite |

## 3. Étapes

Les tests backend vont dans `backend/tests/test_feature_supprimer_compte.py`. Ceux qui demandent deux vraies transactions vont dans `backend/tests/test_suppression_concurrence.py`. Les commandes ciblent le **fichier**, car d'autres features ont aussi des `test_ac_01_...`.

Les tests de concurrence suivent le modèle de `test_feature_mon_compte.py`, sans thread : une session lit, l'autre valide, la première continue. Pour prouver une attente, la seconde session utilise `SET LOCAL lock_timeout = '200ms'` et attend une `OperationalError`. Leurs données sont validées, donc : emails différents de ceux des fixtures, et nettoyage à la fin.

### Étape 1 — Prérequis : la date de suppression dans `users`

- **Objectif** : la base sait représenter un compte supprimé. Rien ne change pour l'utilisateur.
- **Fichiers touchés** :
  - `backend/app/models/user.py`
  - `backend/app/models/reservation.py` (commentaire de `borrower_id`, devenu faux)
  - `backend/app/core/security.py`
  - `backend/alembic/versions/<rev>_users_date_suppression.py` (nouveau)
  - `backend/tests/test_security.py`, `backend/tests/test_feature_supprimer_compte.py` (nouveau)
- **Changements** :
  - `deleted_at`, `email` et `password_hash` facultatifs, les deux `CheckConstraint` et la propriété `supprime` ;
  - `verify_password(plain, stored: str | None)` renvoie `False` pour `None` ;
  - `upgrade()` ajoute la colonne, retire les deux `NOT NULL`, puis crée les contraintes avec `op.f("ck_users_...")` ;
  - `downgrade()`, dans cet ordre :

    ```python
    op.drop_constraint(op.f("ck_users_compte_supprime_anonyme"), "users", type_="check")
    op.drop_constraint(op.f("ck_users_compte_actif_complet"), "users", type_="check")
    # Sans deleted_at, l'ancien code remettrait ces objets en ligne : au moins non réservables.
    op.execute("UPDATE items SET disponible = false WHERE owner_id IN "
               "(SELECT id FROM users WHERE deleted_at IS NOT NULL)")
    op.execute("UPDATE users SET email = 'supprime-' || id || '@compte-supprime.invalid', "
               "password_hash = '!' WHERE deleted_at IS NOT NULL")
    op.alter_column("users", "password_hash", existing_type=sa.Text(), nullable=False)
    op.alter_column("users", "email", existing_type=sa.String(length=255), nullable=False)
    op.drop_column("users", "deleted_at")
    ```

- **Tests à écrire** :
  - `test_un_nouveau_compte_est_actif`
  - `test_la_base_refuse_un_compte_actif_sans_email_ou_sans_mot_de_passe`
  - `test_la_base_refuse_un_compte_supprime_avec_des_donnees_personnelles` : email, condensat, établissement
  - `test_deux_comptes_supprimes_peuvent_coexister`
  - `test_un_condensat_vide_est_refuse_sans_erreur` (`test_security.py`)
- **Critères d'acceptation couverts** : aucun directement (prérequis de toutes les stories).
- **Vérification** :

  ```bash
  docker compose up -d db
  docker compose run --rm migrate alembic heads        # attendu avant : b4c7e9a1d2f3 seul
  docker compose run --rm backend alembic revision --autogenerate -m "users date suppression"
  # relire, ajouter les CHECK et le downgrade à la main, puis :
  docker compose run --rm migrate
  docker compose exec db psql -U gearshare -d gearshare -c "\d users"
  # le downgrade avec un compte déjà supprimé, qui a un objet :
  docker compose exec db psql -U gearshare -d gearshare -c "WITH u AS (INSERT INTO users (display_name, deleted_at) VALUES ('Essai downgrade', now()) RETURNING id) INSERT INTO items (owner_id, titre, tarif_jour) SELECT id, 'Essai downgrade', 1 FROM u"
  docker compose run --rm migrate alembic downgrade -1
  docker compose exec db psql -U gearshare -d gearshare -c "SELECT u.email, u.password_hash, i.disponible FROM users u JOIN items i ON i.owner_id = u.id WHERE u.display_name = 'Essai downgrade'"   # supprime-<id>@..., !, f
  docker compose exec db psql -U gearshare -d gearshare -c "DELETE FROM users WHERE display_name = 'Essai downgrade'"
  docker compose run --rm migrate
  docker compose run --rm backend pytest
  ```

### Étape 2 — Un compte supprimé n'a plus ni session ni profil

- **Objectif** : partout où un compte est lu, un compte supprimé est traité comme inexistant.
- **Fichiers touchés** :
  - `backend/app/api/deps.py`, `backend/app/services/profil.py`
  - `backend/tests/test_feature_supprimer_compte.py`
- **Changements** :
  - `get_current_user` refuse aussi `user.supprime`, avec le même 401 ;
  - `ProfilService.consulter` lève le même `RessourceIntrouvable` que pour un compte absent.
- **Tests à écrire** : l'aide `marquer_supprime(db, user)` pose l'état final en base.
  - `test_un_jeton_a_la_bonne_version_d_un_compte_supprime_est_refuse`
  - `test_ac_03_7_le_profil_d_un_compte_supprime_est_introuvable` : même code et même message qu'un identifiant inconnu
  - `test_un_utilisateur_nomme_utilisateur_supprime_reste_actif` : profil accessible et connexion possible
- **Critères d'acceptation couverts** : AC-03.7
- **Vérification** :

  ```bash
  docker compose run --rm backend pytest tests/test_feature_supprimer_compte.py tests/test_feature_profil_public.py tests/test_auth.py
  docker compose run --rm backend pytest
  ```

### Étape 3 — Les objets d'un compte supprimé sont retirés

- **Objectif** : un objet retiré quitte la liste, reste lisible et ne se réserve plus.
- **Fichiers touchés** :
  - `backend/app/models/item.py`, `backend/app/repositories/item.py`
  - `backend/app/schemas/item.py`, `backend/app/services/regles_reservation.py`
  - `backend/tests/test_feature_supprimer_compte.py`
- **Changements** :
  - `Item.retire`, `ItemRead.retire` et le filtre de `list_all` (section 2.4) ;
  - `verifier_reservation` : propriétaire, puis objet retiré, puis indisponible.
- **Tests à écrire** :
  - `test_ac_03_1_les_objets_d_un_preteur_parti_quittent_la_liste` : liste, recherche et filtre `disponible`, anonyme et connecté
  - `test_la_pagination_ne_compte_pas_les_objets_retires`
  - `test_ac_03_6_un_anonyme_ne_peut_pas_reserver_un_objet_retire` : 401, aucune réservation
  - `test_un_objet_retire_n_est_pas_reservable` : `peut_reserver` faux, et 409 sur `POST /reservations`
  - `test_l_objet_d_un_homonyme_d_utilisateur_supprime_reste_en_ligne`
- **Critères d'acceptation couverts** : AC-03.1, AC-03.6
- **Vérification** :

  ```bash
  docker compose run --rm backend pytest tests/test_feature_supprimer_compte.py -k "ac_03 or objet or pagination"
  docker compose run --rm backend pytest tests/test_feature_avis.py -k deux_requetes
  docker compose run --rm backend pytest
  ```

### Étape 4 — Prérequis : verrouiller ce que la suppression peut croiser

- **Objectif** : aucune action en cours ne s'appuie sur une lecture dépassée. Le comportement normal ne change pas.
- **Fichiers touchés** :
  - `backend/app/repositories/reservation.py`, `backend/app/repositories/item.py`, `backend/app/repositories/user.py`
  - `backend/app/services/reservation.py`, `backend/app/services/compte.py`
  - `backend/app/api/deps.py`, `backend/app/core/exceptions.py`, `backend/app/main.py`
  - `backend/app/routers/items.py`, `backend/app/routers/reservations.py`
  - `AGENTS.md` (une ligne sur `CurrentUserEcriture` et l'ordre des verrous)
  - `backend/tests/test_suppression_concurrence.py` (nouveau)
- **Changements** :
  - `get_for_update` ajoute `populate_existing=True`. `accepter`, `refuser`, `annuler` et `terminer` l'utilisent. `consulter` garde la lecture simple ;
  - `ItemRepository.get_for_share(item_id)`, utilisé par `ReservationService.creer` ;
  - `UserRepository.verrouiller(user, *, partage=False)`, et `CurrentUserEcriture` sur `POST /reservations` et sur `POST`, `PUT`, `PATCH`, `DELETE /items` ;
  - `CompteSupprime` : 401 ;
  - `CompteService` : toutes ses méthodes verrouillent le compte, puis lèvent `CompteSupprime` s'il est supprimé.
- **Tests à écrire** :
  - `test_accepter_relit_la_demande_apres_un_refus_concurrent` : `ConflitMetier`, la demande reste refusée
  - `test_reserver_relit_l_objet_et_son_proprietaire` : compte supprimé après la lecture, `ConflitMetier`
  - `test_reserver_un_objet_efface_entre_temps_leve_introuvable` : pas d'erreur 500
  - `test_une_ecriture_en_cours_d_un_compte_supprime_est_refusee` : `CurrentUserEcriture` donne 401
  - `test_changer_son_nom_ou_son_etablissement_apres_suppression_est_refuse` : aucune donnée ne revient en base
- **Critères d'acceptation couverts** : aucun directement (risque « concurrence » de la fiche, section 6.2).
- **Vérification** :

  ```bash
  docker compose run --rm backend pytest tests/test_suppression_concurrence.py
  docker compose run --rm backend pytest        # aucun test existant modifié
  ```

### Étape 5 — US-05 : protéger un objet dont une réservation est engagée

- **Objectif** : `DELETE /items/{id}` est refusé si une réservation est `a_payer` ou `active`.
- **Fichiers touchés** :
  - `backend/app/services/item.py`, `backend/app/services/regles_reservation.py` (`STATUTS_ENGAGES`)
  - `backend/app/repositories/item.py` (`get_for_update`), `backend/app/repositories/reservation.py` (`list_ouvertes_de_l_item_for_update`)
  - `backend/app/routers/items.py`
  - `backend/tests/test_autorisations.py` (deux constructeurs et la matrice), `backend/tests/test_feature_supprimer_compte.py`, `backend/tests/test_suppression_concurrence.py`
- **Changements** :
  - ordre : introuvable (404), propriétaire (403), verrou et relecture de l'objet (404 s'il a disparu), réservations (409), suppression ;
  - message : « Cet objet ne peut pas être supprimé : une réservation est acceptée, en cours ou à clôturer. » ;
  - les demandes en attente n'empêchent rien, comme aujourd'hui.
- **Tests à écrire** :
  - `test_ac_05_1_un_objet_avec_une_reservation_engagee_ne_peut_pas_etre_supprime` : les quatre états ; un ancien prêt noté et payé reste intact
  - `test_ac_05_2_un_objet_sans_reservation_engagee_est_supprime` : aucune réservation, en attente, refusée, annulée, terminée
  - `test_ac_05_3_un_anonyme_ne_peut_pas_supprimer_un_objet`
  - `test_ac_05_4_le_refus_a_un_tiers_ne_revele_pas_la_reservation` : 403, même message avec et sans réservation
  - `test_ac_05_5_supprimer_un_objet_inexistant`
  - `test_supprimer_un_objet_attend_l_acceptation_en_cours` : attente, puis `ConflitMetier`
  - `test_accepter_une_demande_dont_l_objet_vient_d_etre_supprime` : `RessourceIntrouvable`
- **Critères d'acceptation couverts** : AC-05.1 à AC-05.5
- **Vérification** :

  ```bash
  docker compose run --rm backend pytest tests/test_feature_supprimer_compte.py -k ac_05
  docker compose run --rm backend pytest tests/test_suppression_concurrence.py tests/test_autorisations.py tests/test_items.py
  docker compose run --rm backend pytest
  ```

### Étape 6 — US-06 : l'emprunteur n'annule plus un prêt commencé

- **Objectif** : dès la date de début, seul le prêteur peut annuler une réservation payée.
- **Fichiers touchés** :
  - `backend/app/services/regles_reservation.py` (`verifier_annulation`)
  - `backend/app/services/reservation.py` (`annuler`, `changer_statut`, `creneaux`)
  - `backend/app/routers/reservations.py` (`Aujourdhui` sur `PATCH /reservations/{id}`)
  - `docs/features/mes-reservations/fiche.md` (AC-05.2, avec un renvoi vers l'US-06)
  - `backend/tests/test_feature_supprimer_compte.py` et les tests existants de la section 2.8
- **Changements** :
  - la règle de la section 2.7, écrite une seule fois : `peut_annuler` la suit sans code en plus ;
  - rien ne change pour une demande `en_attente`, ni pour le prêteur ;
  - aucun fichier du frontend : il affiche « Annuler » selon `peut_annuler`, et le message de refus existe.
- **Tests à écrire** : la date est fixée au 2026-09-03.
  - `test_ac_06_1_l_emprunteur_ne_peut_pas_annuler_un_pret_commence` : début aujourd'hui, en cours, à clôturer ; 409, statut inchangé
  - `test_ac_06_2_annuler_n_est_plus_propose_a_l_emprunteur` : `peut_annuler` faux dans les trois cas
  - `test_ac_06_3_l_emprunteur_annule_avant_le_debut` : début demain ; Carol réserve ensuite le même créneau
  - `test_ac_06_4_le_preteur_annule_ou_cloture_un_pret_commence`
  - `test_ac_06_5_un_anonyme_ne_peut_pas_annuler`
  - `test_ac_06_6_le_refus_a_un_tiers_ne_revele_pas_l_etat` : 403, même message avant et après le début
  - `test_ac_06_7_annuler_une_reservation_inexistante`
  - `test_ac_06_8_une_demande_en_attente_se_retire_meme_apres_sa_date_de_debut`
- **Critères d'acceptation couverts** : AC-06.1 à AC-06.8
- **Vérification** :

  ```bash
  docker compose run --rm backend pytest tests/test_feature_supprimer_compte.py -k ac_06
  docker compose run --rm backend pytest
  docker compose run --rm --no-deps frontend pytest tests/test_page_objet.py      # inchangé
  ```

### Étape 7 — Le service de suppression

- **Objectif** : toute la règle est écrite et testée dans un service. Aucune route ne l'appelle encore.
- **Fichiers touchés** :
  - `backend/app/services/suppression_compte.py` (nouveau), `backend/app/services/compte.py`
  - `backend/app/repositories/user.py` (`anonymiser`), `backend/app/repositories/item.py`, `backend/app/repositories/reservation.py`
  - `backend/app/core/exceptions.py` (`SuppressionBloquee`)
  - les deux fichiers de tests de la feature
- **Changements** : `supprimer(user, *, mot_de_passe, aujourdhui)` fait, dans l'ordre :
  1. `CompteService.verifier_mot_de_passe` : verrou, compte déjà supprimé, mot de passe ;
  2. lecture verrouillée de mes objets, puis de mes réservations `en_attente`, `a_payer` et `active`, comme emprunteur ou propriétaire ;
  3. s'il y en a d'engagées, `SuppressionBloquee` avec **toutes**, triées par date de début puis `id`. `statut_affiche` donne l'état ;
  4. demandes envoyées : `annulee`. Demandes reçues : `refusee` ;
  5. une seule requête dit quels objets ont une réservation, quel que soit son statut. Les autres sont effacés, et ceux-ci perdent leur description ;
  6. `anonymiser` : nom remplacé, email, condensat et établissement à `NULL`, `deleted_at = now()`, version augmentée par la base.
- **Tests à écrire** :
  - `test_le_compte_est_anonymise_en_base` : toutes les colonnes ; `profile_updated_at` inchangé
  - `test_les_objets_sans_demande_sont_effaces_et_les_autres_perdent_leur_description` : le statut « annulée » compte comme une demande
  - `test_la_suppression_attend_une_acceptation_en_cours_puis_est_refusee`
  - `test_la_suppression_attend_une_demande_en_cours_puis_la_refuse`
  - `test_accepter_apres_la_suppression_est_refuse` : la demande reste `refusee`
  - `test_la_suppression_attend_un_paiement_en_cours_puis_est_refusee` : `a_payer` devient `active` dans l'autre session
  - `test_deux_suppressions_simultanees_du_meme_compte` : la seconde lève `CompteSupprime`
- **Critères d'acceptation couverts** : aucun directement (règle utilisée à l'étape 8).
- **Vérification** :

  ```bash
  docker compose run --rm backend pytest tests/test_suppression_concurrence.py
  docker compose run --rm backend pytest tests/test_feature_supprimer_compte.py -k "anonymise or sans_demande"
  docker compose run --rm backend pytest
  ```

### Étape 8 — API : `DELETE /auth/me`

- **Objectif** : un utilisateur connecté peut supprimer son compte par l'API.
- **Fichiers touchés** :
  - `backend/app/schemas/user.py` (`AccountDelete`), `backend/app/schemas/reservation.py` (`ReservationBloquante`, `SuppressionRefusee`)
  - `backend/app/routers/auth.py`, `backend/app/main.py`
  - `backend/tests/test_feature_supprimer_compte.py`, `backend/tests/test_autorisations.py` (matrice)
- **Changements** :
  - `AccountDelete` : `extra="forbid"`, `current_password` de 1 à 128 caractères, `confirmation` booléen strict. Un `field_validator` refuse `false` : « Cochez la case « Je comprends que c'est définitif » » ;
  - route 204 avec `CurrentUser` (**pas** `CurrentUserEcriture`) et `Aujourdhui`, 409 documenté par `responses=` ;
  - gestionnaire de `SuppressionBloquee` et sa ligne dans `STATUS_PAR_EXCEPTION`.
- **Tests à écrire** : les tests backend d'AC-01.x, 02.x, 03.2 à 03.5 et 04.x (noms en section 4). Et :
  - `test_les_journaux_ne_contiennent_aucune_donnee_personnelle` (`caplog`) : succès, 403 et 409
  - Chaque refus relit la base et vérifie que rien n'a changé. Les tests fixent la date avec `aujourdhui` et donnent un vrai condensat aux comptes (`iterations=1_000`).
- **Critères d'acceptation couverts** : AC-01.2 à AC-01.6, AC-01.8 à AC-01.11, AC-01.13, AC-02.1 à AC-02.10, AC-03.3, AC-03.4, AC-04.1 à AC-04.7 ; côté backend seulement pour AC-01.1, AC-01.7, AC-01.12, AC-03.2 et AC-03.5
- **Vérification** :

  ```bash
  docker compose run --rm backend pytest tests/test_feature_supprimer_compte.py
  docker compose run --rm backend pytest
  ```

### Étape 9 — Frontend : la page d'un objet retiré

- **Objectif** : la page dit que l'objet n'est plus proposé, sans lien vers un profil.
- **Fichiers touchés** :
  - `frontend/app/templates/items/detail.html`
  - `frontend/tests/test_supprimer_compte.py` (nouveau)
- **Changements**, quand `item.retire` est vrai :
  - mention « Cet objet n'est plus proposé », propriétaire en texte simple ;
  - ni description, ni « Pas de description », ni badge de disponibilité, ni tarif ;
  - pas de panneau de réservation, sauf pour afficher un refus (`erreurs`) ;
  - les créneaux restent, car le formulaire d'avis s'y trouve.
- **Tests à écrire** :
  - `test_ac_03_2_la_page_d_un_objet_retire` : visiteur et connecté
  - `test_le_lien_depend_du_backend_et_pas_du_nom` : prêteur actif nommé « Utilisateur supprimé », le lien reste
  - `test_ac_03_5_le_refus_s_affiche_sur_la_page_de_l_objet_retire` : 409 ; et page introuvable si l'objet est effacé (404)
  - `test_ac_03_6_un_visiteur_est_renvoye_a_la_connexion`
  - `test_ac_03_7_la_page_de_profil_est_introuvable`
  - `test_ac_04_1_les_pages_de_reservations_affichent_le_nom_sans_lien` : prêts, emprunts, historique
  - `test_ac_04_7_le_formulaire_d_avis_reste_sur_un_objet_retire`
- **Critères d'acceptation couverts** : AC-03.2, AC-03.5 ; affichage d'AC-03.6, AC-03.7, AC-04.1, AC-04.2 et AC-04.7
- **Vérification** :

  ```bash
  docker compose run --rm --no-deps frontend pytest tests/test_supprimer_compte.py
  docker compose run --rm --no-deps frontend pytest
  ```

### Étape 10 — Frontend : supprimer son compte

- **Objectif** : la suppression se fait depuis « Mon compte », avec la liste de ce qui bloque.
- **Fichiers touchés** :
  - `frontend/app/api_client.py` (`ApiError.reservations`, `delete_account`)
  - `frontend/app/routers/compte.py`, `frontend/app/templating.py` (`CONSIGNES_SUPPRESSION`)
  - `frontend/app/templates/compte.html`, `frontend/app/templates/auth/connexion.html`
  - `frontend/tests/test_supprimer_compte.py`
- **Changements** :
  - `POST /compte/suppression`. Succès : cookie effacé et redirection vers `/connexion?compte=supprime`, qui affiche « Votre compte est supprimé. » ;
  - 403, 409 et 422 : `render_compte` avec `formulaire="suppression"` et la liste. Le mot de passe n'est **jamais** passé au template, et le champ n'a pas d'attribut `value` ;
  - `Form()` avec `""` et `False` par défaut : c'est le backend qui refuse ;
  - chaque réservation montre l'objet (avec un lien), ses dates, son état et une consigne :

    | État | Prêteur | Emprunteur |
    |---|---|---|
    | `a_cloturer` | Clôturez d'abord ce prêt. | Le prêteur doit d'abord clôturer ce prêt. |
    | `a_venir` | Annulez d'abord cette réservation. L'annulation ne rembourse pas. | Même texte |
    | `en_cours` | Clôturez ce prêt quand l'objet est revenu. | Rendez l'objet ; le prêteur devra ensuite clôturer ce prêt. |
    | `a_payer` | L'emprunteur doit d'abord payer. Cette réservation ne peut pas être annulée pour le moment. | Vous devez d'abord payer. Cette réservation ne peut pas être annulée pour le moment. |

- **Tests à écrire** : les tests frontend d'AC-01.1, 01.7, 01.11, 01.12, 01.13 et 02.3 à 02.7 (section 4). Et :
  - `test_une_erreur_sans_reservations_garde_ses_messages` : `messages()` inchangé pour 409, 422 et 503
- **Critères d'acceptation couverts** : AC-01.1, AC-01.7, AC-01.12 ; affichage d'AC-01.11, AC-01.13 et AC-02.3 à AC-02.7
- **Vérification** :

  ```bash
  docker compose run --rm --no-deps frontend pytest
  docker compose run --rm backend pytest
  ```

  Puis la recette (section 6).

## 4. Traçabilité critères → tests

(B) : `backend/tests/test_feature_supprimer_compte.py`. (F) : `frontend/tests/test_supprimer_compte.py`.

| Critère | Test | Étape |
|---|---|---|
| AC-01.1 | (B) `test_ac_01_1_la_suppression_repond_204` ; (F) `test_ac_01_1_retour_a_la_connexion_avec_un_message` (cookie effacé) | 8, 10 |
| AC-01.2 | (B) `test_ac_01_2_connexion_refusee_comme_pour_un_compte_inconnu` | 8 |
| AC-01.3 | (B) `test_ac_01_3_les_deux_sessions_sont_coupees` | 8 |
| AC-01.4 | (B) `test_ac_01_4_nom_email_et_etablissement_n_apparaissent_plus` (liste, objet, prêts, emprunts) | 8 |
| AC-01.5 | (B) `test_ac_01_5_reinscription_avec_le_meme_email_et_un_compte_vide` | 8 |
| AC-01.6 | (B) `test_ac_01_6_ma_demande_en_attente_est_annulee_et_le_creneau_libere` (Carol réserve le même créneau) | 8 |
| AC-01.7 | (B) `test_ac_01_7_un_anonyme_ne_peut_pas_supprimer_de_compte` ; (F) `test_ac_01_7_et_01_11_sans_session_valable_retour_a_la_connexion` | 8, 10 |
| AC-01.8 | (B) `test_ac_01_8_mot_de_passe_errone` (403, compte inchangé, session ouverte) | 8 |
| AC-01.9 | (B) `test_ac_01_9_mot_de_passe_absent_ou_case_non_cochee` (422, compte inchangé) | 8 |
| AC-01.10 | (B) `test_ac_01_10_supprimer_le_compte_d_un_autre_est_refuse` (`user_id` de Bob : 422, les deux comptes inchangés) | 8 |
| AC-01.11 | (B) `test_ac_01_11_une_seconde_suppression_donne_401_et_ne_change_rien` ; (F) même test que pour AC-01.7 | 8, 10 |
| AC-01.12 | (B) `test_ac_01_12_un_refus_donne_la_raison_sans_le_mot_de_passe` ; (F) `test_ac_01_12_la_page_affiche_la_raison_sans_le_mot_de_passe` (403, 409, 422) | 8, 10 |
| AC-01.13 | (B) `test_ac_01_13_mot_de_passe_errone_sans_la_liste_de_ce_qui_bloque` ; (F) `test_ac_01_13_la_page_n_affiche_que_l_erreur_de_mot_de_passe` | 8, 10 |
| AC-02.1 | (B) `test_ac_02_1_un_emprunt_en_cours_bloque` | 8 |
| AC-02.2 | (B) `test_ac_02_2_un_pret_en_cours_bloque` | 8 |
| AC-02.3 | (B) `test_ac_02_3_un_pret_a_cloturer_bloque_le_preteur` ; (F) `test_ac_02_3_consigne_de_cloture_pour_le_preteur` | 8, 10 |
| AC-02.4 | (B) `test_ac_02_4_un_pret_a_cloturer_bloque_l_emprunteur` ; (F) `test_ac_02_4_consigne_le_preteur_doit_cloturer` | 8, 10 |
| AC-02.5 | (B) `test_ac_02_5_une_reservation_a_venir_bloque_les_deux` ; (F) `test_ac_02_5_consigne_d_annulation_sans_remboursement` | 8, 10 |
| AC-02.6 | (B) `test_ac_02_6_paiement_requis_bloque_les_deux` ; (F) `test_ac_02_6_paiement_requis_apparait_dans_la_liste` | 8, 10 |
| AC-02.7 | (B) `test_ac_02_7_toutes_les_reservations_bloquantes_sont_listees` ; (F) `test_ac_02_7_objet_dates_et_etat_de_chacune` | 8, 10 |
| AC-02.8 | (B) `test_ac_02_8_un_refus_ne_change_ni_compte_ni_annonces_ni_demandes` | 8 |
| AC-02.9 | (B) `test_ac_02_9_suppression_possible_une_fois_tout_regle` (409, clôture et annulation, puis 204) | 8 |
| AC-02.10 | (B) `test_ac_02_10_le_pret_d_un_autre_ne_bloque_pas_et_n_est_jamais_montre` (seul, puis avec un blocage à moi) | 8 |
| AC-03.1 | (B) `test_ac_03_1_les_objets_d_un_preteur_parti_quittent_la_liste` | 3 |
| AC-03.2 | (B) `test_ac_03_2_un_objet_avec_demande_est_garde_sans_description` (en attente, refusée, annulée, terminée) ; (F) `test_ac_03_2_la_page_d_un_objet_retire` | 8, 9 |
| AC-03.3 | (B) `test_ac_03_3_un_objet_sans_demande_n_existe_plus` | 8 |
| AC-03.4 | (B) `test_ac_03_4_ma_demande_en_attente_est_refusee` | 8 |
| AC-03.5 | (B) `test_ac_03_5_une_demande_apres_le_depart_est_refusee` (409 ou 404, aucune réservation) ; (F) `test_ac_03_5_le_refus_s_affiche_sur_la_page_de_l_objet_retire` | 8, 9 |
| AC-03.6 | (B) `test_ac_03_6_un_anonyme_ne_peut_pas_reserver_un_objet_retire` ; (F) `test_ac_03_6_un_visiteur_est_renvoye_a_la_connexion` | 3, 9 |
| AC-03.7 | (B) `test_ac_03_7_le_profil_d_un_compte_supprime_est_introuvable` ; (F) `test_ac_03_7_la_page_de_profil_est_introuvable` | 2, 9 |
| AC-04.1 | (B) `test_ac_04_1_mon_emprunt_termine_reste_visible` ; (F) `test_ac_04_1_les_pages_de_reservations_affichent_le_nom_sans_lien` | 8, 9 |
| AC-04.2 | (B) `test_ac_04_2_mon_pret_termine_reste_visible` ; (F) même test que pour AC-04.1 (pages prêts et historique) | 8, 9 |
| AC-04.3 | (B) `test_ac_04_3_l_avis_et_la_moyenne_ne_changent_pas` | 8 |
| AC-04.4 | (B) `test_ac_04_4_mon_avis_reste_sur_l_objet_et_dans_mes_emprunts` | 8 |
| AC-04.5 | (B) `test_ac_04_5_la_trace_du_paiement_est_conservee` (départ du prêteur, puis de l'emprunteur) | 8 |
| AC-04.6 | (B) `test_ac_04_6_un_tiers_n_accede_toujours_pas_au_pret` | 8 |
| AC-04.7 | (B) `test_ac_04_7_un_avis_reste_possible_apres_le_depart_du_preteur` ; (F) `test_ac_04_7_le_formulaire_d_avis_reste_sur_un_objet_retire` | 8, 9 |
| AC-05.1 | (B) `test_ac_05_1_un_objet_avec_une_reservation_engagee_ne_peut_pas_etre_supprime` | 5 |
| AC-05.2 | (B) `test_ac_05_2_un_objet_sans_reservation_engagee_est_supprime` | 5 |
| AC-05.3 | (B) `test_ac_05_3_un_anonyme_ne_peut_pas_supprimer_un_objet` | 5 |
| AC-05.4 | (B) `test_ac_05_4_le_refus_a_un_tiers_ne_revele_pas_la_reservation` | 5 |
| AC-05.5 | (B) `test_ac_05_5_supprimer_un_objet_inexistant` | 5 |
| AC-06.1 | (B) `test_ac_06_1_l_emprunteur_ne_peut_pas_annuler_un_pret_commence` | 6 |
| AC-06.2 | (B) `test_ac_06_2_annuler_n_est_plus_propose_a_l_emprunteur` | 6 |
| AC-06.3 | (B) `test_ac_06_3_l_emprunteur_annule_avant_le_debut` | 6 |
| AC-06.4 | (B) `test_ac_06_4_le_preteur_annule_ou_cloture_un_pret_commence` | 6 |
| AC-06.5 | (B) `test_ac_06_5_un_anonyme_ne_peut_pas_annuler` | 6 |
| AC-06.6 | (B) `test_ac_06_6_le_refus_a_un_tiers_ne_revele_pas_l_etat` | 6 |
| AC-06.7 | (B) `test_ac_06_7_annuler_une_reservation_inexistante` | 6 |
| AC-06.8 | (B) `test_ac_06_8_une_demande_en_attente_se_retire_meme_apres_sa_date_de_debut` | 6 |

## 5. Migration et retour arrière

- **Données existantes** : tous les comptes restent actifs (`deleted_at` vide). Aucune ligne n'est réécrite.
- **`downgrade()`** : fonctionne même avec des comptes supprimés. Ils reçoivent une adresse neutre et un condensat inutilisable, et leurs objets deviennent indisponibles. Les données effacées ne reviennent pas.
- **Ce que le `downgrade()` perd** : les dates de suppression, donc la métrique et le marqueur. Les objets gardés réapparaissent dans la liste et le profil « Utilisateur supprimé » redevient visible. Une nouvelle migration vers le haut ne les reconnaîtrait pas : noter d'abord le résultat de `SELECT id, deleted_at FROM users WHERE deleted_at IS NOT NULL`.
- **Annuler la feature après livraison** :
  1. Le plus simple est de retirer seulement le formulaire et la route `DELETE /auth/me`. Les comptes supprimés restent bien traités.
  2. Remettre tout l'ancien code **sans** `downgrade` est déconseillé : il ignorerait `deleted_at` et remettrait les objets retirés en ligne, réservables.
  3. Pour tout retirer : `docker compose stop backend`, puis `docker compose run --rm migrate alembic downgrade b4c7e9a1d2f3` **avant** de retirer le fichier de migration, puis l'ancien code.

## 6. Recette manuelle

Avec trois comptes de test : Alice (prêteuse), Bob (emprunteur) et Carol.

1. Alice publie un vélo, une tente et une perceuse. Bob emprunte le vélo, Alice clôture et Bob laisse un avis. Bob envoie une demande pour la tente. Personne ne demande la perceuse.
2. Alice a aussi un prêt à venir. Elle tente de supprimer son compte avec un mauvais mot de passe : message seul, champ vide, toujours connectée.
3. Avec le bon mot de passe : la réservation à venir apparaît avec ses dates, son état et « L'annulation ne rembourse pas ». La demande de Bob est toujours en attente.
4. Sans cocher la case : le navigateur bloque l'envoi.
   En Carol, qui a un prêt en cours avec Alice ou un autre prêteur : « Annuler » n'est pas proposé, et la suppression de son compte est refusée. Clôturer ce prêt côté prêteur avant de continuer.
5. Alice ouvre une seconde session dans un autre navigateur, puis annule la réservation et supprime son compte : page de connexion avec la confirmation.
6. Dans l'autre navigateur : page de connexion à la première action. L'ancien mot de passe est refusé.
7. En Bob : la demande pour la tente est refusée, le prêt du vélo est toujours dans l'historique, avec « Utilisateur supprimé » sans lien.
8. La page du vélo affiche « Cet objet n'est plus proposé », son titre et l'avis, sans description. La perceuse est introuvable, et aucun des trois objets n'est dans la liste.
9. L'ancienne adresse du profil d'Alice donne la même page qu'un profil inconnu.
10. Alice se réinscrit avec le même email : son compte est vide.
11. Vérifier les données et les métriques :

    ```bash
    docker compose exec db psql -U gearshare -d gearshare -c "SELECT id, email, password_hash, display_name, establishment, deleted_at FROM users WHERE deleted_at IS NOT NULL"
    docker compose exec db psql -U gearshare -d gearshare -c "SELECT date_trunc('month', deleted_at AT TIME ZONE 'Europe/Paris') AS mois, count(*) AS comptes_supprimes FROM users WHERE deleted_at IS NOT NULL GROUP BY 1 ORDER BY 1"
    docker compose exec db psql -U gearshare -d gearshare -c "SELECT date_trunc('month', date_debut) AS mois, round(100.0 * count(*) FILTER (WHERE statut = 'en_attente') / count(*), 1) AS pct_sans_reponse FROM reservations WHERE date_debut < current_date GROUP BY 1 ORDER BY 1"
    ```

### Résultat

Recette faite dans le navigateur par Asmae le 2026-12-20 : **tout est OK**.

- Page « Mon compte » : section de suppression et apparence.
- Compte bloqué : la liste des réservations et la consigne s'affichent.
- Mauvais mot de passe : seule cette erreur s'affiche.
- Prêt commencé : le bouton « Annuler » est absent pour l'emprunteur.
- Vraie suppression d'un compte d'essai : message de confirmation, connexion refusée, objet retiré, email réutilisable.

**Pas testé** : le vrai paiement Stripe. La binôme le testera pendant la relecture de la pull request.

## 7. Corrections après relecture

L'agent relecteur a comparé toute la branche à `main` le 2026-12-20 : aucun défaut bloquant, trois importants, cinq mineurs, et deux défauts déjà présents sur `main`. Asmae a validé les corrections, y compris celles hors plan (`payments.py` et `db/session.py`). La binôme est prévenue pour `payments.py`.

### 7.1. Corrigé

| Défaut | Correction |
|---|---|
| **Important 1.** Le webhook Stripe attendait un verrou dans la boucle d'événements. Si une autre requête tenait ce verrou, tout le backend se figeait. La cause était déjà sur `main`, mais l'étape 4 multipliait les occasions. | Le traitement se fait dans un thread (`run_in_threadpool`). Test : `test_le_webhook_ne_bloque_pas_la_boucle_d_evenements`. |
| **Important 2.** Un avis envoyé pendant la suppression du compte était enregistré après l'effacement des données. Le tableau de la section 2.6 oubliait cette route. | `CurrentUserEcriture` sur `POST /reservations/{id}/avis`, et une ligne dans le tableau. |
| **Important 3.** Cinq protections des étapes 4 et 5 pouvaient être retirées sans qu'un test échoue. | Tests renforcés, voir 7.2. |
| **Mineur.** Une erreur SQL pouvait écrire un email ou un nom dans les journaux. Déjà le cas sur `main`. | `hide_parameters=True` sur le moteur. `SQL_ECHO=true` n'affiche donc plus les valeurs non plus. Reste le détail que PostgreSQL ajoute lui-même à certaines erreurs, par exemple l'email en double de l'inscription simultanée (question ouverte de la fiche « Mon compte »). |
| **Mineur.** `AGENTS.md` ne donnait pas toutes les exceptions à la règle des verrous. | Exceptions précisées. |
| **Mineur.** La documentation de « Mes réservations » décrivait l'ancienne règle d'annulation, recette R3 comprise. | `integration.md` et `plan.md` mis à jour, avec un renvoi à l'US-06. |

### 7.2. Preuve des tests de concurrence

Chaque protection a été retirée seule, dans une copie du code, puis `tests/test_suppression_concurrence.py` a été relancé. Sans modification, les 22 tests passent.

| Protection retirée | Tests qui échouent |
|---|---|
| `CurrentUserEcriture` sur `POST`, `PUT`, `PATCH`, `DELETE /items`, `POST /reservations` et `POST .../avis` (six essais) | `test_chaque_route_d_ecriture_refuse_un_compte_supprime_pendant_la_requete`, le cas de la route modifiée |
| Verrou de l'objet avant sa suppression | `test_aucune_demande_n_arrive_pendant_la_suppression_d_un_objet` |
| Relecture dans `ReservationRepository.get_for_update` | `test_accepter_relit_la_demande_apres_un_refus_concurrent`, `test_accepter_apres_la_suppression_est_refuse` |
| Relecture dans `ItemRepository.get_for_share` | `test_reserver_relit_l_objet_et_son_proprietaire` |
| Verrou partagé de l'objet à la réservation | le test précédent et `test_reserver_un_objet_efface_entre_temps_leve_introuvable` |
| Relecture du compte dans `CompteService` | `test_changer_son_nom_ou_son_etablissement_apres_suppression_est_refuse`, `test_deux_suppressions_simultanees_du_meme_compte` |

### 7.3. Laissé, et pourquoi

| Point | Raison |
|---|---|
| **Mineur.** Certains messages de saisie invalide sont peu lisibles (« confirmation : Cochez la case… », message anglais pour un mot de passe vide). | Visibles seulement si on contourne les contrôles du navigateur, et communs à tous les formulaires. À traiter pour tout le site. |
| **Mineur.** Des fichiers de test ont été modifiés sans être listés dans le plan (`conftest.py` à l'étape 6, nettoyages aux étapes 7 et 9). | Sans conséquence sur l'application. L'historique des commits n'est pas réécrit. |

### 7.4. Déjà présent sur `main`, à traiter à part

| Défaut | Pourquoi pas ici |
|---|---|
| Deux erreurs 500 sont possibles si un objet est supprimé pendant qu'on le modifie (`StaleDataError`) ou qu'on laisse un avis (`fk_avis_reservation`). Attendu : 404. | Ce défaut existait avant la feature et concerne les objets et les avis, pas la suppression du compte. |
| Le webhook lit le paiement avant de verrouiller la réservation. Une confirmation Stripe reçue deux fois au même moment peut être refusée (400) au lieu d'être ignorée. | Ce défaut touche à la logique du paiement : à voir avec la binôme. |
