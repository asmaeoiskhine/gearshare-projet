# Fiche feature — Demandes de réservation avec validation du prêteur

**Statut** : validée
**Auteurs** : Assia
**Date** : 2026-12-19

## 1. Le problème

- Une réservation est actuellement créée directement comme active. Le prêteur n'a donc pas
  l'occasion de confirmer qu'il peut remettre le matériel aux dates demandées.
- Il reste à vérifier auprès des utilisateurs si cette absence de confirmation est une source
  de réservations manquées ou de désaccords.

## 2. L'hypothèse et la métrique

> *Si le prêteur peut accepter ou refuser une demande avant qu'elle devienne un prêt confirmé,
> alors les emprunteurs et les prêteurs auront moins de réservations qui ne peuvent pas aboutir.*

- **Métrique** : part des demandes en attente qui sont acceptées ou refusées, et part des
  réservations acceptées ensuite annulées par le prêteur.
- **Signal à recueillir** : retours d'emprunteurs et de prêteurs sur les réservations qui ne
  peuvent pas être honorées.

## 3. Les utilisateurs concernés

- **Emprunteur** : demande à emprunter un matériel, suit la réponse du prêteur et peut retirer
  sa demande tant qu'elle n'a pas été traitée.
- **Prêteur** : examine les demandes portant sur son matériel et les accepte ou les refuse.
- **Visiteur** : peut consulter le catalogue, mais doit se connecter pour demander ou traiter
  une réservation.

## 4. User stories et critères d'acceptation

### US-01 — Demander une réservation

En tant qu'emprunteur, je veux envoyer une demande de réservation afin que le prêteur confirme
la disponibilité du matériel.

```text
AC-01.1  Given un utilisateur connecté et un matériel réservable aux dates choisies
         When  il envoie une demande
         Then  la réservation est créée au statut « en attente »

AC-01.2  Given un visiteur non connecté
         When  il tente d'envoyer une demande
         Then  l'action est refusée et aucune réservation n'est créée

AC-01.3  Given une demande dont la date de fin est antérieure ou égale à la date de début
         When  elle est envoyée
         Then  la saisie est refusée et aucune réservation n'est créée

AC-01.4  Given un utilisateur qui demande son propre matériel
         When  il envoie une demande
         Then  l'action est refusée et aucune réservation n'est créée

AC-01.5  Given une réservation en attente ou active qui chevauche les dates demandées
         When  une autre demande est envoyée pour le même matériel
         Then  elle est refusée et la réservation existante reste inchangée

AC-01.6  Given deux demandes simultanées qui se chevauchent pour le même matériel
         When  les deux sont envoyées
         Then  une seule est créée et l'autre est refusée
```

### US-02 — Traiter une demande

En tant que prêteur, je veux accepter ou refuser une demande sur mon matériel afin de confirmer
les prêts que je peux honorer.

```text
AC-02.1  Given une demande en attente sur un matériel qui m'appartient
         When  je l'accepte
         Then  son statut devient « active »

AC-02.2  Given une demande en attente sur un matériel qui m'appartient
         When  je la refuse
         Then  son statut devient « refusée » et ses dates ne bloquent plus le matériel

AC-02.3  Given une demande appartenant à un autre prêteur
         When  je tente de l'accepter ou de la refuser
         Then  l'action est refusée faute de droits et son statut ne change pas

AC-02.4  Given une demande qui n'existe pas
         When  un utilisateur tente de la traiter
         Then  on lui indique qu'elle est introuvable

AC-02.5  Given une réservation qui n'est plus en attente
         When  le prêteur tente de l'accepter ou de la refuser
         Then  l'action est refusée et son statut ne change pas

AC-02.6  Given un visiteur non connecté
         When  il tente de traiter une demande
         Then  l'action est refusée et son statut ne change pas
```

### US-03 — Suivre ou retirer une demande

En tant qu'emprunteur, je veux voir l'état de ma demande et pouvoir la retirer avant la réponse
du prêteur.

```text
AC-03.1  Given une demande que j'ai envoyée
         When  je consulte la réservation
         Then  son statut est visible

AC-03.2  Given ma demande encore en attente
         When  je l'annule
         Then  son statut devient « annulée » et ses dates ne bloquent plus le matériel

AC-03.3  Given une demande qui appartient à un autre emprunteur
         When  je tente de l'annuler
         Then  l'action est refusée faute de droits et son statut ne change pas

AC-03.4  Given une demande déjà refusée ou annulée
         When  je tente de la retirer à nouveau
         Then  l'action est refusée et son statut ne change pas
```

## 5. Hors périmètre

- Notifications par email, SMS ou notification push.
- Modifier les dates d'une demande existante : l'emprunteur doit en envoyer une nouvelle.
- Définir un délai d'expiration automatique pour une demande sans réponse.
- Modifier les règles existantes d'annulation d'une réservation active.
- Calendrier de disponibilité et suggestion automatique d'autres dates.

## 6. Évaluation technique

### 6.1. Impacts par couche

| Couche | Impact |
|---|---|
| Base de données (tables, contraintes, migration) | Ajouter les statuts `en_attente` et `refusee` à la contrainte de statut des réservations par une nouvelle migration réversible. L'unicité des créneaux actifs et en attente doit être garantie, y compris face aux demandes simultanées, par une contrainte d'exclusion PostgreSQL. |
| Modèle métier (règles, où elles sont vérifiées) | La création produit une demande en attente. Le service autorise l'acceptation et le refus au seul propriétaire du matériel, et l'annulation en attente au seul emprunteur. Les demandes en attente et les réservations actives bloquent les créneaux qui se chevauchent. |
| API (routes, codes de statut) | Faire évoluer la création et le changement de statut des réservations. Conserver les codes établis : 201 à la création, 401 sans connexion, 403 sans autorisation, 404 si la réservation n'existe pas, 409 si la transition est invalide ou le créneau pris, 422 pour des données invalides. |
| Autorisation (qui a le droit de quoi) | Le propriétaire accepte ou refuse. L'emprunteur qui a créé la demande peut l'annuler tant qu'elle est en attente. L'identité provient du jeton, jamais du corps de la requête. |
| Frontend (écrans, formulaires) | Afficher les demandes et leur statut sur la page du matériel ; proposer au prêteur les actions accepter/refuser et à l'emprunteur connecté l'annulation de sa demande en attente. |
| Prérequis absents de l'existant | Le statut « en attente » et les transitions accepter/refuser n'existent pas encore. Le service vérifie actuellement le chevauchement des réservations actives ; cette règle devra inclure les demandes en attente et traiter les accès concurrents. |

### 6.2. Risques

- **Sécurité** : vérifier les droits sur chaque transition, sans se fier à un identifiant d'utilisateur fourni par le client.
- **Données existantes** : la migration doit préserver les statuts et réservations actuels ; le `downgrade()` doit traiter les nouveaux statuts avant de rétablir l'ancienne contrainte.
- **Concurrence** : deux demandes simultanées ne doivent pas pouvoir réserver le même créneau. Une vérification applicative seule peut être insuffisante ; le plan devra préciser la garantie en base.
- **Produit** : une demande en attente bloque immédiatement les dates. Sans expiration, elle peut bloquer le matériel jusqu'à une action manuelle.
- **Visibilité** : une réservation n'est visible que par l'emprunteur et le propriétaire du matériel. Les autres utilisateurs connectés voient seulement les dates et le statut des créneaux, sans l'emprunteur (règle de la feature [mes-reservations](../mes-reservations/fiche.md), US-04).

### 6.3. Taille estimée

**M** : changement de cycle de vie, migration, autorisations, gestion des chevauchements et adaptation du frontend, sans nouveau service externe.

## 7. Options et compromis

| Question | Option A | Option B | Décision et raison |
|---|---|---|---|
| Quand les dates sont-elles bloquées ? | Dès la demande en attente | Seulement après acceptation | **A** (MVP proposé) : évite que plusieurs prêteurs acceptent des demandes incompatibles ; refus et annulation libèrent les dates. |
| Qui peut retirer une demande en attente ? | L'emprunteur uniquement | Le prêteur aussi | **Emprunteur uniquement** (MVP proposé) : le prêteur utilise l'action explicite « refuser » pour garder un état compréhensible. |
| Que deviennent les demandes refusées ? | Statut distinct `refusee` | Statut `annulee` partagé | **Statut distinct** (MVP proposé) : distingue une décision du prêteur d'un retrait de l'emprunteur. |
| Une demande expire-t-elle ? | Non, réponse manuelle | Expiration après un délai | **Pas d'expiration** (MVP) : éviter une règle temporelle et un traitement planifié ; à réévaluer si les demandes restent bloquées. |

## 8. MVP et itérations suivantes

- **MVP** : US-01, US-02 et US-03 ; les statuts en attente, active, refusée, annulée et terminée ; une demande en attente bloque son créneau.
- **V2** : délai d'expiration et rappels au prêteur.
- **Plus tard / backlog** : notifications et calendrier de disponibilité.

## 9. Questions ouvertes

- Quel est le niveau de base actuel pour mesurer le taux d'annulation des réservations acceptées par le prêteur ?
