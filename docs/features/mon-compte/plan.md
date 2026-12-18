# Plan d'implémentation — Mon compte

**Fiche** : [fiche.md](fiche.md)
**Statut** : validé

## 1. Rappel du périmètre

- User stories couvertes par ce plan : US-01 (mot de passe), US-02 (email), US-03 (nom affiché),
  US-04 (page « Mon compte »).
- Hors plan : tout le hors périmètre de la fiche (section 5), notamment la vérification de
  l'email, le mot de passe oublié, les notifications, la suppression du compte, le blocage après
  plusieurs erreurs, et les règles de l'inscription.

## 2. Décisions retenues

Reprises de la fiche (section 7) :

- changer de mot de passe **coupe toutes les sessions**, y compris celle qui fait le changement ;
- une session coupée se reconnaît à un **numéro de version** par utilisateur, copié dans le jeton ;
- le **mot de passe actuel** est demandé pour changer de mot de passe et d'email, pas de nom ;
- adresse déjà prise : **même message qu'à l'inscription** ;
- **trois formulaires séparés** ;
- la **date de dernière modification** du profil est enregistrée, dans la même migration.

Décisions techniques prises en écrivant le plan :

- **Routes** : trois sous-ressources de `/auth/me`, sans identifiant d'utilisateur dans l'URL ni
  dans le corps. Viser le compte d'un autre est donc impossible par construction.

  | Route | Corps | Succès |
  |---|---|---|
  | `PUT /auth/me/password` | `current_password`, `new_password`, `new_password_confirmation` | 204 |
  | `PUT /auth/me/email` | `email`, `current_password` | 200, `UserRead` |
  | `PUT /auth/me/display-name` | `display_name` | 200, `UserRead` |

- **Codes de refus** :

  | Cas | Code |
  |---|---|
  | Pas de jeton, jeton invalide ou coupé, compte disparu | 401 |
  | Mot de passe actuel erroné | 403 (`AccesRefuse`) |
  | Nouveau mot de passe identique à l'actuel | 409 (`ConflitMetier`) |
  | Email déjà pris | 409 (`EmailDejaUtilise`) |
  | Champ absent, vide ou invalide, double saisie différente, champ inconnu | 422 |

  Un mot de passe actuel erroné ne doit **jamais** donner 401 : le gestionnaire d'`ApiError` de
  `frontend/app/main.py` efface le cookie sur tout 401. Les routes du frontend interceptent
  403, 409 et 422 pour réafficher la page ; sinon, le 403 donnerait la page d'erreur générale.
- **Ordre des vérifications** : mot de passe actuel (403), demande sans effet, puis conflit (409).
  Sans le bon mot de passe, on n'apprend pas si une adresse est prise.
- **Jeton** : nouvelle donnée `ver`, obligatoire. `create_access_token(user_id, token_version)`
  n'a **pas** de valeur par défaut : un appel oublié échoue tout de suite.
- **Jetons émis avant la mise en production** : sans `ver`, ils sont refusés (401) et chaque
  utilisateur connecté doit se reconnecter **une fois**. La fiche l'accepte (section 6.2). Les
  accepter comme « version 0 » éviterait cette reconnexion, mais laisserait une exception dans le
  code de sécurité pour des jetons qui expirent de toute façon (60 minutes par défaut).
- **Augmentation de la version** : calculée par la base (`token_version + 1` dans l'`UPDATE`).
  Deux changements simultanés donnent ainsi deux versions différentes.
- **Deux demandes simultanées pour le même email** : `UserRepository.update` traduit la violation
  de `uq_users_email` en `EmailDejaUtilise`, sur le modèle de `AvisRepository.add`.
  Les attributs doivent être modifiés **à l'intérieur** du `begin_nested()` : SQLAlchemy envoie les
  modifications en attente avant d'ouvrir le savepoint, et l'erreur annulerait sinon toute la
  transaction.
- **Demande sans effet** : même nom ou même email, le service répond 200
  sans écrire, et **ne met pas à jour** `profile_updated_at`. Sinon, la métrique compterait des
  modifications qui n'en sont pas.
- **Date de modification** : `profile_updated_at` vaut `NULL` tant que rien n'a été modifié. Elle
  est écrite pour les trois changements, mot de passe compris (la fiche les cite tous les trois
  dans l'hypothèse).
- **Réponses 422** : par défaut, FastAPI y recopie la valeur refusée (`input`). Pour un champ
  manquant ou une double saisie différente, c'est **tout le corps**, mots de passe compris
  (vérifié avec FastAPI 0.115.0, la version du projet). L'étape 3 retire `input` de toutes les
  réponses 422, **y compris celles des routes existantes**. Le frontend ne lit que `loc` et `msg`,
  et les tests existants n'utilisent pas `input`. Ce changement touche toute l'API : **le signaler
  dans la pull request**.
- **Tests du frontend** : vérifications `curl` (section 6.1), sans ajouter pytest au frontend, donc
  sans nouvelle dépendance.
- **Inscriptions simultanées** : une inscription qui perd la course sur une adresse peut donner une
  erreur 500. Ce défaut existe déjà ; il est traité à part (fiche, section 9).
- **Messages de validation** : les erreurs de longueur et de format restent en anglais, comme à
  l'inscription (fiche, section 9).
- **Mots de passe** : jamais nettoyés (une espace est un caractère valide) et jamais passés à un
  template.
- **Nom** : espaces autour retirés **avant** le contrôle de longueur (2 à 80). `UserCreate` ne
  change pas.

## 3. Étapes

### Étape 1 — Prérequis : deux colonnes dans `users`

- **Objectif** : `users` a un numéro de version et une date de modification ; rien ne change
  encore pour l'utilisateur.
- **Fichiers touchés** :
  - `backend/app/models/user.py`
  - `backend/alembic/versions/<rev>_users_version_et_date_modification.py` (générée, relue)
  - `backend/tests/test_feature_mon_compte.py` (nouveau)
- **Changements** :
  - `token_version` : `Integer`, `NOT NULL`, `default=0`, `server_default="0"` ;
  - `profile_updated_at` : `DateTime(timezone=True)`, `NULL` autorisé, sans valeur par défaut ;
  - `down_revision = "f2c8131fc6d4"` ; `downgrade()` supprime les deux colonnes ;
  - aucune nouvelle table ni contrainte : `uq_users_email` existe déjà.
- **Tests à écrire** :
  - `test_un_nouveau_compte_a_la_version_0_et_aucune_date_de_modification`
- **Critères d'acceptation couverts** : aucun directement (prérequis d'AC-01.2 et de la métrique).
- **Vérification** :

  ```bash
  docker compose up -d db
  docker compose run --rm backend alembic revision --autogenerate -m "users version et date modification"
  # relire la migration, puis :
  docker compose run --rm migrate
  docker compose exec db psql -U gearshare -d gearshare -c "\d users"
  # les comptes existants ont la version 0 et aucune date (résultat attendu : 0) :
  docker compose exec db psql -U gearshare -d gearshare \
    -c "SELECT count(*) FROM users WHERE token_version <> 0 OR profile_updated_at IS NOT NULL"
  # service migrate, et pas backend : backend relance d'abord "upgrade head"
  docker compose run --rm migrate alembic downgrade -1
  docker compose exec db psql -U gearshare -d gearshare -c "\d users"   # colonnes absentes
  docker compose run --rm migrate
  docker compose run --rm backend pytest
  ```

### Étape 2 — Prérequis : refuser un jeton dont la version est dépassée

- **Objectif** : toute route protégée refuse un jeton sans version, ou d'une ancienne version.
- **Fichiers touchés** :
  - `backend/app/core/security.py`, `backend/app/api/deps.py`, `backend/app/routers/auth.py`
  - `backend/tests/conftest.py`, `backend/tests/test_auth.py`,
    `backend/tests/test_feature_mon_compte.py`
- **Changements** :
  - `create_access_token(user_id, token_version)` ajoute `ver` ;
  - `decode_access_token` exige `ver` et renvoie l'identifiant **et** la version ;
  - `get_current_user` (seul appel à `decode_access_token`) compare la version à celle de
    l'utilisateur déjà relu en base, et lève le même 401 que les autres cas. Aucune requête SQL
    de plus ;
  - `login` (seul appel à `create_access_token` dans l'application) passe `user.token_version`.
- **Tests existants à adapter** :
  - `conftest.py`, `_bearer` : passer la version. `client_alice`, `client_bob` et `client_carol`
    en dépendent, donc presque tous les tests de routes protégées ;
  - `test_le_payload_du_jeton_ne_contient_que_sub_iat_exp` : le contrat change, attendre aussi
    `ver` et renommer le test ;
  - `_jeton` et `test_jeton_alg_none_refuse` : ajouter `ver`. Sans cela, les cas « expiré »,
    « utilisateur disparu » et « sub invalide » resteraient verts pour une mauvaise raison ;
  - `test_utilisateur_supprime_apres_emission_du_jeton_renvoie_401` : nouvelle signature.
- **Tests à écrire** :
  - `test_ac_01_2_un_jeton_d_une_version_depassee_est_refuse` : sur `GET /auth/me`, `POST /items`
    et `GET /reservations`
  - `test_un_jeton_sans_version_est_refuse` : jeton signé et non expiré, émis avant la mise en
    production
- **Critères d'acceptation couverts** : AC-01.2 (mécanisme)
- **Vérification** :

  ```bash
  docker compose run --rm backend pytest tests/test_feature_mon_compte.py tests/test_auth.py
  docker compose run --rm backend pytest        # toutes les routes protégées
  ```

### Étape 3 — Prérequis : aucune valeur saisie dans les réponses 422

- **Objectif** : une réponse 422 ne contient plus ce que l'utilisateur a saisi.
- **Fichiers touchés** :
  - `backend/app/main.py`
  - `backend/tests/test_feature_mon_compte.py`
- **Changements** : un gestionnaire de `RequestValidationError` renvoie le même format que
  FastAPI (`{"detail": [...]}`), sans la clé `input`. Le code reste 422. Garder
  `jsonable_encoder`, comme le gestionnaire par défaut : quand un `model_validator` échoue (double
  saisie, dates d'une réservation), `ctx` contient une exception que JSON ne sait pas écrire.
- **Tests à écrire** (avec des routes qui existent déjà ; le premier doit être rouge avant le
  changement) :
  - `test_une_erreur_422_ne_renvoie_pas_le_mot_de_passe_saisi` : inscription avec un mot de passe
    trop court, puis sans `display_name`
  - `test_une_erreur_422_garde_le_champ_et_le_message` : `loc` et `msg` présents, y compris pour
    une erreur de `model_validator` (réservation dont la fin précède le début)
- **Critères d'acceptation couverts** : prérequis d'AC-04.2
- **Vérification** :

  ```bash
  docker compose run --rm backend pytest tests/test_feature_mon_compte.py -k erreur_422
  docker compose run --rm backend pytest
  ```

### Étape 4 — Changer son mot de passe (API)

- **Objectif** : `PUT /auth/me/password` change le mot de passe et coupe toutes les sessions.
- **Fichiers touchés** :
  - `backend/app/schemas/user.py` (`PasswordUpdate`)
  - `backend/app/repositories/user.py` (`update`)
  - `backend/app/services/compte.py` (nouveau : `CompteService`)
  - `backend/app/routers/auth.py`
  - `backend/tests/test_feature_mon_compte.py`
- **Changements** :
  - `PasswordUpdate` : `extra="forbid"` ; mot de passe actuel de 1 à 128 caractères, nouveau de
    12 à 128 ; `model_validator` pour la double saisie (« Les deux saisies du nouveau mot de
    passe sont différentes ») ;
  - `CompteService.changer_mot_de_passe` : mot de passe actuel (403, « Le mot de passe actuel est
    incorrect »), différent de l'actuel (409, « Le nouveau mot de passe doit être différent du mot
    de passe actuel »), puis hachage ;
  - `UserRepository.update` : applique les valeurs et `profile_updated_at = now()` dans un
    savepoint, augmente la version sur demande, puis relit la ligne. Pas de `commit()`.
- **Tests à écrire** : `test_ac_01_1` à `test_ac_01_10` et `test_ac_04_2` (noms en section 4), et :
  - `test_la_version_est_augmentee_par_la_base` : la version change en base après la lecture de
    l'utilisateur ; le résultat part de la valeur en base
  - `test_changer_de_mot_de_passe_enregistre_la_date_de_modification`

  Les fixtures `alice` et `bob` ont `password_hash="x"`, qui ne correspond à aucun mot de passe :
  prévoir dans ce fichier une fixture qui leur donne un vrai condensat
  (`hash_password(..., iterations=1_000)`, pour des tests rapides). Chaque refus vérifie aussi
  que le condensat en base n'a pas changé.
- **Critères d'acceptation couverts** : AC-01.1, AC-01.2, AC-01.4 à AC-01.10 ; AC-01.3 et AC-04.2
  côté backend seulement
- **Vérification** :

  ```bash
  docker compose run --rm backend pytest tests/test_feature_mon_compte.py -k "ac_01 or ac_04_2"
  docker compose run --rm backend pytest
  ```

### Étape 5 — Changer son email (API)

- **Objectif** : `PUT /auth/me/email` change l'adresse sans couper les sessions.
- **Fichiers touchés** :
  - `backend/app/schemas/user.py` (`EmailUpdate`)
  - `backend/app/repositories/user.py`, `backend/app/services/compte.py`,
    `backend/app/routers/auth.py`
  - `backend/tests/test_feature_mon_compte.py`
- **Changements** :
  - adresse mise en minuscules dans le service, comme à l'inscription ;
  - ordre : mot de passe actuel (403), même adresse (200, rien n'est écrit), adresse prise (409,
    « Un compte existe déjà avec cet email ») ;
  - `UserRepository.update` traduit la violation de `uq_users_email` en `EmailDejaUtilise`, avec
    le même message ; toute autre `IntegrityError` est relancée.
- **Tests à écrire** : `test_ac_02_1` à `test_ac_02_10` (noms en section 4). Pour la course,
  `get_by_email` est remplacé par une fonction qui renvoie `None`, comme dans
  `test_ac_02_6_deux_envois_simultanes_donnent_un_409_et_pas_une_500` de la feature avis.
- **Critères d'acceptation couverts** : AC-02.1 à AC-02.10
- **Vérification** :

  ```bash
  docker compose run --rm backend pytest tests/test_feature_mon_compte.py -k ac_02
  docker compose run --rm backend pytest
  ```

### Étape 6 — Changer son nom affiché (API)

- **Objectif** : `PUT /auth/me/display-name` change le nom visible sur les annonces.
- **Fichiers touchés** :
  - `backend/app/schemas/user.py` (`DisplayNameUpdate`)
  - `backend/app/services/compte.py`, `backend/app/routers/auth.py`
  - `backend/tests/test_feature_mon_compte.py`
- **Changements** : `StringConstraints(strip_whitespace=True, min_length=2, max_length=80)` ;
  même nom : 200, rien n'est écrit. Aucun contrôle d'unicité. Les annonces lisent déjà le nom par
  la relation `Item.owner` : rien à y changer.
- **Tests à écrire** : `test_ac_03_1` à `test_ac_03_8`, `test_ac_04_1`, `test_ac_04_3` et
  `test_ac_04_4` (noms en section 4).
- **Critères d'acceptation couverts** : AC-03.1 à AC-03.8, AC-04.4 ; AC-04.1 et AC-04.3 côté
  backend seulement
- **Vérification** :

  ```bash
  docker compose run --rm backend pytest tests/test_feature_mon_compte.py -k "ac_03 or ac_04"
  docker compose run --rm backend pytest
  ```

### Étape 7 — Frontend : la page « Mon compte » et le mot de passe

- **Objectif** : voir ses informations et changer son mot de passe depuis le navigateur.
- **Fichiers touchés** :
  - `frontend/app/api_client.py` (`get_me`, `change_password`)
  - `frontend/app/routers/compte.py` (nouveau), `frontend/app/main.py`
  - `frontend/app/templates/compte.html` (nouveau), `frontend/app/templates/base.html`,
    `frontend/app/templates/auth/connexion.html`
- **Changements** :
  - `GET /compte` : nom et email lus par `GET /auth/me`. Sans session valide, le 401 du backend
    suffit : le gestionnaire existant redirige vers `/connexion?suivant=/compte` ;
  - `POST /compte/mot-de-passe` : en cas de succès, cookie effacé et redirection vers
    `/connexion?mot_de_passe=ok`, qui affiche « Votre mot de passe est modifié.
    Reconnectez-vous. » ;
  - 403, 409 et 422 : page réaffichée avec la raison et le même code. Le contexte du template ne
    reçoit **aucun** mot de passe, et les champs `type="password"` n'ont pas d'attribut `value` ;
  - champs `Form()` avec `""` par défaut : un champ vide est refusé par le backend, au lieu d'une
    réponse 422 brute du frontend ;
  - lien « Mon compte » dans le menu, si le cookie est présent.
- **Tests à écrire** : aucun test automatique. Le frontend n'en a pas : ni dossier de tests, ni
  pytest dans `frontend/requirements.txt`. Vérifications `curl` de la section 6.1.
- **Critères d'acceptation couverts** : AC-01.3, AC-04.3 ; AC-04.2 pour le mot de passe
- **Vérification** : section 6.1, blocs « Préparation », V-04.3, V-04.2 (a) et V-01.3.

### Étape 8 — Frontend : les formulaires email et nom

- **Objectif** : la page contient les trois formulaires.
- **Fichiers touchés** :
  - `frontend/app/api_client.py` (`change_email`, `change_display_name`)
  - `frontend/app/routers/compte.py`, `frontend/app/templates/compte.html`
- **Changements** :
  - `POST /compte/email` et `POST /compte/nom`, puis redirection vers `/compte?email=ok` ou
    `/compte?nom=ok` ;
  - messages vrais aussi pour une demande sans effet : « Votre adresse email est à jour. »,
    « Votre nom est à jour. » ;
  - en cas de refus, l'email ou le nom saisi est réaffiché, jamais le mot de passe. L'erreur
    s'affiche au-dessus du formulaire concerné ;
  - deux formulaires demandent le mot de passe actuel : donner des `id` HTML différents.
- **Tests à écrire** : aucun test automatique (même raison qu'à l'étape 7).
- **Critères d'acceptation couverts** : AC-04.1, AC-04.2
- **Vérification** : toute la section 6.1, puis la recette 6.2.

  ```bash
  docker compose run --rm backend pytest        # rien de cassé
  ```

## 4. Traçabilité critères → tests

« Partiel » : le test backend ne prouve qu'une partie du critère. Le reste se voit dans le frontend
et se vérifie avec la commande indiquée (section 6.1). Cette commande se lance à la main.

| Critère | Test | Étape |
|---|---|---|
| AC-01.1 | `test_ac_01_1_connexion_avec_le_nouveau_mot_de_passe_et_plus_avec_l_ancien` | 4 |
| AC-01.2 | `test_ac_01_2_un_jeton_d_une_version_depassee_est_refuse` + `test_ac_01_2_changer_de_mot_de_passe_coupe_les_deux_sessions` | 2, 4 |
| AC-01.3 | Partiel : `test_ac_01_3_le_changement_repond_204_sans_contenu`. Redirection et message : V-01.3 | 4, 7 |
| AC-01.4 | `test_ac_01_4_un_anonyme_ne_peut_pas_changer_de_mot_de_passe` | 4 |
| AC-01.5 | `test_ac_01_5_mot_de_passe_actuel_errone_ou_absent` (erroné 403 ; vide et absent 422 ; session toujours ouverte) | 4 |
| AC-01.6 | `test_ac_01_6_les_deux_saisies_sont_differentes` | 4 |
| AC-01.7 | `test_ac_01_7_nouveau_mot_de_passe_identique_a_l_actuel` (409, session toujours ouverte) | 4 |
| AC-01.8 | `test_ac_01_8_longueur_du_nouveau_mot_de_passe` (11 et 129 refusés ; 12 et 128 acceptés) | 4 |
| AC-01.9 | `test_ac_01_9_changer_le_mot_de_passe_d_un_autre_est_refuse` (`user_id` de Bob dans le corps : 422, Bob inchangé) | 4 |
| AC-01.10 | `test_ac_01_10_la_session_d_un_autre_utilisateur_reste_ouverte` | 4 |
| AC-02.1 | `test_ac_02_1_connexion_avec_la_nouvelle_adresse_et_plus_avec_l_ancienne` | 5 |
| AC-02.2 | `test_ac_02_2_objets_reservations_et_avis_restent_rattaches` (Alice prêteuse, Bob emprunteur et auteur de l'avis) | 5 |
| AC-02.3 | `test_ac_02_3_les_deux_sessions_restent_ouvertes` | 5 |
| AC-02.4 | `test_ac_02_4_l_ancienne_adresse_redevient_libre` | 5 |
| AC-02.5 | `test_ac_02_5_un_anonyme_ne_peut_pas_changer_d_email` | 5 |
| AC-02.6 | `test_ac_02_6_mot_de_passe_actuel_errone_ou_absent` (aussi avec une adresse déjà prise : 403, pas 409) | 5 |
| AC-02.7 | `test_ac_02_7_adresse_deja_prise` (même casse, autre casse, message exact) + `test_ac_02_7_deux_demandes_simultanees_donnent_un_409_et_pas_une_500` | 5 |
| AC-02.8 | `test_ac_02_8_adresse_vide_ou_mal_formee` | 5 |
| AC-02.9 | `test_ac_02_9_mon_adresse_actuelle_ne_change_rien` (même casse, autre casse ; date de modification inchangée) | 5 |
| AC-02.10 | `test_ac_02_10_changer_l_email_d_un_autre_est_refuse` | 5 |
| AC-03.1 | `test_ac_03_1_le_nouveau_nom_apparait_sur_l_annonce` (liste et détail, sans connexion) | 6 |
| AC-03.2 | `test_ac_03_2_les_espaces_autour_du_nom_sont_retires` | 6 |
| AC-03.3 | `test_ac_03_3_deux_utilisateurs_peuvent_avoir_le_meme_nom` | 6 |
| AC-03.4 | `test_ac_03_4_mon_nom_actuel_ne_change_rien` (date de modification inchangée) | 6 |
| AC-03.5 | `test_ac_03_5_un_anonyme_ne_peut_pas_changer_de_nom` | 6 |
| AC-03.6 | `test_ac_03_6_nom_vide_ou_compose_d_espaces` | 6 |
| AC-03.7 | `test_ac_03_7_longueur_du_nom_sans_les_espaces_autour` (1 et 81 refusés ; 2 et 80 acceptés, avec des espaces autour) | 6 |
| AC-03.8 | `test_ac_03_8_changer_le_nom_d_un_autre_est_refuse` | 6 |
| AC-04.1 | Partiel : `test_ac_04_1_me_donne_le_nom_et_l_email_a_jour`. Lien, page et formulaires : V-04.1 | 6, 8 |
| AC-04.2 | Partiel : `test_ac_04_2_un_refus_donne_la_raison_sans_aucun_mot_de_passe` (403, 409, 422). Page réaffichée : V-04.2 | 4, 7, 8 |
| AC-04.3 | Partiel : `test_ac_04_3_un_anonyme_ne_lit_aucune_information_de_compte`. Redirection : V-04.3 | 6, 7 |
| AC-04.4 | `test_ac_04_4_un_compte_disparu_est_traite_comme_non_connecte` (`GET /auth/me` et les trois `PUT` : 401). La redirection sur 401 est celle vérifiée par V-04.3 | 6 |

## 5. Migration et retour arrière

- **Données existantes** : aucune ligne n'est perdue ni réécrite par l'application. Les comptes
  existants reçoivent la version 0 et aucune date. Ils se connectent comme avant.
- **Sessions ouvertes à la mise en production** : refusées, une reconnexion par utilisateur.
- **`downgrade()`** : supprime les deux colonnes. On perd les numéros de version et les dates (donc
  la métrique), pas les emails, noms et mots de passe modifiés.
- **Annuler la feature après livraison** :
  1. Le plus simple est de remettre l'ancien code **sans** toucher à la base, en gardant le fichier
     de migration : l'ancien code ignore les deux colonnes, et `token_version` a une valeur par
     défaut côté serveur.
  2. Pour retirer aussi les colonnes, il faut le faire **avant** de retirer le fichier de
     migration : `docker compose stop backend`, puis
     `docker compose run --rm migrate alembic downgrade f2c8131fc6d4`, puis l'ancien code.
- **Risque du retour arrière** : l'ancien code ignore `ver`, donc une session coupée redevient
  valable jusqu'à l'expiration de son jeton. Si c'est un problème, changer `JWT_SECRET` au même
  moment : toutes les sessions sont alors coupées.

## 6. Recette manuelle

### 6.1. Vérifications exécutables du frontend

À lancer dans un même terminal bash, dans l'ordre. Elles créent un compte de test dans la base de
développement.

```bash
# --- Préparation
docker compose up -d --build
F=http://localhost:8080
E="recette-$(date +%s)@esiee.fr"
P='ancien-mdp-recette'; N='nouveau-mdp-recette'; X='mauvais-mdp-recette'
J=$(mktemp); J2=$(mktemp); R=$(mktemp)
curl -s -o /dev/null -w '%{http_code}\n' "$F/inscription" --data-urlencode "email=$E" \
  --data-urlencode "password=$P" --data-urlencode "display_name=Recette"        # 303
for jar in "$J" "$J2"; do                                                       # deux appareils
  curl -s -o /dev/null -w '%{http_code}\n' -c "$jar" "$F/connexion" \
    --data-urlencode "email=$E" --data-urlencode "password=$P"                  # 303
done

# --- V-04.3 : un visiteur arrive sur la connexion, sans information de compte
curl -s -i "$F/compte" | grep -iE '^(HTTP|location)'     # 303, /connexion?suivant=%2Fcompte
curl -sL -o "$R" -w '%{http_code}\n' "$F/compte"         # 200
grep -cF -e "$E" -e 'action="/compte' "$R"               # 0

# --- V-04.1 : lien, informations et trois formulaires (étape 8)
curl -s -b "$J" "$F/items" | grep -c 'href="/compte"'    # 1
curl -s -b "$J" -o "$R" "$F/compte"
grep -cF "$E" "$R"; grep -cF 'Recette' "$R"              # au moins 1 chacun
grep -oE 'action="/compte/[a-z-]+"' "$R"                 # mot-de-passe, email, nom

# --- V-04.2 : raison affichée, aucun mot de passe réaffiché
refus() {
  curl -s -b "$J" -o "$R" -w '%{http_code} ' "$F$1" "${@:2}"
  echo "raison:$(grep -c 'alerte-erreur' "$R") mdp:$(grep -cF -e "$P" -e "$N" -e "$X" "$R")"
}
# (a) mot de passe (étape 7)
refus /compte/mot-de-passe -d "current_password=$X" -d "new_password=$N" \
  -d "new_password_confirmation=$N"                      # 403 raison:1 mdp:0
refus /compte/mot-de-passe -d "current_password=$P" -d "new_password=$P" \
  -d "new_password_confirmation=$P"                      # 409 raison:1 mdp:0
refus /compte/mot-de-passe -d "current_password=$P" -d "new_password=$N" \
  -d "new_password_confirmation=$X"                      # 422 raison:1 mdp:0
refus /compte/mot-de-passe -d "current_password=" -d "new_password=$N" \
  -d "new_password_confirmation=$N"                      # 422 raison:1 mdp:0
# (b) email et nom (étape 8)
refus /compte/email -d "email=autre-$E" -d "current_password=$X"      # 403 raison:1 mdp:0
refus /compte/email -d "email=pas-un-email" -d "current_password=$P"  # 422 raison:1 mdp:0
refus /compte/nom --data-urlencode "display_name=   "                 # 422 raison:1 mdp:0
# toujours connecté après ces refus
curl -s -o /dev/null -w '%{http_code}\n' -b "$J" "$F/compte"          # 200

# --- V-01.3 : retour à la connexion avec un message (à lancer en dernier)
curl -s -i -b "$J" -c "$J" "$F/compte/mot-de-passe" -d "current_password=$P" \
  -d "new_password=$N" -d "new_password_confirmation=$N" \
  | grep -iE '^(HTTP|location|set-cookie)'    # 303, /connexion?mot_de_passe=ok, Max-Age=0
curl -s -b "$J" "$F/connexion?mot_de_passe=ok" | grep -c 'Votre mot de passe est modifié'   # 1
# le second appareil est déconnecté aussi
curl -s -o /dev/null -w '%{http_code}\n' -b "$J2" "$F/compte"         # 303
rm -f "$J" "$J2" "$R"
```

### 6.2. Parcours dans le navigateur

1. Se connecter en Alice, publier un objet, ouvrir « Mon compte » : nom, email et trois
   formulaires.
2. Donner un mot de passe actuel erroné : message sur la page, champs de mot de passe vides,
   Alice reste connectée.
3. Changer le nom en «   Alice B.   » : « Alice B. » apparaît dans la liste et sur l'annonce.
4. Demander l'adresse de Bob avec d'autres majuscules : « Un compte existe déjà avec cet email ».
5. Changer d'email : Alice reste connectée, son objet est toujours là. Après déconnexion, seule la
   nouvelle adresse fonctionne.
6. Se connecter en Alice dans deux navigateurs et changer le mot de passe dans l'un : page de
   connexion avec la confirmation. Dans l'autre, ouvrir « Mon compte » : page de connexion aussi.
7. Se reconnecter : l'ancien mot de passe est refusé, le nouveau est accepté.
8. Vérifier que la métrique se calcule :

   ```bash
   docker compose exec db psql -U gearshare -d gearshare -c "SELECT count(*) FILTER (WHERE profile_updated_at >= now() - interval '1 month') AS modifies, count(*) AS total FROM users"
   ```

   Seule la **dernière** modification est connue : la mesure vaut pour le mois écoulé. Pour suivre
   l'évolution, il faut la relever chaque mois.

### 6.3. Résultat de la recette

Recette dans le navigateur faite par Asmae le 19/12/2026 : les étapes 1 à 7 de la section 6.2 sont
OK (page Mon compte, mauvais mot de passe actuel, nom avec espaces, email de Bob en minuscules et en
majuscules, changement d'email, déconnexion des deux fenêtres, ancien et nouveau mot de passe).
Aucun défaut d'affichage remarqué.

Étape 8 (requête SQL de la métrique) lancée par Claude Code le 19/12/2026 : 1 utilisateur sur 2 a
modifié son profil dans le mois (Alice), le résultat attendu.

## 7. Corrections après relecture

L'agent `relecteur` a relu la branche après l'étape 8. Il n'a trouvé aucun défaut bloquant, mais
5 défauts, tous corrigés sur cette branche, avec un commit par correction. Deux points n'étaient
pas prévus par les étapes du plan : le verrou (n° 1) et la modification de
`backend/app/core/exceptions.py` (n° 5).

| # | Défaut | Correction | Pourquoi |
|---|---|---|---|
| 1 | Une demande déjà en cours avec l'ancien mot de passe aboutissait après que le titulaire l'avait changé : un intrus pouvait prendre l'email, ou remplacer le nouveau mot de passe. | `UserRepository.verrouiller` relit le compte avec `SELECT ... FOR UPDATE` avant de vérifier le mot de passe actuel. La demande en retard est refusée (403). | Cela contredisait le but d'US-01 : reprendre le contrôle de son compte. |
| 2 | Un nom contenant le caractère NUL donnait une erreur 500 : PostgreSQL ne sait pas le stocker. | `DisplayNameUpdate` le refuse (422). | Une saisie invalide doit être refusée proprement. L'inscription a la même faiblesse : hors périmètre, notée dans la fiche (section 9). |
| 3 | Le test d'AC-02.2 serait resté vert si le changement d'email avait créé un nouveau compte. | Il vérifie aussi que l'identifiant du compte ne change pas. | Un test doit échouer quand on casse la règle qu'il protège. |
| 4 | `maxlength="80"` comptait les espaces autour du nom : un nom valide, collé avec des espaces, pouvait être coupé sans message. | Attribut retiré du formulaire « nom ». | Le backend contrôle déjà la longueur, après avoir retiré les espaces (AC-03.7). |
| 5 | Le commentaire d'`EmailDejaUtilise` ne parlait que de l'inscription. | Commentaire complété. | L'exception sert aussi au changement d'email. |

**Vérification**

- **N° 1** : deux tests, pour l'email et pour le mot de passe, sans thread et donc toujours dans le
  même ordre. Ils ouvrent de vraies transactions sur la base de test, et échouaient avant la
  correction :
  - `test_une_demande_en_cours_avec_l_ancien_mot_de_passe_est_refusee` : l'intrus lit le compte, le
    titulaire change son mot de passe, puis la demande de l'intrus continue ;
  - `test_le_compte_est_verrouille_pendant_la_verification_du_mot_de_passe` : pendant la
    vérification, une autre session ne peut pas prendre la ligne.
- **N° 2** : `test_un_nom_avec_un_caractere_nul_est_refuse`, qui échouait avant la correction.
- **N° 3** : en remplaçant le changement d'email par la création d'un nouveau compte, l'ancien test
  passait et le nouveau échoue.
- **N° 4** : la page ne contient plus l'attribut, et un nom de 80 caractères précédé d'espaces est
  transmis en entier au backend. Pas de test automatique, comme pour le reste du frontend.

```bash
docker compose run --rm backend pytest -k "demande_en_cours or verrouille or caractere_nul or ac_02_2"
docker compose run --rm backend pytest
```
