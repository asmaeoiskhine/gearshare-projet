# Plan d'implémentation — Profil public

**Fiche** : [fiche.md](fiche.md)
**Statut** : en cours

## 1. Rappel du périmètre

- User stories : US-01 et US-02.
- Inclus : nom public, établissement modifiable, avis reçus sur ses objets, page publique et liens vers celle-ci.
- Hors périmètre : photo, avis sur une personne et auteur public des avis.

## 2. Décisions retenues

- Champ nullable `users.establishment`, maximum 120 caractères.
- `GET /users/{user_id}/profile` est public et ne renvoie ni email ni auteur des avis.
- Les avis reçus sont ceux des objets dont l'utilisateur est propriétaire ; les commentaires restent du texte échappé au rendu.
- `PUT /auth/me/establishment` identifie le compte depuis le jeton ; une valeur vide efface l'établissement.
- Aucun stockage de photo dans cette itération.

## 3. Étapes

### Étape 1 — Ajouter le champ établissement et sa mise à jour

- **Objectif** : permettre à un utilisateur connecté de renseigner ou retirer son établissement.
- **Fichiers touchés** : modèle `User`, schéma utilisateur, migration Alembic, service et route d'authentification.
- **Changements** : ajouter la colonne nullable, valider le texte (120 caractères, sans NUL), enregistrer via le service et retourner le champ dans `UserRead`.
- **Tests à écrire** : modification, effacement, refus anonyme et validation invalide.
- **Critères d'acceptation couverts** : AC-02.1 à AC-02.4.
- **Vérification** : `backend pytest tests/test_feature_profil_public.py`.

### Étape 2 — Exposer le profil et ses avis

- **Objectif** : exposer un profil public limité aux informations approuvées.
- **Fichiers touchés** : repository des avis, service, schéma et route `profils`.
- **Changements** : charger les avis des objets appartenant au membre avec les objets en lot, sans auteur ; répondre 404 si le compte n'existe pas.
- **Tests à écrire** : profil avec avis, établissement/avis absents, exclusion des avis d'autres propriétaires et 404.
- **Critères d'acceptation couverts** : AC-01.1 à AC-01.3.
- **Vérification** : `backend pytest tests/test_feature_profil_public.py`.

### Étape 3 — Ajouter le formulaire et les pages frontend

- **Objectif** : rendre le profil consultable et son établissement modifiable.
- **Fichiers touchés** : client API, routes et templates du frontend, tests frontend.
- **Changements** : formulaire établissement dans « Mon compte », page profil, lien depuis le compte et la page d'objet, états vides et échappement HTML.
- **Tests à écrire** : rendu public et anonyme, échappement des commentaires, lien depuis l'objet et mise à jour avec jeton.
- **Critères d'acceptation couverts** : AC-01.2, AC-01.4 et AC-02.1.
- **Vérification** : `frontend pytest`.

## 4. Traçabilité critères → tests

| Critère | Test | Étape |
|---|---|---|
| AC-01.1 | `test_ac_01_1_profil_public_affiche_ses_avis_sans_donnees_privees` | 2 |
| AC-01.2 | `test_ac_01_2_profil_public_sans_etablissement_ni_avis`, tests frontend des états vides | 2, 3 |
| AC-01.3 | `test_ac_01_3_un_profil_inexistant_renvoie_404` | 2 |
| AC-01.4 | `test_le_compte_lie_au_profil_public_et_edite_l_etablissement`, `test_la_page_d_objet_lie_au_profil_du_preteur` | 3 |
| AC-02.1 | `test_ac_02_1_l_utilisateur_peut_modifier_et_effacer_son_etablissement` | 1 |
| AC-02.2 | `test_ac_02_1_l_utilisateur_peut_modifier_et_effacer_son_etablissement` | 1 |
| AC-02.3 | `test_ac_02_2_un_anonyme_ne_peut_pas_modifier_son_etablissement` | 1 |
| AC-02.4 | `test_ac_02_3_un_etablissement_invalide_est_refuse` | 1 |

## 5. Migration et retour arrière

- Migration réversible : `upgrade()` ajoute la colonne nullable, `downgrade()` la supprime.
- Les comptes existants reçoivent `NULL`. Un retour arrière supprime les établissements renseignés après migration.

## 6. Recette manuelle

1. Appliquer la migration, se connecter et enregistrer un établissement dans « Mon compte ».
2. Ouvrir un objet et suivre le lien vers le profil du prêteur.
3. Vérifier le nom, l'établissement, les avis reçus, les liens d'objet et l'anonymat des auteurs.
4. Effacer l'établissement et vérifier l'affichage « Non renseigné ».
5. Vérifier l'état sans avis et un identifiant de profil inexistant.
