# Plan d'implémentation — Avis sur les prêts terminés

**Fiche** : [fiche.md](fiche.md)
**Statut** : livré (plan écrit et relu par l'agent ; relecture humaine à faire, voir la dernière section)

## 1. Rappel du périmètre

- User stories couvertes par ce plan : US-01 (clôturer un prêt), US-02 (laisser un avis),
  US-03 (voir la réputation sur l'annonce).
- Hors plan (renvoyé à une itération suivante) : modification et suppression d'un avis,
  notation de l'emprunteur, modération, affichage des commentaires sur l'annonce,
  réputation par prêteur, clôture automatique.

## 2. Décisions retenues

Reprises de la fiche (section 7) :

- un prêt est terminé quand le **prêteur le clôture** ;
- un avis = une note **entière de 1 à 5** + un commentaire facultatif, **un seul par
  réservation**, par **l'emprunteur** uniquement, **non modifiable** ;
- la **moyenne et le nombre d'avis** d'un matériel sont **calculés à la lecture**.

Décisions techniques prises en écrivant le plan :

- **Clôture** : pas de nouvelle route. `PATCH /reservations/{id}` accepte maintenant
  `{"statut": "terminee"}` en plus de `{"statut": "annulee"}` (même ressource, autre
  transition). Le service choisit la règle selon le statut demandé.
- **Avis** : sous-ressource de la réservation, `POST /reservations/{id}/avis`. L'auteur
  n'est pas stocké : c'est l'emprunteur de la réservation (pas de donnée dupliquée).
- **Codes** : 201 créé ; 401 non connecté ; 403 pas le propriétaire / pas l'emprunteur ;
  404 réservation inexistante ; 409 prêt non terminé, réservation non active, avis en
  double ; 422 note invalide.
- **Ordre des vérifications** dans le service d'avis : existence (404), droits (403),
  statut (409), doublon (409). On ne révèle pas l'état d'une réservation à quelqu'un qui
  n'a pas le droit d'y toucher.
- **Réputation** : deux `column_property` sur `Item` (`note_moyenne`, `nombre_avis`), des
  sous-requêtes corrélées calculées **dans le même SELECT** que la liste : pas de N+1.
- **Base** : table `avis`, contraintes nommées `uq_avis_reservation_id`, `ck_avis_note`,
  `fk_avis_reservation` (`ON DELETE CASCADE`, comme les réservations d'un item supprimé).
- **Frontend** : il ne sait pas qui est connecté (jeton opaque) ; il affiche les boutons
  et laisse le backend décider (403 → page « pas le droit »), comme pour l'annulation.

## 3. Étapes

### Étape 1 — Prérequis : clôturer une réservation

- **Objectif** : le propriétaire du matériel peut passer une réservation active à `terminee`.
- **Fichiers touchés** :
  - `backend/app/schemas/reservation.py` (le statut accepte `annulee` ou `terminee`)
  - `backend/app/services/reservation.py` (méthodes `terminer` et `changer_statut`)
  - `backend/app/routers/reservations.py`
  - `backend/tests/test_feature_avis.py` (nouveau)
  - `backend/tests/test_reservations.py` (le test qui refusait `terminee` change : contrat modifié)
- **Changements** : règle « propriétaire uniquement » (`AccesRefuse`) et « réservation
  active uniquement » (`ConflitMetier`) dans le service.
- **Tests à écrire** : `test_ac_01_1` à `test_ac_01_5`.
- **Critères couverts** : AC-01.1 à AC-01.5
- **Vérification** :

  ```bash
  docker compose run --rm backend pytest -k ac_01
  docker compose run --rm backend pytest        # rien de cassé
  ```

### Étape 2 — Modèle `Avis` et migration

- **Objectif** : la table `avis` existe, avec ses contraintes, et la migration est réversible.
- **Fichiers touchés** :
  - `backend/app/models/avis.py` (nouveau), `backend/app/models/__init__.py`,
    `backend/app/models/reservation.py` (relation `avis`)
  - `backend/alembic/versions/<rev>_table_avis.py` (générée, relue)
  - `backend/tests/test_avis_contraintes.py` (nouveau)
- **Changements** : `UniqueConstraint` sur `reservation_id`, `CheckConstraint("note BETWEEN 1 AND 5")`,
  clé étrangère `ON DELETE CASCADE`, `created_at` par défaut côté serveur.
- **Tests à écrire** : la base refuse deux avis pour la même réservation ; la base refuse
  une note de 0 et de 6 (ce sont les filets de sécurité de AC-02.6 et AC-02.7).
- **Critères couverts** : AC-02.6, AC-02.7 (niveau base)
- **Vérification** :

  ```bash
  docker compose run --rm backend pytest tests/test_avis_contraintes.py
  docker compose run --rm backend alembic upgrade head
  docker compose exec db psql -U gearshare -d gearshare -c "\d avis"
  docker compose run --rm backend alembic downgrade -1
  docker compose run --rm backend alembic upgrade head
  ```

### Étape 3 — Laisser un avis

- **Objectif** : l'emprunteur d'un prêt terminé peut laisser un avis, une seule fois.
- **Fichiers touchés** :
  - `backend/app/schemas/avis.py` (nouveau : `AvisCreate`, `AvisRead`)
  - `backend/app/repositories/avis.py`, `backend/app/services/avis.py`,
    `backend/app/routers/avis.py` (nouveaux), `backend/app/main.py`
  - `backend/app/schemas/reservation.py` (`ReservationRead.avis` : la note seulement, pour le frontend)
  - `backend/app/repositories/reservation.py` (`selectinload` de `avis` dans la liste)
  - `backend/tests/test_feature_avis.py`, `backend/tests/test_reservations.py` (champ `avis` dans la réponse)
  - après la revue : `backend/alembic/versions/<rev>_avis_longueur_commentaire.py` (CHECK sur la
    longueur du commentaire), `backend/tests/conftest.py` (fixture `pret_termine`)
- **Changements** : `AvisCreate` : `note: int` (`strict`, 1 à 5), `commentaire` facultatif
  (1000 caractères max), `extra="forbid"`. Service : 404, 403, 409, 409 dans cet ordre.
- **Tests à écrire** : `test_ac_02_1` à `test_ac_02_8`.
- **Critères couverts** : AC-02.1 à AC-02.8
- **Vérification** :

  ```bash
  docker compose run --rm backend pytest -k ac_02
  ```

### Étape 4 — La réputation sur l'annonce

- **Objectif** : `GET /items` et `GET /items/{id}` renvoient `note_moyenne` et `nombre_avis`.
- **Fichiers touchés** :
  - `backend/app/models/avis.py` (les deux `column_property` sur `Item`)
  - `backend/app/schemas/item.py` (`ItemRead`)
  - `backend/tests/test_feature_avis.py`
- **Changements** : moyenne arrondie à une décimale, `null` s'il n'y a aucun avis ;
  nombre d'avis à 0 dans ce cas.
- **Tests à écrire** : `test_ac_03_1` à `test_ac_03_4`, et un test qui compte les requêtes
  SQL d'une liste (pas de N+1).
- **Critères couverts** : AC-03.1 à AC-03.4
- **Vérification** :

  ```bash
  docker compose run --rm backend pytest -k ac_03
  ```

### Étape 5 — Le frontend

- **Objectif** : clôturer, laisser un avis et voir la réputation depuis le navigateur.
- **Fichiers touchés** :
  - `frontend/app/api_client.py` (`create_avis`)
  - `frontend/app/routers/reservations.py` (route `POST /reservations/{id}/avis`,
    messages de clôture)
  - `frontend/app/templates/items/detail.html`, `frontend/app/templates/items/list.html`
- **Changements** : bouton « Clôturer le prêt » (formulaire `POST`, statut `terminee`)
  sur les réservations actives ; formulaire d'avis (note de 1 à 5, commentaire) sur les
  prêts terminés sans avis ; erreurs 409 et 422 affichées sur la page ; moyenne et nombre
  d'avis sur la liste et le détail.
- **Tests à écrire** : aucun test automatique (le frontend n'en a pas) ; recette manuelle.
- **Critères couverts** : affichage de AC-01.1, AC-02.1, AC-02.6, AC-03.1, AC-03.2
- **Vérification** : la recette manuelle de la section 6.

## 4. Traçabilité critères → tests

| Critère | Test | Étape |
|---|---|---|
| AC-01.1 | `test_ac_01_1_le_proprietaire_cloture_un_pret_actif` | 1 |
| AC-01.2 | `test_ac_01_2_un_anonyme_ne_peut_pas_cloturer` | 1 |
| AC-01.3 | `test_ac_01_3_seul_le_proprietaire_peut_cloturer` (emprunteur, autre utilisateur) + `test_ac_01_3_un_non_proprietaire_est_refuse_meme_sur_une_reservation_annulee` | 1 |
| AC-01.4 | `test_ac_01_4_seul_un_pret_actif_peut_etre_cloture` (annulée, terminée) | 1 |
| AC-01.5 | `test_ac_01_5_cloturer_une_reservation_inexistante` | 1 |
| AC-02.1 | `test_ac_02_1_l_emprunteur_laisse_un_avis_avec_commentaire` | 3 |
| AC-02.2 | `test_ac_02_2_le_commentaire_est_facultatif` | 3 |
| AC-02.3 | `test_ac_02_3_un_anonyme_ne_peut_pas_laisser_d_avis` | 3 |
| AC-02.4 | `test_ac_02_4_seul_l_emprunteur_peut_laisser_un_avis` (prêteur, autre utilisateur) + `test_ac_02_4_un_autre_utilisateur_est_refuse_avant_de_savoir_si_le_pret_est_termine` | 3 |
| AC-02.5 | `test_ac_02_5_un_pret_non_termine_ne_peut_pas_etre_note` (active, annulée) | 3 |
| AC-02.6 | `test_ac_02_6_un_second_avis_est_refuse` + `test_ac_02_6_la_base_refuse_deux_avis_pour_la_meme_reservation` + `test_ac_02_6_deux_envois_simultanes_donnent_un_409_et_pas_une_500` | 3, 2 |
| AC-02.7 | `test_ac_02_7_une_note_invalide_est_refusee` (0, 6, 3.5, "4") + `test_ac_02_7_la_base_refuse_une_note_hors_bornes` | 3, 2 |
| AC-02.8 | `test_ac_02_8_avis_sur_une_reservation_inexistante` | 3 |
| AC-03.1 | `test_ac_03_1_moyenne_et_nombre_d_avis_sur_l_annonce` (liste et détail) | 4 |
| AC-03.2 | `test_ac_03_2_sans_avis_pas_de_moyenne` | 4 |
| AC-03.3 | `test_ac_03_3_la_reputation_est_visible_sans_connexion` | 4 |
| AC-03.4 | `test_ac_03_4_les_avis_d_un_autre_materiel_ne_comptent_pas` | 4 |

## 5. Migration et retour arrière

- La migration est réversible : `downgrade()` supprime la table `avis` (et donc les avis
  déposés : c'est la seule perte possible, à savoir avant de l'appliquer en production).
- Aucune table existante n'est modifiée ; le statut `terminee` existait déjà dans
  `ck_reservations_statut`.
- Pour annuler la feature après livraison : revenir au commit précédent la branche et
  lancer `alembic downgrade -1`. Les réservations passées à `terminee` le restent, ce qui
  est sans danger (le statut était déjà autorisé).

## 6. Recette manuelle

1. Se connecter en Alice, publier un objet ; se connecter en Bob (navigation privée),
   le réserver.
2. En Bob, essayer de laisser un avis : impossible, le prêt n'est pas terminé (pas de
   formulaire ; en forçant le formulaire, message d'erreur).
3. En Bob, cliquer « Clôturer le prêt » : page « Vous n'avez pas le droit ».
4. En Alice, cliquer « Clôturer le prêt » : la réservation passe à « terminée ».
5. En Bob, laisser une note de 4 avec un commentaire : l'avis apparaît, l'annonce affiche
   « 4.0 / 5 (1 avis) » dans la liste et sur le détail.
6. En Bob, renvoyer le formulaire (bouton Précédent) : message « avis déjà laissé ».
7. Déconnecté : la moyenne reste visible sur la liste et le détail.

## Relecture du plan (avant implémentation)

Checklist de l'étape 4 du TP. Le plan a été écrit et relu par le même agent dans la même
session (il n'y a pas eu de premier jet séparé) : la relecture humaine reste à faire.

- [x] Le prérequis (clôturer une réservation) est la première étape.
- [x] L'ordre va de la base vers le frontend ; aucune étape ne dépend d'une étape suivante
  (`ReservationRead.avis`, dont le frontend a besoin, est fait côté backend à l'étape 3).
- [x] Chaque étape a une vérification exécutable.
- [x] La migration crée `avis` avec `UNIQUE` sur la réservation et `CHECK` sur la note,
  et son `downgrade` est écrit.
- [x] Le tableau de traçabilité contient tous les critères de la fiche. Point d'attention :
  pour AC-02.6 et AC-02.7, le service bloque le doublon et la note invalide **avant** la
  base. Un test d'API seul resterait vert si on retirait la contrainte `UNIQUE` ou `CHECK` :
  d'où les tests au niveau base de l'étape 2.
- [x] Rien dans le plan ne sort du MVP (les commentaires sont enregistrés mais ne sont pas
  affichés sur l'annonce : V2).
