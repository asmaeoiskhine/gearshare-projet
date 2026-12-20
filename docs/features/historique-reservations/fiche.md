# Fiche feature — Historique des réservations

**Statut** : validée
**Auteurs** : équipe GearShare
**Date** : 2026-12-20

## 1. Le problème

Les utilisateurs retrouvent leurs réservations sur des pages séparées selon qu'ils ont prêté ou emprunté un objet. Les réservations terminées, refusées et annulées ne sont pas regroupées dans un espace clairement identifié comme historique.

Le besoin est identifié par le parcours existant : les listes comprennent déjà ces statuts, mais l'utilisateur doit parcourir séparément ses prêts et ses emprunts pour revoir une ancienne réservation ou une annulation.

## 2. L'hypothèse et la métrique

> Si nous regroupons les réservations terminées, refusées et annulées dans une page Historique, alors les utilisateurs retrouveront plus facilement l'issue de leurs échanges passés.

- **Métrique** : part des utilisateurs connectés consultant l'historique au moins une fois par mois.

## 3. Les utilisateurs concernés

- **Emprunteur** : retrouver les objets qu'il a empruntés, ainsi que les réservations refusées ou annulées.
- **Prêteur** : revoir les prêts qu'il a accordés, ainsi que les demandes refusées ou annulées.

## 4. User stories et critères d'acceptation

### US-01 — Consulter l'historique

En tant qu'utilisateur connecté, je veux consulter au même endroit mes réservations terminées, refusées ou annulées, en tant qu'emprunteur et prêteur, afin de retrouver l'issue de mes échanges passés.

```text
AC-01.1  Given l'utilisateur a des prêts ou emprunts terminés, refusés ou annulés
         When  il ouvre la page Historique
         Then  chaque réservation apparaît avec son rôle, son objet, ses dates et son statut

AC-01.2  Given l'utilisateur a des réservations actives, à payer, à venir, en cours ou à clôturer
         When  il ouvre la page Historique
         Then  ces réservations ne sont pas présentées comme archivées

AC-01.3  Given l'utilisateur n'a aucune réservation terminée, refusée ou annulée
         When  il ouvre la page Historique
         Then  un message indique que son historique est vide

AC-01.4  Given la personne n'est pas connectée
         When  elle ouvre directement la page Historique
         Then  elle est redirigée vers la connexion avec un retour vers la page demandée

AC-01.5  Given une réservation apparaît dans l'historique
         When  l'utilisateur suit le lien de son objet
         Then  il arrive sur la page de cet objet, sans action de modification dans l'historique
```

Les statuts historiques sont `terminee`, `annulee` et `refusee`. `a_cloturer` reste une réservation à traiter et n'est pas archivée.

## 5. Hors périmètre

- Modifier ou annuler une réservation depuis l'historique.
- Inclure les réservations actives, à payer, à venir, en cours ou à clôturer.
- Filtres, recherche, pagination ou export.
- Conserver les réservations après suppression de leur objet.
- Ajouter une date ou une raison d'annulation.

## 6. Évaluation technique

### 6.1. Impacts par couche

| Couche | Impact |
|---|---|
| Base de données (tables, contraintes, migration) | Aucun : les statuts et données nécessaires existent déjà. |
| Modèle métier (règles, où elles sont vérifiées) | Aucun changement de règle ; filtrage des statuts terminaux dans la page frontend. |
| API (routes, codes de statut) | Réutilisation des routes authentifiées `/reservations/prets` et `/reservations/emprunts`. |
| Autorisation (qui a le droit de quoi) | L'API existante ne renvoie que les prêts des objets de l'utilisateur et ses propres emprunts. La page requiert une connexion. |
| Frontend (écrans, formulaires) | Nouveau lien et page Historique regroupant les deux rôles, avec un état vide et des liens vers les objets. |
| Prérequis absents de l'existant | Aucun. |

### 6.2. Risques

- **Sécurité** : ne jamais créer de route publique ; transmettre le jeton aux deux appels existants et laisser l'API appliquer ses contrôles d'accès.
- **Données existantes** : aucun changement de données ; une réservation annulée reste visible avec son statut.
- **Performance** : deux appels déjà utilisés par les pages existantes ; le volume n'est pas plafonné, pagination à envisager si nécessaire.

### 6.3. Taille estimée

S — changement frontend uniquement, basé sur deux contrats d'API existants, sans migration ni nouvelle dépendance.

## 7. Options et compromis

| Question | Option A | Option B | Décision et raison |
|---|---|---|---|
| Où afficher l'historique ? | Page distincte et unifiée | Ajouter des sections historiques aux pages prêts/emprunts | **A** : point d'entrée explicite qui regroupe les deux rôles. |
| Quels statuts archiver ? | Terminée, annulée et refusée | Toute réservation dont la date de fin est passée | **A** : l'état métier détermine si elle est close ; `a_cloturer` nécessite encore une action. |
| Faut-il une API dédiée ? | Réutiliser les listes existantes et filtrer leurs réponses | Ajouter un filtre et une route backend | **A** : les listes sont déjà autorisées et contiennent les informations nécessaires. |

## 8. MVP et itérations suivantes

- **MVP** : US-01, page unique des réservations terminées, refusées et annulées, dans les deux rôles.
- **V2** : filtres ou pagination si les volumes le nécessitent.
- **Plus tard / backlog** : motif d'annulation, date de clôture et conservation liée à la suppression d'un objet.

## 9. Questions ouvertes

- Aucune pour le MVP.
