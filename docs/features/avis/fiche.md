# Fiche feature — Avis sur les prêts terminés

**Statut** : validée
**Auteurs** : Asmae, avec Claude (agent) — voir [traces.md](traces.md)
**Date** : 2026-12-17

## 1. Le problème

- Les emprunteurs hésitent à emprunter du matériel à quelqu'un qu'ils ne connaissent pas :
  rien ne leur permet de savoir si un prêteur est fiable.
- Les prêteurs sérieux n'ont aucun moyen de « se faire une réputation ».
- **Signal** : lors d'une enquête auprès des utilisateurs de GearShare, 6 utilisateurs sur 10
  disent hésiter à emprunter à un inconnu ; plusieurs prêteurs regrettent de ne pas pouvoir
  se faire une réputation.

## 2. L'hypothèse et la métrique

> *Si nous affichons sur chaque annonce la note moyenne laissée par les anciens emprunteurs,
> alors les étudiants hésiteront moins à réserver du matériel à un inconnu.*

- **Métrique** : le taux de conversion « consultation d'une annonce → réservation », comparé
  entre les annonces qui ont au moins un avis et celles qui n'en ont pas, sur un mois.
- Métrique secondaire : la part des prêts terminés qui reçoivent un avis (si elle est très
  faible, la réputation n'aura pas assez de données pour servir).

## 3. Les utilisateurs concernés

- **Emprunteur** : veut savoir à qui il emprunte avant de réserver, et pouvoir dire comment
  s'est passé son prêt.
- **Prêteur** (propriétaire du matériel) : veut indiquer que le prêt est fini (matériel
  rendu) et que ses bons prêts se voient sur ses annonces.
- **Visiteur** (non connecté) : consulte les annonces et leur réputation.

## 4. User stories et critères d'acceptation

### US-01 — Clôturer un prêt

En tant que prêteur, je veux déclarer qu'un prêt est terminé afin que l'emprunteur puisse
laisser un avis.

```text
AC-01.1  Given une réservation active sur un matériel qui m'appartient
         When  je clôture le prêt
         Then  la réservation passe au statut « terminée »

AC-01.2  Given une réservation active
         When  un visiteur non connecté tente de clôturer le prêt
         Then  l'action est refusée : il doit se connecter, et la réservation reste active

AC-01.3  Given une réservation active sur un matériel qui ne m'appartient pas
         (je suis l'emprunteur, ou un autre utilisateur)
         When  je tente de clôturer le prêt
         Then  l'action est refusée faute de droits, et la réservation reste active

AC-01.4  Given une réservation annulée ou déjà terminée, sur mon matériel
         When  je tente de clôturer le prêt
         Then  l'action est refusée (seul un prêt en cours peut être clôturé)
               et le statut ne change pas

AC-01.5  Given une réservation qui n'existe pas
         When  je tente de la clôturer
         Then  on m'indique qu'elle est introuvable
```

### US-02 — Laisser un avis

En tant qu'emprunteur, je veux noter un prêt terminé afin d'aider les autres étudiants à
choisir à qui emprunter.

```text
AC-02.1  Given un prêt terminé dont je suis l'emprunteur, sans avis
         When  je laisse une note de 4 et un commentaire
         Then  l'avis est enregistré avec cette note et ce commentaire

AC-02.2  Given un prêt terminé dont je suis l'emprunteur, sans avis
         When  je laisse une note sans commentaire
         Then  l'avis est enregistré (le commentaire est facultatif)

AC-02.3  Given un prêt terminé
         When  un visiteur non connecté tente de laisser un avis
         Then  l'action est refusée : il doit se connecter, et aucun avis n'est créé

AC-02.4  Given un prêt terminé dont je ne suis pas l'emprunteur (je suis le prêteur,
         ou un autre utilisateur)
         When  je tente de laisser un avis
         Then  l'action est refusée faute de droits, et aucun avis n'est créé

AC-02.5  Given un prêt encore en cours, ou annulé, dont je suis l'emprunteur
         When  je tente de laisser un avis
         Then  l'action est refusée : le prêt n'est pas terminé

AC-02.6  Given un prêt terminé sur lequel j'ai déjà laissé un avis
         When  je tente d'en laisser un second
         Then  l'action est refusée et le premier avis est inchangé

AC-02.7  Given un prêt terminé dont je suis l'emprunteur
         When  je laisse une note hors de 1 à 5 (0, 6) ou non entière (3,5)
         Then  la saisie est refusée comme invalide, et aucun avis n'est créé

AC-02.8  Given une réservation qui n'existe pas
         When  je tente d'y laisser un avis
         Then  on m'indique qu'elle est introuvable
```

### US-03 — Voir la réputation sur une annonce

En tant qu'emprunteur (même non connecté), je veux voir la note moyenne et le nombre d'avis
d'un matériel afin de décider si je le réserve.

```text
AC-03.1  Given un matériel dont les prêts ont reçu deux avis, notés 4 et 5
         When  je consulte son annonce (liste et page de détail)
         Then  je vois une note moyenne de 4,5 et « 2 avis »

AC-03.2  Given un matériel qui n'a reçu aucun avis
         When  je consulte son annonce
         Then  je vois qu'il n'a pas encore d'avis (0 avis, pas de moyenne)

AC-03.3  Given un matériel avec des avis
         When  je consulte son annonce sans être connecté
         Then  je vois quand même la moyenne et le nombre d'avis

AC-03.4  Given deux matériels, dont un seul a reçu des avis
         When  je consulte l'annonce de l'autre
         Then  les avis du premier ne comptent pas dans sa réputation
```

## 5. Hors périmètre

- **Modifier ou supprimer un avis** : un avis est définitif (décision du MVP).
- **Noter l'emprunteur** (le prêteur qui note l'emprunteur) : V2.
- **Modération** des commentaires (signalement, masquage) : plus tard.
- Afficher la liste des commentaires sur l'annonce : V2 (le MVP affiche la moyenne et le
  nombre).
- Réputation agrégée par **prêteur** (toutes ses annonces) : V2.
- Clôture automatique d'un prêt à sa date de fin : plus tard.
- Notifications (« laissez un avis ») : plus tard.

## 6. Évaluation technique

### 6.1. Impacts par couche

| Couche | Impact |
|---|---|
| Base de données (tables, contraintes, migration) | Nouvelle table `avis` : `reservation_id` (clé étrangère vers `reservations`, `UNIQUE`), `note` (`CHECK` entre 1 et 5), `commentaire` (texte, facultatif), `created_at`. Une migration Alembic avec `downgrade()`. Aucune donnée existante à migrer. Le statut `terminee` existe déjà dans la contrainte `ck_reservations_statut`. |
| Modèle métier (règles, où elles sont vérifiées) | `ReservationService` : clôturer (propriétaire uniquement, réservation active uniquement). Nouveau service d'avis : emprunteur uniquement, prêt terminé, un seul avis. Ces règles vivent dans les services ; l'unicité et les bornes de la note sont aussi garanties par la base. |
| API (routes, codes de statut) | Clôture : on réutilise `PATCH /reservations/{id}` avec `{"statut": "terminee"}`. Avis : nouvelle route sous la réservation. Lecture des items enrichie de la moyenne et du nombre d'avis. |
| Autorisation (qui a le droit de quoi) | Clôturer : le propriétaire du matériel. Laisser un avis : l'emprunteur de la réservation. Voir la réputation : tout le monde. |
| Frontend (écrans, formulaires) | Page de détail : bouton « Clôturer le prêt » sur les réservations actives, formulaire d'avis sur les prêts terminés sans avis, moyenne et nombre d'avis. Liste : moyenne et nombre d'avis. |
| Prérequis absents de l'existant | **Aucune route ne permet aujourd'hui de terminer une réservation** : `PATCH /reservations/{id}` n'accepte que `annulee`. C'est le prérequis de toute la feature. |

### 6.2. Risques

- **Sécurité** : un utilisateur qui note un prêt qui n'est pas le sien (gonfler une
  réputation) ; l'identité doit venir du jeton. Un prêteur pourrait clôturer puis faire
  noter par un faux compte : non traité dans le MVP (la modération est hors périmètre).
- **Données existantes** : aucune table modifiée, seulement une table ajoutée ; le
  `downgrade()` supprime la table `avis` et donc les avis déposés.
- **Performance** : calculer la moyenne pour chaque item d'une liste peut provoquer un N+1.
  Il faut la calculer dans la même requête que la liste.

### 6.3. Taille estimée

**M** : une table, une règle d'autorisation nouvelle, un prérequis (clôture), une lecture
agrégée et deux formulaires dans le frontend. Rien de nouveau dans la stack.

## 7. Options et compromis

| Question | Option A | Option B | Décision et raison |
|---|---|---|---|
| Quand un prêt est-il terminé ? | Le prêteur le clôture explicitement | Automatiquement après la date de fin | **A** : le prêteur est le seul à savoir que le matériel est revenu ; une clôture par date ferait noter des prêts où l'objet n'est pas rendu. |
| Qui peut laisser un avis ? | L'emprunteur seulement | L'emprunteur et le prêteur | **A** : le problème vient des emprunteurs qui hésitent ; noter l'emprunteur est une autre feature (V2). |
| Combien d'avis par réservation ? | Un seul | Plusieurs | **Un seul** : sinon un emprunteur pourrait faire monter ou descendre la note seul. Garanti par une contrainte `UNIQUE` en base. |
| Un avis est-il modifiable ? | Non | Oui, pendant 7 jours | **Non** pour le MVP : moins de code et moins de règles ; on verra si les utilisateurs le demandent. |
| Forme de l'avis | Note entière 1 à 5 + commentaire facultatif | Pouce haut / bas | **Note 1 à 5** : c'est ce que les utilisateurs connaissent, et une moyenne est plus parlante. |
| Où est la réputation ? | Moyenne et nombre calculés à la lecture | Colonnes `note_moyenne` stockées et mises à jour | **Calculées à la lecture** : pas de donnée dupliquée qui pourrait se désynchroniser ; le volume est faible. À revoir si la liste devient lente. |
| Réputation de quoi ? | Du matériel (annonce) | Du prêteur | **Du matériel** pour le MVP : c'est sur l'annonce que la décision se prend ; le prêteur viendra en V2. |

## 8. MVP et itérations suivantes

- **MVP** : US-01 (clôturer), US-02 (laisser un avis), US-03 (voir la réputation sur
  l'annonce).
- **V2** : le prêteur note l'emprunteur ; réputation par prêteur ; affichage des
  commentaires sur l'annonce.
- **Plus tard / backlog** : modération, clôture automatique, notifications, modification
  d'un avis.

## 9. Questions ouvertes

- Faut-il interdire de clôturer un prêt avant sa date de début ? (Non pour le MVP : le
  prêteur décide.)
- Que faire des avis si le matériel est supprimé ? (Ils disparaissent avec les
  réservations, par la cascade existante ; à rediscuter si la réputation passe au prêteur.)
