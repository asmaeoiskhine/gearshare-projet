# Plan d'implémentation : Mes réservations

**Fiche** : [fiche.md](fiche.md)
**Statut** : livré

> Ce plan décrit la feature avant les demandes et le paiement. Ce qui a changé à l'intégration dans
> `main` (statuts, boutons, messages, page d'un objet, visiteur) est dans [integration.md](integration.md).

## 1. Rappel du périmètre

- User stories couvertes par ce plan : US-01 à US-06, livrées ensemble.
- Hors plan (section 5 de la fiche) : actions sur les nouvelles pages, compteur ou résumé, pagination, filtres, recherche, export, modification des règles d'annulation et de clôture, modification ou modération des avis, date de clôture, historique d'un objet supprimé.
- **Base** : la branche part de `feature/mon-compte`, qui sera fusionnée dans `main` avant elle. Ce que cela change ici :
  - le menu contient déjà « Mon compte » pour un utilisateur connecté ;
  - la migration `053ce71f8c32` (table `users`) existe déjà, et cette feature n'en ajoute aucune ;
  - les erreurs 422 du backend ne contiennent plus `input` : le faux backend des tests du frontend doit renvoyer le même format ;
  - **point de départ : 242 tests backend verts** (vérifié le 2026-12-19), aucun test frontend.
- Si `feature/mon-compte` reçoit d'autres commits, ou une fois qu'elle est fusionnée, remettre cette branche à jour et relancer tous les tests.

## 2. Décisions retenues

Reprises de la fiche (section 7) :

- Les avis sont publics et sans auteur. Les réservations sont privées.
- Le backend calcule le statut affiché et les actions permises.
- « Aujourd'hui » est la date du jour à Paris.
- Une réservation qui ne me concerne pas répond 403. Personne ne voit l'emprunteur sur la page d'un objet.
- L'ordre va de la date de début la plus récente à la plus ancienne. Les nouvelles pages n'ont pas de pagination.

Décisions techniques prises en écrivant le plan :

- **Routes du backend** :

  | Route | Accès | Contenu |
  |---|---|---|
  | `GET /items/{id}/creneaux` | connecté | `id`, `date_debut`, `date_fin`, `statut`, `peut_annuler`, `peut_cloturer`, `peut_laisser_avis` |
  | `GET /items/{id}/avis` | public | `note`, `commentaire`, `date_avis` |
  | `GET /items/{id}/actions` (étape 12) | connecté | `peut_reserver` |
  | `GET /reservations/prets` | connecté | une entrée par objet (`item` : `id`, `titre`), avec ses `prets` : `id`, dates, `statut`, `emprunteur` (nom affiché), `avis` (`note`, `commentaire`) ou `null` |
  | `GET /reservations/emprunts` | connecté | `id`, `item` (`id`, `titre`), `proprietaire` (nom affiché), dates, `statut`, `avis` ou `null` |

  `/prets` et `/emprunts` se déclarent **avant** `/{reservation_id}`. Sinon FastAPI lit « prets » comme un entier et répond 422.
- **Pages du frontend** : `/mes-reservations`, `/mes-reservations/prets`, `/mes-reservations/emprunts`.
- **Statuts** : l'API renvoie les codes `a_venir`, `en_cours`, `a_cloturer`, `terminee`, `annulee`. Les libellés français sont dans un seul dictionnaire, `frontend/app/templating.py`.
- **`ReservationRead` ne change pas** : il garde le statut stocké (`active`, etc.) et `borrower_id`. Ce schéma n'est renvoyé qu'aux personnes concernées, et plus aucune page n'affichera `GET /reservations`.
- **Règles écrites une seule fois** : `verifier_annulation`, `verifier_cloture` et `verifier_avis` lèvent `AccesRefuse` puis `ConflitMetier`, dans l'ordre actuel. `verifier_reservation` (étape 12) suit le même principe, mais ne lève que `ConflitMetier` : réserver son propre objet a toujours été un conflit (409), pas un manque de droits. Les actions les appellent. Les booléens `peut_...` s'obtiennent en appelant les mêmes fonctions et en interceptant `DomainError`.
- **Date du jour** : `date_a_paris(instant)` est une fonction pure. `get_aujourdhui()`, sans paramètre, est une dépendance FastAPI. Les services reçoivent `aujourdhui: date`. Les tests la remplacent avec `dependency_overrides`, comme `get_db`.
- **Fuseau** : `zoneinfo`, dans la bibliothèque standard. Vérifié le 2026-12-19 dans le conteneur
  du backend : `Europe/Paris` est disponible, aucune dépendance à ajouter. L'étape 2 garde ce
  contrôle, car l'image de base peut changer.
- **Date d'un avis** : convertie à l'heure de Paris par le backend. Un avis laissé à 0 h 30 ne doit pas porter la date de la veille.
- **À dates égales**, l'identifiant le plus grand passe en premier.
- **Pas de plafond** sur les créneaux, les prêts, les emprunts et les avis. Pour les créneaux, un vieux prêt « à clôturer » doit rester visible : ses boutons n'existent que sur cette page.
- **Message de refus** : « Cette réservation est déjà clôturée ou annulée. » remplace, sur la page d'un objet, « Cette réservation est déjà annulée. » et « Seul un prêt en cours peut être clôturé. ». Ces deux messages ne correspondent plus aux statuts affichés. Ceux du backend ne changent pas : la page ne les montre pas.
- **N+1** : relations chargées par `selectinload`. Les tests comparent le nombre de requêtes pour 2 et pour 10 réservations, avec des objets et des personnes différents.

**Autres réponses de l'API examinées :**

| Réponse | Risque | Décision |
|---|---|---|
| `PATCH /reservations/{id}` | contient `borrower_id` | Rien à changer : un tiers reçoit 403 avant |
| `POST /reservations/{id}/avis` | contient `reservation_id` | Rien à changer : seul l'auteur reçoit cette réponse |
| `AvisRead` | `reservation_id` relierait un avis à un créneau | Ne pas le réutiliser pour les avis publics : nouveau schéma |
| `GET /items`, `GET /items/{id}` | aucun emprunteur ni réservation | Rien à changer |
| `POST /reservations` (409 « créneau déjà réservé ») | révèle qu'un créneau est pris | Rien à changer : déjà visible dans les créneaux |

**Tests :**

- Les tests backend vont dans `backend/tests/test_feature_mes_reservations.py`.
- `test_feature_avis.py` et `test_feature_mon_compte.py` contiennent déjà des `test_ac_...` pour d'autres fiches. Les commandes ciblent donc le **fichier**, car `-k ac_02` seul mélangerait les features.
- Le frontend n'a aucun test aujourd'hui. L'étape 1 ajoute `pytest`.
- **Justification de cette dépendance** :
  - la plupart des critères portent sur l'affichage (boutons, libellés, messages, absence d'un nom) ; sans elle, ils ne seraient vérifiés qu'à la main, à chaque changement ;
  - elle sert seulement aux tests : aucun fichier de `frontend/app/` ne l'importe ;
  - c'est la seule ajoutée, déjà utilisée par le backend dans la même version ; `TestClient` s'appuie sur `httpx`, déjà présent.

## 3. Étapes

L'ordre va de la base vers le frontend, avec une exception voulue. La restriction de `GET /reservations` (étape 8) vient après le changement de la page d'un objet (étape 7). Avant cela, la page perdrait les créneaux des autres. Aucune étape ne dépend d'une étape suivante.

La fuite reste donc ouverte sur la branche jusqu'à l'étape 8. **Décidé : la branche n'est fusionnée qu'une fois complète**, après l'étape 12 et la recette.

### Étape 1 : Prérequis, pouvoir tester l'affichage du frontend

- **Objectif** : lancer pytest sur les pages du frontend, sans backend.
- **Fichiers touchés** :
  - `frontend/requirements.txt` (`pytest==8.3.3`, même version que le backend)
  - `frontend/pytest.ini`, `frontend/tests/__init__.py`, `frontend/tests/conftest.py`, `frontend/tests/test_page_objet.py` (nouveaux)
  - `docker-compose.yml` (monter `frontend/tests` et `frontend/pytest.ini`, comme pour le backend)
  - `AGENTS.md` (commande et dossier des tests)
- **Changements** :
  - La fixture `faux_backend` remplace le client HTTP de `api_client` par un `httpx.Client` avec `httpx.MockTransport`. Les vraies méthodes d'`api_client.py` sont donc exécutées (adresse, jeton).
  - Un appel non prévu fait échouer le test.
  - Fixtures `visiteur` (sans cookie) et `connecte` (avec cookie).
  - `pytest` est placé sous un commentaire « tests seulement » dans `requirements.txt`. Justification en section 2.
- **Tests à écrire** : `test_ac_04_8_un_visiteur_voit_l_objet_sans_creneau` (déjà vrai aujourd'hui). Il vérifie aussi que le frontend ne demande aucun créneau.
- **Critères couverts** : AC-04.8 (affichage)
- **Vérification** :

  ```bash
  docker compose build frontend
  docker compose run --rm --no-deps frontend pytest
  ```

### Étape 2 : Règles, statut affiché et date de Paris

- **Objectif** : réunir les règles à un seul endroit, sans changer le comportement de l'API.
- **Fichiers touchés** :
  - `backend/app/core/horloge.py` (nouveau : `date_a_paris`, `get_aujourdhui`)
  - `backend/app/services/regles_reservation.py` (nouveau)
  - `backend/app/services/reservation.py`, `backend/app/services/avis.py`
  - `backend/app/api/deps.py` (`Aujourdhui`)
  - `backend/tests/conftest.py` (fixture `aujourdhui`, fixée au 2026-09-03)
  - `backend/tests/test_regles_reservation.py`, `backend/tests/test_feature_mes_reservations.py` (nouveaux)
- **Changements** :
  - `regles_reservation.py` contient `est_concerne`, les trois fonctions `verifier_...`, `est_permis` et `statut_affiche(reservation, aujourdhui)`.
  - `annuler`, `terminer` et `laisser_avis` appellent ces fonctions. Les messages et les codes ne changent pas.
  - `verifier_avis` reçoit l'avis existant en paramètre. `AvisService` continue de le chercher avec `get_by_reservation`. S'il lisait `reservation.avis`, le test existant des deux envois simultanés resterait vert sans plus tester la course.
- **Tests à écrire** :
  - `test_statut_affiche` : veille du début, jour du début, jour de fin, lendemain de la fin, clôturée et annulée à toute date.
  - `test_date_a_paris` : été, hiver, juste avant et juste après minuit.
  - `test_ac_05_7_un_second_avis_est_refuse_et_le_premier_inchange`
  - `test_ac_05_8_une_action_non_permise_est_refusee_et_rien_ne_change` : Carol (annuler, clôturer, avis), Bob (clôturer), Alice (avis).
  - `test_ac_05_9_une_note_invalide_ne_cree_aucun_avis` : 0, 6, 3.5 et `"3,5"`.
- **Critères couverts** : AC-05.7, AC-05.8, AC-05.9 (refus côté backend)
- **Vérification** :

  ```bash
  docker compose run --rm --no-deps backend python -c "from zoneinfo import ZoneInfo; print(ZoneInfo('Europe/Paris'))"
  docker compose run --rm backend pytest tests/test_regles_reservation.py tests/test_feature_mes_reservations.py
  docker compose run --rm backend pytest        # les 242 tests de départ restent verts, aucun n'est modifié
  ```

### Étape 3 : API, les créneaux d'un objet

- **Objectif** : `GET /items/{id}/creneaux` donne les créneaux sans identité, avec les actions permises.
- **Fichiers touchés** :
  - `backend/app/schemas/reservation.py` (`CreneauRead`)
  - `backend/app/repositories/reservation.py`, `backend/app/services/reservation.py`
  - `backend/app/routers/items.py`
  - `backend/tests/test_feature_mes_reservations.py`
- **Changements** :
  - 401 sans jeton, 404 si l'objet n'existe pas, aucune limite.
  - `selectinload` de l'objet et de l'avis, nécessaires aux règles.
  - `peut_laisser_avis` vaut `false` pour tout autre que l'emprunteur, avec ou sans avis. Il ne révèle donc pas aux autres quel créneau a été noté.
- **Tests à écrire** :
  - `test_ac_04_5_un_anonyme_n_obtient_pas_les_creneaux`
  - `test_ac_04_6_les_creneaux_ne_revelent_pas_l_emprunteur` : liste **exacte** des champs, pour Carol.
  - `test_ac_04_7_le_proprietaire_ne_voit_pas_non_plus_l_emprunteur`
  - `test_ac_04_9_plus_de_100_creneaux_du_plus_recent_au_plus_ancien`
  - `test_ac_05_1_...` à `test_ac_05_7_...` : les trois booléens selon la personne et le statut.
  - `test_ac_06_6_les_creneaux_n_indiquent_pas_l_avis`
  - `test_creneaux_d_un_objet_inconnu_renvoie_404` et `test_creneaux_sans_n_plus_1`
- **Critères couverts** : AC-04.5 (créneaux), AC-04.6, AC-04.7, AC-04.9, AC-05.1 à AC-05.7, AC-06.6 (données)
- **Vérification** :

  ```bash
  docker compose run --rm backend pytest tests/test_feature_mes_reservations.py -k "ac_04 or ac_05 or ac_06 or creneaux"
  ```

### Étape 4 : API, les avis publics d'un objet

- **Objectif** : `GET /items/{id}/avis` donne tous les avis, sans auteur ni réservation.
- **Fichiers touchés** :
  - `backend/app/schemas/avis.py` (`AvisPublicRead`)
  - `backend/app/repositories/avis.py`, `backend/app/services/avis.py`
  - `backend/app/routers/avis.py` (`AvisService` reçoit aussi `ItemRepository`), `backend/app/routers/items.py`
  - `backend/tests/test_feature_mes_reservations.py`
- **Changements** :
  - Route publique, tri par `created_at` puis `id` décroissants, 404 si l'objet n'existe pas.
  - Dans les tests, donner `created_at` explicitement : `now()` est constant dans une transaction.
- **Tests à écrire** :
  - `test_ac_06_1_un_anonyme_lit_note_commentaire_et_date` : avec un avis laissé peu après minuit à Paris.
  - `test_ac_06_2_un_avis_public_ne_contient_ni_auteur_ni_reservation` : champs exacts.
  - `test_ac_06_3_tous_les_avis_du_plus_recent_au_plus_ancien`
  - `test_ac_06_4_un_avis_sans_commentaire`
  - `test_ac_06_5_un_objet_sans_avis_renvoie_une_liste_vide`
  - `test_ac_06_7_les_avis_d_un_autre_objet_n_apparaissent_pas`
  - `test_ac_06_9_les_avis_d_un_objet_inconnu_renvoient_404`
- **Critères couverts** : AC-06.1 à AC-06.5, AC-06.7, AC-06.9 (données)
- **Vérification** :

  ```bash
  docker compose run --rm backend pytest tests/test_feature_mes_reservations.py -k ac_06
  ```

### Étape 5 : API, mes prêts

- **Objectif** : `GET /reservations/prets` renvoie mes objets prêtés et toutes leurs réservations.
- **Fichiers touchés** :
  - `backend/app/schemas/avis.py` (avis avec note et commentaire), `backend/app/schemas/reservation.py`
  - `backend/app/repositories/reservation.py`, `backend/app/services/reservation.py`
  - `backend/app/routers/reservations.py`
  - `backend/tests/test_feature_mes_reservations.py`
- **Changements** :
  - Une requête triée du plus récent au plus ancien. Le service regroupe par objet en gardant l'ordre d'apparition, ce qui classe aussi les objets.
  - `selectinload` de l'objet, de l'emprunteur et de l'avis.
- **Tests à écrire** :
  - `test_ac_02_1_chaque_objet_une_fois_avec_ses_reservations`
  - `test_ac_02_2_tous_les_statuts_sont_renvoyes`
  - `test_ac_02_3_l_avis_avec_son_commentaire_ou_rien`
  - `test_ac_02_4_un_objet_jamais_reserve_est_absent`
  - `test_ac_02_5_ordre_des_reservations_et_des_objets`
  - `test_ac_02_6_sans_pret_la_liste_est_vide`
  - `test_ac_02_8_les_prets_des_autres_sont_absents`
  - `test_ac_02_9_plus_de_100_prets_sans_coupure`
  - `test_mes_prets_anonyme_renvoie_401` et `test_mes_prets_sans_n_plus_1`
- **Critères couverts** : AC-02.1 à AC-02.6, AC-02.8, AC-02.9 (données)
- **Vérification** :

  ```bash
  docker compose run --rm backend pytest tests/test_feature_mes_reservations.py -k "ac_02 or mes_prets"
  ```

### Étape 6 : API, mes emprunts

- **Objectif** : `GET /reservations/emprunts` renvoie toutes mes réservations.
- **Fichiers touchés** : les mêmes qu'à l'étape 5, sauf `schemas/avis.py`.
- **Changements** : `selectinload` de l'objet puis de son propriétaire, et de l'avis.
- **Tests à écrire** :
  - `test_ac_03_1_objet_proprietaire_dates_et_statut`
  - `test_ac_03_2_tous_les_statuts_sont_renvoyes`
  - `test_ac_03_3_debut_ou_fin_aujourd_hui_est_en_cours`
  - `test_ac_03_4_finie_hier_est_a_cloturer`
  - `test_ac_03_5_mon_avis_avec_son_commentaire_ou_rien`
  - `test_ac_03_6_de_la_plus_recente_a_la_plus_ancienne`
  - `test_ac_03_7_sans_emprunt_la_liste_est_vide`
  - `test_ac_03_9_les_emprunts_des_autres_sont_absents`
  - `test_ac_03_10_plus_de_100_emprunts_sans_coupure`
  - `test_mes_emprunts_anonyme_renvoie_401` et `test_mes_emprunts_sans_n_plus_1`
- **Critères couverts** : AC-03.1 à AC-03.7, AC-03.9, AC-03.10 (données)
- **Vérification** :

  ```bash
  docker compose run --rm backend pytest tests/test_feature_mes_reservations.py -k "ac_03 or mes_emprunts"
  ```

### Étape 7 : Frontend, créneaux et actions sur la page d'un objet

- **Objectif** : la page utilise `/creneaux` et ne propose que les actions permises.
- **Fichiers touchés** :
  - `frontend/app/api_client.py` (`list_creneaux` remplace `list_reservations`)
  - `frontend/app/routers/items.py`, `frontend/app/templating.py` (libellés)
  - `frontend/app/templates/items/detail.html`
  - `frontend/tests/test_page_objet.py`
- **Changements** :
  - Colonne « Avis » retirée, libellés français, boutons et formulaire selon les booléens `peut_...`.
  - Phrase « Votre avis sera public, sans votre nom » dans le formulaire.
  - « Cette réservation est déjà clôturée ou annulée. » quand une annulation ou une clôture arrive trop tard.
- **Tests à écrire** (frontend) :
  - `test_ac_04_6_la_page_n_affiche_pas_l_emprunteur` et `test_ac_04_7_...` : le faux backend ajoute un nom en trop, la page ne l'affiche pas.
  - `test_ac_04_9_la_page_affiche_tous_les_creneaux_dans_l_ordre_recu`
  - `test_ac_05_1_...` à `test_ac_05_7_...` : présence ou absence des boutons et du formulaire.
  - `test_ac_05_9_la_page_affiche_l_erreur_et_la_saisie`
  - `test_ac_06_6_le_tableau_des_creneaux_n_a_pas_de_colonne_avis`
  - `test_les_cinq_libelles_de_statut`
  - `test_message_reservation_deja_cloturee_ou_annulee` : après une annulation refusée, puis après une clôture refusée.
- **Critères couverts** : AC-04.6, AC-04.7, AC-04.9, AC-05.1 à AC-05.7, AC-05.9, AC-06.6 (affichage)
- **Vérification** :

  ```bash
  docker compose run --rm --no-deps frontend pytest tests/test_page_objet.py
  grep -rn "list_reservations" frontend/app    # aucun résultat
  ```

### Étape 8 : Fermer la fuite sur la liste et le détail

- **Objectif** : `GET /reservations` et `GET /reservations/{id}` sont limités à l'emprunteur et au propriétaire.
- **Fichiers touchés** :
  - `backend/app/repositories/reservation.py`, `backend/app/services/reservation.py`, `backend/app/routers/reservations.py`
  - `backend/tests/test_feature_mes_reservations.py`, `backend/tests/test_autorisations.py`
- **Changements** :
  - Liste : jointure sur l'objet et filtre « emprunteur ou propriétaire ». Les paramètres `item_id`, `skip` et `limit` restent.
  - Détail : nouvelle méthode `consulter`, 404 puis 403 avec `est_concerne`. L'ancien `get` devient privé, pour qu'aucune lecture non contrôlée ne reste publique dans le service.
  - Le filtre SQL et `est_concerne` expriment la même règle sous deux formes. Un test vérifie qu'ils donnent le même résultat.
- **Tests existants** :

  | Fichier | Ce qui change | Pourquoi |
  |---|---|---|
  | `test_autorisations.py` | Docstring de la matrice. Carol ajoutée aux deux tests de lecture : liste 200 et vide, détail 403. Le test du détail est renommé | Le contrat change. Les cas actuels (Alice et Bob) restent vrais |
  | `test_reservations.py` | Rien | Bob n'y lit que ses propres réservations |
  | `test_feature_avis.py` | Rien d'obligatoire | Bob y est toujours l'emprunteur. La jointure garde le total attendu de 3 SELECT |

- **Tests à écrire** :
  - `test_ac_04_1_la_liste_ne_contient_que_mes_reservations`
  - `test_ac_04_2_l_emprunteur_et_le_proprietaire_voient_le_detail`
  - `test_ac_04_3_un_tiers_est_refuse_sans_rien_apprendre` : 403 et corps réduit à `detail`.
  - `test_ac_04_4_une_reservation_inconnue_renvoie_404`
  - `test_ac_04_5_un_anonyme_n_obtient_ni_la_liste_ni_le_detail`
  - `test_la_liste_et_le_detail_appliquent_la_meme_regle`
  - `test_aucune_lecture_ouverte_a_un_tiers_ne_revele_l_emprunteur` : `/items`, `/items/{id}`, ses avis et ses créneaux.
- **Critères couverts** : AC-04.1 à AC-04.5
- **Vérification** :

  ```bash
  docker compose run --rm backend pytest tests/test_feature_mes_reservations.py -k ac_04
  docker compose run --rm backend pytest
  docker compose run --rm --no-deps frontend pytest
  ```

### Étape 9 : Frontend, section « Avis »

- **Objectif** : tout le monde lit les avis sur la page d'un objet.
- **Fichiers touchés** : `frontend/app/api_client.py` (`list_avis`), `frontend/app/routers/items.py`, `frontend/app/templates/items/detail.html`, `frontend/tests/test_page_objet.py`.
- **Changements** : section affichée avec ou sans connexion. Sans avis : « Cet objet n'a pas encore d'avis. » La moyenne en haut de page reste.
- **Tests à écrire** (frontend) :
  - `test_ac_06_1_...` à `test_ac_06_5_...`
  - `test_ac_06_7_la_page_demande_les_avis_de_cet_objet`
  - `test_ac_06_8_le_html_d_un_commentaire_est_affiche_comme_du_texte`
  - `test_ac_06_9_un_objet_inconnu_affiche_une_page_introuvable`
- **Critères couverts** : AC-06.1 à AC-06.5, AC-06.7 à AC-06.9 (affichage)
- **Vérification** :

  ```bash
  docker compose run --rm --no-deps frontend pytest tests/test_page_objet.py -k ac_06
  ```

### Étape 10 : Frontend, pages « Mes prêts » et « Mes emprunts »

- **Objectif** : les deux pages fonctionnent par leur adresse.
- **Fichiers touchés** :
  - `frontend/app/api_client.py` (`list_prets`, `list_emprunts`)
  - `frontend/app/routers/mes_reservations.py` (nouveau), `frontend/app/main.py`
  - `frontend/app/templates/mes_reservations/prets.html`, `emprunts.html` (nouveaux)
  - `frontend/tests/test_mes_reservations.py` (nouveau)
- **Changements** : pages en lecture seule, avec un lien vers chaque objet. Sans jeton, le backend répond 401 et le gestionnaire existant renvoie vers la connexion.
- **Tests à écrire** (frontend) :
  - `test_ac_02_1_...` à `test_ac_02_9_...` et `test_ac_03_1_...` à `test_ac_03_10_...`, chacun sur le HTML rendu.
  - Pour AC-02.7 et AC-03.8, chercher les formulaires vers `/reservations/` : le menu contient déjà celui de déconnexion.
  - `test_ac_06_8_...` sur les deux pages.
- **Critères couverts** : US-02, US-03 et AC-06.8 (affichage)
- **Vérification** :

  ```bash
  docker compose run --rm --no-deps frontend pytest tests/test_mes_reservations.py
  ```

### Étape 11 : Frontend, « Mes réservations » et menu

- **Objectif** : une entrée unique vers les deux pages.
- **Fichiers touchés** : `frontend/app/routers/mes_reservations.py`, `frontend/app/templates/mes_reservations/index.html` (nouveau), `frontend/app/templates/base.html`, `frontend/tests/test_mes_reservations.py`.
- **Changements** :
  - Lien « Mes réservations » ajouté dans `base.html` entre « Objets » et « Mon compte », dans le bloc déjà réservé aux utilisateurs connectés (cookie présent). « Mon compte » ne change pas.
  - La page d'entrée n'appelle pas l'API. Sans cookie, sa route lève donc elle-même `ApiError(401, ...)`, traitée par le gestionnaire existant.
  - Avec un cookie invalide, elle montre seulement les deux liens, et chacun mène à la connexion.
- **Tests à écrire** (frontend) :
  - `test_ac_01_1_le_menu_mene_aux_deux_pages` : il vérifie aussi que « Mon compte » est toujours dans le menu.
  - `test_ac_01_2_le_lien_est_absent_pour_un_visiteur`
  - `test_ac_01_3_la_connexion_ramene_a_la_page_demandee` : les trois adresses.
- **Critères couverts** : AC-01.1 à AC-01.3
- **Vérification** :

  ```bash
  docker compose run --rm --no-deps frontend pytest
  docker compose run --rm backend pytest
  ```

  Puis la recette de la section 6.

### Étape 12 : Ne proposer la réservation que si elle est permise (ajoutée après la recette)

- **Objectif** : le backend indique si l'utilisateur peut réserver l'objet, et la page n'affiche le formulaire que dans ce cas.
- **Défaut trouvé** : la page montre le formulaire « Réserver » à tout le monde. Le propriétaire le remplit, puis le backend refuse. C'est pareil pour un objet indisponible.
- **Fichiers touchés** :
  - `backend/app/services/regles_reservation.py`, `backend/app/services/reservation.py`
  - `backend/app/schemas/item.py`, `backend/app/routers/items.py`
  - `backend/tests/test_feature_mes_reservations.py`, `backend/tests/test_autorisations.py` (tableau des droits)
  - `frontend/app/api_client.py`, `frontend/app/routers/items.py`, `frontend/app/templates/items/detail.html`
  - `frontend/tests/test_page_objet.py`
- **Changements** :
  - `verifier_reservation(item, user_id)` reprend les deux règles de `creer` qui ne dépendent pas des dates : pas son propre objet, puis objet disponible. `creer` l'appelle. Les messages et les codes ne changent pas. Le chevauchement reste dans `creer`, car il dépend des dates.
  - Nouvelle route `GET /items/{id}/actions` (connecté) : `{"peut_reserver": true}` ou `false`, calculé avec `est_permis`. 401 sans jeton, 404 si l'objet n'existe pas. `GET /items/{id}` ne change pas : il est public et ne sait pas qui le demande.
  - La page cache le titre « Réserver » et le formulaire si `peut_reserver` est faux (*modifié après relecture : le titre reste s'il y a une erreur, voir section 7*). Les messages d'erreur restent **hors** de cette condition : si l'objet devient indisponible pendant la saisie, l'utilisateur doit voir pourquoi sa demande est refusée.
  - Pour un visiteur, la page n'appelle pas cette route et ne change pas.
- **Tests à écrire** :
  - Backend : `test_ac_05_10_le_proprietaire_ne_peut_pas_reserver_son_objet` (Alice `false`, Bob et Carol `true`, puis réservation d'Alice refusée et rien en base), `test_ac_05_11_un_objet_indisponible_ne_peut_pas_etre_reserve`, `test_actions_d_un_objet_anonyme_401_et_inconnu_404`.
  - Frontend : `test_ac_05_10_pas_de_formulaire_de_reservation_si_non_permis`, `test_ac_05_10_formulaire_de_reservation_si_permis`, `test_ac_05_11_objet_indisponible_sans_formulaire`, `test_le_refus_reste_affiche_sans_le_formulaire`, `test_un_visiteur_garde_le_formulaire_de_reservation`.
  - La fixture `velo` du frontend répond aussi à `/items/7/actions`. Aucun test existant ne change de résultat attendu.
- **Critères couverts** : AC-05.10, AC-05.11
- **Vérification** : tous les tests, puis les nouveaux tests sur une copie cassée du code (règle du propriétaire retirée, condition de la page retirée).

  ```bash
  docker compose run --rm backend pytest
  docker compose run --rm --no-deps frontend pytest
  ```

## 4. Traçabilité critères → tests

- **Backend** prouve les données et les refus. **Frontend** prouve le HTML rendu, avec un faux backend. Aucun des deux ne prouve l'ensemble : c'est le rôle de la **recette** (R1 à R10, section 6).
- « – » : ce niveau ne s'applique pas au critère.
- Les noms ci-dessous sont abrégés après le numéro. Les noms complets sont dans les étapes ou se fixent à l'écriture.

| Critère | Test backend | Test frontend | Recette | Étapes |
|---|---|---|---|---|
| AC-01.1 | – | `test_ac_01_1_le_menu_mene_aux_deux_pages` | R1 | 11 |
| AC-01.2 | – | `test_ac_01_2_le_lien_est_absent_pour_un_visiteur` | R1 | 11 |
| AC-01.3 | `test_mes_prets_anonyme_renvoie_401`, `test_mes_emprunts_anonyme_renvoie_401` | `test_ac_01_3_la_connexion_ramene_a_la_page_demandee` | R1 | 5, 6, 11 |
| AC-02.1 | `test_ac_02_1_chaque_objet_une_fois...` | `test_ac_02_1_objets_emprunteurs_dates_statuts` | R8 | 5, 10 |
| AC-02.2 | `test_ac_02_2_tous_les_statuts...` | `test_ac_02_2_les_huit_libelles` | R8 | 5, 10 |
| AC-02.3 | `test_ac_02_3_l_avis_avec_son_commentaire...` | `test_ac_02_3_avis_affiche_ou_absent` | R8 | 5, 10 |
| AC-02.4 | `test_ac_02_4_un_objet_jamais_reserve...` | `test_ac_02_4_seuls_les_objets_recus_sont_affiches` | R8 | 5, 10 |
| AC-02.5 | `test_ac_02_5_ordre_des_reservations...` | `test_ac_02_5_la_page_garde_l_ordre` | R8 | 5, 10 |
| AC-02.6 | `test_ac_02_6_sans_pret...` | `test_ac_02_6_message_aucun_pret` | R2 | 5, 10 |
| AC-02.7 | – | `test_ac_02_7_lien_vers_l_objet_et_aucune_action` | R8 | 10 |
| AC-02.8 | `test_ac_02_8_les_prets_des_autres...` | `test_ac_02_8_la_page_envoie_le_jeton_de_l_utilisateur` | R10 | 5, 10 |
| AC-02.9 | `test_ac_02_9_plus_de_100_prets...` | `test_ac_02_9_plus_de_100_lignes` | – | 5, 10 |
| AC-03.1 | `test_ac_03_1_objet_proprietaire...` | `test_ac_03_1_objet_proprietaire_dates_statut` | R9 | 6, 10 |
| AC-03.2 | `test_ac_03_2_tous_les_statuts...` | `test_ac_03_2_les_huit_libelles` | R9 | 6, 10 |
| AC-03.3 | `test_ac_03_3_debut_ou_fin_aujourd_hui...` | `test_ac_03_3_libelle_en_cours` | R9 | 6, 10 |
| AC-03.4 | `test_ac_03_4_finie_hier...` | `test_ac_03_4_libelle_a_cloturer` | R9 | 6, 10 |
| AC-03.5 | `test_ac_03_5_mon_avis...` | `test_ac_03_5_avis_affiche_ou_absent` | R9 | 6, 10 |
| AC-03.6 | `test_ac_03_6_de_la_plus_recente...` | `test_ac_03_6_la_page_garde_l_ordre` | R9 | 6, 10 |
| AC-03.7 | `test_ac_03_7_sans_emprunt...` | `test_ac_03_7_message_aucun_emprunt` | R2 | 6, 10 |
| AC-03.8 | – | `test_ac_03_8_lien_vers_l_objet_et_aucune_action` | R9 | 10 |
| AC-03.9 | `test_ac_03_9_les_emprunts_des_autres...` | `test_ac_03_9_la_page_envoie_le_jeton_de_l_utilisateur` | R10 | 6, 10 |
| AC-03.10 | `test_ac_03_10_plus_de_100_emprunts...` | `test_ac_03_10_plus_de_100_lignes` | – | 6, 10 |
| AC-04.1 | `test_ac_04_1_la_liste_ne_contient...` | – | – | 8 |
| AC-04.2 | `test_ac_04_2_l_emprunteur_et_le_proprietaire...` | – | – | 8 |
| AC-04.3 | `test_ac_04_3_un_tiers_est_refuse...` | – | R5 | 8 |
| AC-04.4 | `test_ac_04_4_une_reservation_inconnue...` | – | – | 8 |
| AC-04.5 | `test_ac_04_5_...` (créneaux, puis liste et détail) | – | – | 3, 8 |
| AC-04.6 | `test_ac_04_6_les_creneaux_ne_revelent_pas...` | `test_ac_04_6_la_page_n_affiche_pas_l_emprunteur` | R5 | 3, 7 |
| AC-04.7 | `test_ac_04_7_le_proprietaire_ne_voit_pas...` | `test_ac_04_7_la_page_du_proprietaire_sans_emprunteur` | R4 | 3, 7 |
| AC-04.8 | `test_ac_04_5_un_anonyme_n_obtient_pas_les_creneaux` (refus) | `test_ac_04_8_un_visiteur_voit_l_objet_sans_creneau` | R7 | 1, 3 |
| AC-04.9 | `test_ac_04_9_plus_de_100_creneaux...` | `test_ac_04_9_la_page_affiche_tous_les_creneaux...` | – | 3, 7 |
| AC-05.1 | `test_ac_05_1_le_proprietaire_peut_annuler_et_cloturer` | `test_ac_05_1_les_deux_boutons` | R4 | 3, 7 |
| AC-05.2 | `test_ac_05_2_l_emprunteur_peut_seulement_annuler_avant_le_debut` | `test_ac_05_2_annuler_sans_cloturer` | R3 | 3, 7 |
| AC-05.3 | `test_ac_05_3_un_tiers_ne_peut_rien` | `test_ac_05_3_aucun_bouton` | R5 | 3, 7 |
| AC-05.4 | `test_ac_05_4_terminee_ou_annulee_sans_action` | `test_ac_05_4_aucun_bouton` | R4 | 3, 7 |
| AC-05.5 | `test_ac_05_5_l_emprunteur_peut_laisser_un_avis` | `test_ac_05_5_formulaire_et_phrase` | R6 | 3, 7 |
| AC-05.6 | `test_ac_05_6_les_autres_ne_peuvent_pas_laisser_d_avis` | `test_ac_05_6_pas_de_formulaire` | R4, R5 | 3, 7 |
| AC-05.7 | `test_ac_05_7_un_second_avis_est_refuse...`, `test_ac_05_7_avis_plus_permis` | `test_ac_05_7_formulaire_retire` | R6 | 2, 3, 7 |
| AC-05.8 | `test_ac_05_8_une_action_non_permise...` | – | R5 | 2 |
| AC-05.9 | `test_ac_05_9_une_note_invalide...` | `test_ac_05_9_la_page_affiche_l_erreur_et_la_saisie` | R6 | 2, 7 |
| AC-05.10 | `test_ac_05_10_le_proprietaire_ne_peut_pas...` | `test_ac_05_10_pas_de_formulaire_de_reservation...`, `test_ac_05_10_formulaire_de_reservation_si_permis` | R4 | 12 |
| AC-05.11 | `test_ac_05_11_un_objet_indisponible...` | `test_ac_05_11_objet_indisponible_sans_formulaire` | R2 | 12 |
| AC-06.1 | `test_ac_06_1_un_anonyme_lit...` | `test_ac_06_1_section_avis_pour_un_visiteur` | R7 | 4, 9 |
| AC-06.2 | `test_ac_06_2_un_avis_public_ne_contient...` | `test_ac_06_2_ni_auteur_ni_dates_du_pret` (connecté ou non) | R7 | 4, 9 |
| AC-06.3 | `test_ac_06_3_tous_les_avis...` | `test_ac_06_3_la_page_garde_l_ordre` | – | 4, 9 |
| AC-06.4 | `test_ac_06_4_un_avis_sans_commentaire` | `test_ac_06_4_note_et_date_seules` | – | 4, 9 |
| AC-06.5 | `test_ac_06_5_un_objet_sans_avis...` | `test_ac_06_5_message_sans_avis` | R7 | 4, 9 |
| AC-06.6 | `test_ac_06_6_les_creneaux_n_indiquent_pas...` | `test_ac_06_6_les_creneaux_n_affichent_pas_l_avis` | R5 | 3, 7 |
| AC-06.7 | `test_ac_06_7_les_avis_d_un_autre_objet...` | `test_ac_06_7_la_page_demande_les_avis_de_cet_objet` | R7 | 4, 9 |
| AC-06.8 | – | `test_ac_06_8_...` (page objet, prêts, emprunts) | R7, R8, R9 | 9, 10 |
| AC-06.9 | `test_ac_06_9_les_avis_d_un_objet_inconnu...` | `test_ac_06_9_un_objet_inconnu...` | – | 4, 9 |

## 5. Migration et retour arrière

- **Aucune migration** : ni table, ni colonne, ni contrainte. La dernière reste `053ce71f8c32`, de Mon compte. Les index utiles existent déjà (`owner_id`, `borrower_id`, `item_id`).
- Pour annuler la feature : revenir sur la pull request entière, backend et frontend **ensemble**, car le contrat de l'API change. Aucune donnée n'est perdue. Les commentaires redeviennent invisibles, mais la fuite est rouverte.
- Pour corriger un problème d'affichage seul, ne pas annuler l'étape 8.

## 6. Recette manuelle

Comptes : Alice (prêteuse), Bob (emprunteur), Carol (tiers), et un visiteur en navigation privée. Les dates passées sont acceptées par le formulaire de réservation.

Avant la mise en service, noter la valeur de départ de la métrique :

```sql
SELECT count(a.id) AS avis, count(*) AS prets_termines
FROM reservations r LEFT JOIN avis a ON a.reservation_id = r.id
WHERE r.statut = 'terminee';
```

- **R1.** Visiteur : pas de lien « Mes réservations ». Ouvrir les trois adresses directement : connexion, puis arrivée sur la page demandée. Connecté : le menu mène aux deux pages.
- **R2.** Alice, avant tout prêt : messages « aucun prêt » et « aucun emprunt ». Elle publie trois objets, dont le troisième sans cocher « Disponible ». Sur la page de celui-ci, ni Alice ni Bob ne voient le formulaire pour le réserver ; un visiteur non plus : la page indique que l'objet n'est pas disponible.
- **R3.** Bob réserve deux objets d'Alice : un créneau futur, un qui commence aujourd'hui, un qui finit aujourd'hui, et trois passés, dont un fini hier. Elles sont « En attente », et Bob voit seulement « Retirer la demande ». Alice les accepte : elles passent à « Paiement requis ». Bob les paie avec une carte de test (clés Stripe et `stripe listen` nécessaires, voir le [plan du paiement](../paiement-stripe/plan.md)). Les statuts suivent alors les dates. Bob voit « Annuler » seulement sur le créneau futur (US-06 de [supprimer-compte](../supprimer-compte/fiche.md)), et jamais « Clôturer le prêt ».
- **R4.** Sur les réservations payées, Alice voit « Annuler » et « Clôturer le prêt », sans le nom de Bob. Elle annule le créneau futur et clôture deux prêts passés, pas celui fini hier. Les boutons de ces créneaux disparaissent, et elle ne voit ni formulaire d'avis, ni formulaire pour réserver son propre objet. Dans un second onglet ouvert avant la clôture, elle clique sur « Annuler » : « Cette demande ou réservation ne peut plus être annulée. »
- **R5.** Carol ne voit ni bouton, ni nom, ni colonne « Avis ». Dans `http://localhost:8000/docs`, avec son compte, lire puis annuler une réservation de Bob : 403 à chaque fois.
- **R6.** Bob voit le formulaire et la phrase sur l'avis public. Retirer `min` et `max` avec les outils du navigateur et envoyer 6 : erreur affichée, saisie conservée. Envoyer 4 avec le commentaire `<b>test</b>` : le formulaire disparaît pour ce prêt. Le renvoyer avec le bouton Précédent : refusé.
- **R7.** Visiteur : note, commentaire affiché comme du texte et date, sans nom ni créneau. Un autre objet indique qu'il n'a pas encore d'avis.
- **R8.** Alice, « Mes prêts » : deux objets, chacun une seule fois, dans le bon ordre, avec le nom de Bob et l'avis. Le troisième objet est absent, et aucune action n'est proposée.
- **R9.** Bob, « Mes emprunts » : toutes ses réservations, avec le nom d'Alice, les bons statuts et son avis. Aucune action.
- **R10.** Carol : ses deux pages sont vides.

Les listes de plus de 100 éléments ne se vérifient pas à la main : elles sont testées automatiquement des deux côtés.

### Résultat de la recette

Recette dans le navigateur faite par Asmae le 19/12/2026, avec Alice, Bob, Carol et un visiteur : R1 à R10 OK.

Défaut trouvé pendant la recette : le formulaire "Réserver" s'affichait au propriétaire sur son propre objet (le backend refusait ensuite). Corrigé à l'étape 12, puis revérifié dans le navigateur par Asmae : objet disponible, objet indisponible et refus pendant la saisie OK.

Remarques pour plus tard : le propriétaire peut clôturer un prêt qui n'a pas encore commencé (règle existante, inchangée), et la page d'un objet affiche deux fois l'absence d'avis (la ligne de la moyenne et la section "Avis").

## 7. Corrections après relecture

Le 2026-12-19, l'agent relecteur a comparé toute la branche à `feature/mon-compte`. Il n'a trouvé
aucun défaut bloquant, mais six points à corriger. Aucune correction ne change le comportement de
l'application : le code était juste, ce sont les tests et la documentation qui étaient incomplets.

| N° | Point trouvé | Correction | Pourquoi | Commit |
|---|---|---|---|---|
| 1 | Les boutons « Annuler » et « Clôturer le prêt » n'étaient testés que par leur libellé | AC-05.1 et AC-05.2 vérifient aussi l'adresse, le statut et l'objet envoyés. Nouveau test `test_le_statut_choisi_est_transmis_au_backend` | Avec deux statuts inversés, « Annuler » aurait clôturé le prêt sans qu'un test échoue | `47c614f` |
| 2 | `get_aujourdhui` était toujours remplacée dans les tests | Nouveau test `test_aujourdhui_est_la_date_de_paris_pas_celle_du_serveur` | Avec la date du serveur (UTC), les statuts auraient un jour de retard entre minuit et 1 h ou 2 h à Paris | `47c614f` |
| 3 | L'ordre à dates égales n'était pas testé | Nouveaux tests `test_reservations_aux_memes_dates_la_derniere_creee_d_abord` et `test_avis_au_meme_instant_le_dernier_cree_d_abord` | Annuler puis réserver les mêmes dates est courant : l'ordre doit rester stable | `47c614f` |
| 4 | La fixture `aujourdhui` manquait dans `AGENTS.md` | Ajoutée à la liste des fixtures | Un test de statut écrit sans elle dépendrait de la date réelle | `1389379` |
| 5 | Le tableau des droits de `test_autorisations.py` omettait les quatre nouvelles routes | Quatre lignes ajoutées, avec un renvoi vers leurs tests | Le tableau doit montrer qui a accès à quoi, sans oubli | `1389379` |
| 6 | Un commentaire de `schemas/avis.py` était périmé, et deux espacements étaient à reprendre dans les tests | Commentaire et lignes vides corrigés | Il disait que le commentaire d'un avis n'est pas affiché, ce qui n'est plus vrai | `1389379` |

**Vérification des points 1 à 3** : le code a été cassé volontairement, hors du dépôt, une
modification à la fois. Avant la correction, tous les tests restaient verts pour les casses
marquées d'un astérisque. Après, au moins un des tests ci-dessus échoue à chaque fois :

- point 1 : statuts inversés (*), mauvais identifiant de réservation, statut mal transmis au backend ;
- point 2 : date du serveur à la place de celle de Paris (*) ;
- point 3 : second critère de tri retiré (*), essayé séparément pour les créneaux, les prêts, les
  emprunts et les avis.

**Tests après corrections** : 336 backend et 54 frontend, tous verts.

### Relecture de l'étape 12

Le 2026-12-19, l'agent relecteur a relu les deux commits de l'étape 12. Il n'a trouvé aucun défaut
bloquant ni important, mais sept points à corriger.

**Le point 7 modifie l'étape 12 validée** : elle demandait de toujours cacher le titre « Réserver »
avec le formulaire. Ce changement a été accepté par Asmae. C'est le seul des sept qui change ce que
voit l'utilisateur, et seulement après un refus.

| N° | Point trouvé | Correction | Pourquoi | Commit |
|---|---|---|---|---|
| 1 | AC-05.8 disait que toute action non proposée est refusée « faute de droits » | AC-05.8 limité à annuler, clôturer et laisser un avis | Réserver son propre objet est refusé comme un conflit (409). Le code était juste, pas la fiche | celui de cette section |
| 2 | Le propriétaire d'un objet indisponible n'était testé qu'à moitié | `test_ac_05_11_un_objet_indisponible_ne_peut_pas_etre_reserve` vérifie aussi sa tentative et le message exact | Avec les deux règles inversées, il recevait le mauvais message sans qu'un test échoue | `db0e3f3` |
| 3 | « Le visiteur garde le formulaire » n'était testé que pour un objet disponible | `test_un_visiteur_garde_le_formulaire_de_reservation` couvre les deux cas, et la fiche le précise | La décision n'était pas protégée pour un objet indisponible | `db0e3f3` (test), celui de cette section (fiche) |
| 4 | La section 6.1 de la fiche ignorait la nouvelle règle | Lignes « Modèle métier », « API » et « Autorisation » complétées | La fiche doit correspondre au code livré | celui de cette section |
| 5 | La section 2 du plan oubliait `verifier_reservation` | Fonction ajoutée, en précisant qu'elle ne lève qu'un conflit | Même raison | celui de cette section |
| 6 | AC-05.11 n'avait pas de recette | Cas ajouté à R2 | Seule la recette vérifie le frontend et le backend ensemble | celui de cette section |
| 7 | Après un refus, le message de réservation s'affichait sans titre quand le formulaire est caché | Le titre « Réserver » reste affiché s'il y a une erreur. Un commentaire du code est corrigé | Placé sous « Envoyer mon avis », le refus semblait concerner l'avis | `db0e3f3` |

**Vérification sur une copie cassée du code**, une modification à la fois. Au moins un test échoue
à chaque fois : règles inversées (point 2), formulaire du visiteur lié à la disponibilité
(point 3), titre caché après un refus, puis titre toujours affiché (point 7). Les deux premières
casses passaient inaperçues avant ces corrections.

**Tests après corrections** : 339 backend et 60 frontend, tous verts.
