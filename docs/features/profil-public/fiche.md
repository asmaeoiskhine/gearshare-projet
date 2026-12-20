# Fiche feature — Profil public

**Statut** : validée
**Auteurs** : équipe GearShare
**Date** : 2026-12-20

## 1. Le problème

Les pages d'objets affichent le nom du prêteur mais ne donnent pas de moyen d'en savoir plus sur cette personne ni de consulter ses avis reçus en un seul endroit.

## 2. L'hypothèse et la métrique

> Si les membres disposent d'un profil public avec leur établissement et les avis reçus sur leurs objets, alors les emprunteurs pourront mieux connaître les prêteurs avant de leur envoyer une demande.

- **Métrique** : part des pages d'objets dont le lien vers le profil du prêteur est suivi.

## 3. Les utilisateurs concernés

- **Membre GearShare** : souhaite présenter son nom et son établissement et retrouver les avis reçus sur ses objets.
- **Emprunteur potentiel** : veut consulter ces informations avant d'envoyer une demande.

## 4. User stories et critères d'acceptation

### US-01 — Consulter un profil public

En tant que visiteur ou membre, je veux consulter le profil public d'un membre afin de connaître son nom, son établissement et les avis reçus sur ses objets.

```text
AC-01.1  Given un profil existe et a reçu des avis sur ses objets
         When  une personne ouvre son profil public
         Then  elle voit le nom, l'établissement renseigné, et chaque avis avec l'objet,
               la note, la date et le commentaire éventuel, sans identité de l'auteur

AC-01.2  Given le membre n'a pas renseigné son établissement ou n'a reçu aucun avis
         When  une personne consulte le profil
         Then  une valeur de remplacement et un message d'absence d'avis sont affichés

AC-01.3  Given l'identifiant ne correspond à aucun membre
         When  une personne demande le profil
         Then  l'API répond 404

AC-01.4  Given une personne consulte un objet ou son compte
         When  elle suit le lien du profil public
         Then  le profil correspondant s'affiche
```

### US-02 — Modifier mon établissement

En tant que membre connecté, je veux renseigner ou retirer mon établissement afin que l'information de mon profil public reste à jour.

```text
AC-02.1  Given je suis connecté
         When  j'enregistre un établissement de 120 caractères maximum
         Then  l'établissement est nettoyé des espaces autour et apparaît sur mon profil public

AC-02.2  Given je suis connecté
         When  j'enregistre un champ vide
         Then  l'établissement est effacé

AC-02.3  Given je ne suis pas connecté
         When  je tente de modifier un établissement
         Then  l'API répond 401 et aucune donnée ne change

AC-02.4  Given un établissement dépasse la longueur maximale ou contient un caractère NUL
         When  je l'enregistre
         Then  l'API répond 422 et aucune donnée ne change
```

Les avis présentés sont les avis publics existants sur les objets appartenant au membre. L'auteur reste anonyme conformément au contrat des avis publics.

## 5. Hors périmètre

- Téléversement ou affichage d'une photo de profil (itération ultérieure).
- Avis portant directement sur une personne plutôt que sur un objet.
- Révélation de l'identité des auteurs d'avis.
- Modification, suppression ou modération des avis.
- Profil public pour un compte supprimé.

## 6. Évaluation technique

### 6.1. Impacts par couche

| Couche | Impact |
|---|---|
| Base de données (tables, contraintes, migration) | Ajouter `users.establishment`, nullable, limité à 120 caractères côté API. |
| Modèle métier (règles, où elles sont vérifiées) | L'utilisateur modifie uniquement son propre établissement via son jeton. |
| API (routes, codes de statut) | `PUT /auth/me/establishment` protégé ; `GET /users/{id}/profile` public avec 404 si absent. |
| Autorisation (qui a le droit de quoi) | Le profil est public. Les modifications restent limitées au compte du jeton. Les avis n'exposent pas leur auteur. |
| Frontend (écrans, formulaires) | Formulaire dans « Mon compte », page `/profils/{id}`, liens depuis le compte et les pages d'objets. |
| Prérequis absents de l'existant | Migration pour l'établissement ; les avis et les liens vers l'objet existent déjà. |

### 6.2. Risques

- **Sécurité** : le contrat public doit exclure email, jetons, identifiants de réservation et auteur d'avis.
- **Données existantes** : établissement absent par défaut pour les comptes actuels.
- **Performance** : charger les avis et leurs objets avec une requête groupée, sans N+1.

### 6.3. Taille estimée

M — une migration, deux contrats API, chargement des avis liés au propriétaire et une page publique.

## 7. Options et compromis

| Question | Option A | Option B | Décision et raison |
|---|---|---|---|
| Photo de profil ? | Téléversement maintenant | Reporter le stockage et le téléversement | **B** : aucun stockage de fichiers n'existe dans le projet. |
| Établissement ? | Champ libre modifiable | Liste prédéfinie | **A** : s'adapte aux établissements et formations différents. |
| Avis reçus ? | Réutiliser les avis sur les objets du membre | Créer un nouveau système d'avis sur les personnes | **A** : s'appuie sur le mécanisme existant et garde les avis dans leur contexte. |
| Visibilité ? | Profil public | Profil privé limité au compte | **A** : le profil aide à évaluer un prêteur avant une demande. |

## 8. MVP et itérations suivantes

- **MVP** : consulter un profil public, voir les avis reçus sur les objets, modifier l'établissement depuis son compte.
- **V2** : photo de profil si un stockage adapté est décidé.
- **Plus tard / backlog** : résumé ou moyenne des avis reçus sur les objets.

## 9. Questions ouvertes

- Aucune pour le MVP.
