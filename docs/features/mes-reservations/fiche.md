# Fiche feature — Mes réservations

**Statut** : validée
**Auteurs** : Asmae, avec Claude Code (agent)
**Date** : 2026-12-19

## 1. Le problème

- **Problème principal** : un étudiant ne peut pas retrouver l'ensemble de ses prêts et de ses
  emprunts. Il doit se souvenir des objets concernés et les rouvrir un par un. Il peut donc
  oublier un prêt à clôturer ou un avis à laisser.
- **Problème secondaire, à corriger obligatoirement** : n'importe quel utilisateur connecté
  peut savoir qui emprunte quoi et à quelles dates. C'est une fuite de données, trouvée en
  lisant le code.
- **Signal** : pour le problème principal, c'est une **supposition** fondée sur notre propre
  usage. Pendant nos recettes, il fallait rouvrir chaque objet pour retrouver ses
  réservations. Nous n'avons pas de chiffre.

## 2. L'hypothèse et la métrique

> *Si nous réunissons les prêts et les emprunts d'un étudiant au même endroit, alors les
> emprunteurs retrouveront plus facilement leurs prêts terminés et laisseront plus souvent un
> avis.*

- **Métrique** : la part des prêts terminés qui reçoivent un avis, comparée avant et après la
  mise en service. Elle se calcule avec les données existantes.
- **Limite** : rendre les avis publics peut aussi changer l'envie d'en laisser un. Comme tout
  est livré ensemble, **on ne pourra pas séparer l'effet des nouvelles pages de celui des avis
  publics** : une évolution de la métrique ne prouvera pas, à elle seule, l'hypothèse.

## 3. Les utilisateurs concernés

Un même étudiant est souvent prêteur et emprunteur.

- **Prêteur** : veut savoir à qui il a prêté chaque objet, à quelles dates, ce qui reste à
  clôturer et ce que les emprunteurs en ont pensé.
- **Emprunteur** : veut retrouver ce qu'il a emprunté, à qui, et les avis qu'il a laissés.
- **Étudiant qui consulte un objet** : veut connaître les créneaux déjà pris pour choisir des
  dates libres, et lire les avis.
- **Visiteur** (non connecté) : lit les avis, mais ne voit aucun créneau, comme aujourd'hui.

## 4. User stories et critères d'acceptation

**Règle générale : les avis sont publics, les réservations sont privées.**

Statuts affichés, partout où une réservation apparaît :

| Situation | Statut affiché |
|---|---|
| Demande sans réponse du prêteur | en attente |
| Demande acceptée, pas encore payée | paiement requis |
| Demande refusée par le prêteur | refusée |
| Confirmée, avant la date de début | à venir |
| Confirmée, de la date de début à la date de fin incluse | en cours |
| Confirmée, date de fin dépassée | à clôturer |
| Clôturée, quelles que soient les dates | terminée |
| Annulée, quelles que soient les dates | annulée |

Une réservation est « confirmée » quand elle est payée. Les trois premiers statuts viennent des
features [demandes-reservation](../demandes-reservation/fiche.md) et
[paiement-stripe](../paiement-stripe/fiche.md) ; ils ont été ajoutés ici à
l'[intégration dans main](integration.md).

« Aujourd'hui » est toujours la date du jour à l'heure de Paris.

Les pages des US-01 à US-03 se consultent sans rien saisir : les refus « doublon » et « donnée
invalide » ne s'y appliquent pas. Ils sont couverts par l'US-05, qui contient le formulaire
d'avis.

### US-01 — Accéder à mes réservations

En tant qu'étudiant connecté, je veux une entrée unique vers mes prêts et mes emprunts afin de
ne plus chercher objet par objet.

```text
AC-01.1  Given je suis connecté
         When  j'ouvre « Mes réservations » depuis le menu
         Then  je vois deux liens, « Mes prêts » et « Mes emprunts »,
               et chacun mène à sa page

AC-01.2  Given je ne suis pas connecté
         When  je regarde le menu
         Then  le lien « Mes réservations » n'y figure pas

AC-01.3  Given je ne suis pas connecté
         When  j'ouvre directement l'adresse de « Mes réservations », « Mes prêts »
               ou « Mes emprunts »
         Then  aucune réservation n'est affichée et je dois me connecter,
               puis j'arrive sur la page demandée
```

### US-02 — Voir mes prêts

En tant que prêteur, je veux voir, objet par objet, toutes les fois où je l'ai prêté afin de
suivre mes prêts.

```text
AC-02.1  Given deux de mes objets ont chacun plusieurs réservations
         When  j'ouvre « Mes prêts »
         Then  chaque objet apparaît une seule fois, avec toutes ses réservations ;
               pour chacune je vois le nom affiché de l'emprunteur, les dates
               et le statut

AC-02.2  Given mes objets ont des réservations dans chacun des huit statuts
         du tableau ci-dessus
         When  j'ouvre « Mes prêts »
         Then  toutes sont affichées, chacune avec le statut du tableau ci-dessus

AC-02.3  Given un prêt terminé a reçu un avis et un autre n'en a pas
         When  j'ouvre « Mes prêts »
         Then  je vois la note et le commentaire (s'il existe) du premier,
               et le second est affiché sans avis

AC-02.4  Given un de mes objets n'a jamais été réservé
         When  j'ouvre « Mes prêts »
         Then  cet objet n'apparaît pas

AC-02.5  Given mes objets ont des réservations à des dates différentes
         When  j'ouvre « Mes prêts »
         Then  les réservations d'un objet vont de la date de début la plus récente
               à la plus ancienne, et les objets sont classés selon leur réservation
               la plus récente

AC-02.6  Given aucun de mes objets n'a été réservé
         When  j'ouvre « Mes prêts »
         Then  un message m'indique que je n'ai encore aucun prêt

AC-02.7  Given un objet figure dans « Mes prêts »
         When  je regarde la page
         Then  un lien mène à la page de l'objet, et aucune action (annuler, clôturer,
               laisser un avis) n'est proposée

AC-02.8  Given un autre utilisateur a prêté un objet à quelqu'un d'autre que moi
         When  j'ouvre « Mes prêts »
         Then  ni cet objet ni ce prêt n'apparaissent

AC-02.9  Given mes objets ont au total plus de 100 réservations
         When  j'ouvre « Mes prêts »
         Then  toutes sont affichées, sans coupure
```

### US-03 — Voir mes emprunts

En tant qu'emprunteur, je veux voir tout ce que j'ai emprunté afin de suivre mes emprunts et
de retrouver mes avis.

```text
AC-03.1  Given j'ai réservé des objets de plusieurs propriétaires
         When  j'ouvre « Mes emprunts »
         Then  je vois chaque réservation avec l'objet, le nom affiché du propriétaire,
               les dates et le statut

AC-03.2  Given j'ai des réservations dans chacun des huit statuts du tableau ci-dessus
         When  j'ouvre « Mes emprunts »
         Then  toutes sont affichées, chacune avec le statut du tableau ci-dessus

AC-03.3  Given une de mes réservations confirmées commence aujourd'hui
         et une autre finit aujourd'hui
         When  j'ouvre « Mes emprunts »
         Then  les deux sont « en cours »

AC-03.4  Given une de mes réservations confirmées a fini hier
         When  j'ouvre « Mes emprunts »
         Then  elle est « à clôturer »

AC-03.5  Given j'ai laissé un avis sur un emprunt terminé et pas sur un autre
         When  j'ouvre « Mes emprunts »
         Then  je vois ma note et mon commentaire (s'il existe) sur le premier,
               et le second est affiché sans avis

AC-03.6  Given j'ai des réservations à des dates différentes
         When  j'ouvre « Mes emprunts »
         Then  elles vont de la date de début la plus récente à la plus ancienne

AC-03.7  Given je n'ai jamais rien réservé
         When  j'ouvre « Mes emprunts »
         Then  un message m'indique que je n'ai encore aucun emprunt

AC-03.8  Given un emprunt figure dans « Mes emprunts »
         When  je regarde la page
         Then  un lien mène à la page de l'objet, et aucune action n'est proposée

AC-03.9  Given un autre utilisateur a réservé un objet
         When  j'ouvre « Mes emprunts »
         Then  sa réservation n'apparaît pas

AC-03.10 Given j'ai plus de 100 réservations
         When  j'ouvre « Mes emprunts »
         Then  toutes sont affichées, sans coupure
```

### US-04 — Garder les réservations privées

En tant que prêteur ou emprunteur, je veux que mes réservations ne soient visibles que par les
personnes concernées afin que personne d'autre ne sache ce que j'emprunte ou prête.

```text
AC-04.1  Given des réservations dont je suis l'emprunteur, d'autres sur mes objets,
         et d'autres qui ne me concernent pas
         When  je demande la liste des réservations
         Then  je n'obtiens que celles dont je suis l'emprunteur ou le propriétaire
               de l'objet

AC-04.2  Given une réservation dont je suis l'emprunteur ou le propriétaire de l'objet
         When  je la consulte
         Then  j'en vois le détail

AC-04.3  Given une réservation qui ne me concerne pas
         When  je tente de la consulter
         Then  l'accès est refusé faute de droits, et rien de son contenu n'est révélé

AC-04.4  Given une réservation qui n'existe pas
         When  je tente de la consulter
         Then  on m'indique qu'elle est introuvable

AC-04.5  Given une réservation existe
         When  un visiteur non connecté tente de la consulter, ou d'obtenir la liste
               des réservations ou les créneaux d'un objet
         Then  l'accès est refusé : il doit se connecter

AC-04.6  Given un objet a des réservations faites par d'autres utilisateurs
         When  je consulte ses créneaux en étant connecté
         Then  je vois les dates et le statut de chacun, mais rien qui identifie
               l'emprunteur

AC-04.7  Given un de mes objets est réservé
         When  je consulte sa page
         Then  je ne vois pas non plus le nom de l'emprunteur
               (je le trouve dans « Mes prêts »)

AC-04.8  Given un objet a des réservations
         When  un visiteur non connecté consulte sa page
         Then  il voit l'objet, mais aucun créneau

AC-04.9  Given un objet a plus de 100 réservations
         When  je consulte sa page en étant connecté
         Then  les créneaux vont de la date de début la plus récente à la plus ancienne,
               et les plus récents ne manquent pas
```

### US-05 — Ne voir que les actions qui me sont permises

En tant qu'étudiant connecté, je veux ne voir sur la page d'un objet que les actions que j'ai
le droit de faire afin de ne pas essayer une action qui sera refusée.

```text
AC-05.1  Given une réservation confirmée, sur un objet qui m'appartient
         When  je consulte la page de l'objet
         Then  je vois « Annuler » et « Clôturer le prêt » pour cette réservation

AC-05.2  Given une réservation confirmée, dont je suis l'emprunteur
         When  je consulte la page de l'objet
         Then  je vois « Annuler » jusqu'à la veille de la date de début, plus rien ensuite,
               et jamais « Clôturer le prêt »
               (règle changée par l'US-06 de la fiche « Supprimer mon compte »)

AC-05.3  Given une demande ou une réservation qui ne me concerne pas, quel que soit son statut
         When  je consulte la page de l'objet
         Then  je ne vois aucun bouton

AC-05.4  Given une réservation terminée, annulée ou refusée
         When  l'emprunteur ou le propriétaire consulte la page de l'objet
         Then  ni « Annuler » ni « Clôturer le prêt » ne sont proposés

AC-05.5  Given un prêt terminé sans avis, dont je suis l'emprunteur
         When  je consulte la page de l'objet
         Then  je vois le formulaire d'avis pour ce prêt, avec la phrase
               « Votre avis sera public, sans votre nom »

AC-05.6  Given un prêt terminé sans avis, dont je ne suis pas l'emprunteur
         (je suis le propriétaire, ou un autre utilisateur)
         When  je consulte la page de l'objet
         Then  je ne vois pas le formulaire d'avis pour ce prêt

AC-05.7  Given un prêt terminé dont je suis l'emprunteur, avec un avis
         When  je consulte la page de l'objet
         Then  le formulaire n'est plus proposé pour ce prêt ; si je tente quand même
               un second avis, il est refusé et le premier est inchangé

AC-05.8  Given je n'ai pas le droit d'annuler, de clôturer ou de laisser un avis,
         et l'action ne m'est pas proposée
         When  je la tente quand même, sans passer par la page
         Then  elle est refusée faute de droits, et rien ne change
               (pour la réservation, voir AC-05.10 et AC-05.11)

AC-05.9  Given un prêt terminé sans avis, dont je suis l'emprunteur
         When  j'envoie une note invalide (0, 6 ou 3,5)
         Then  l'avis est refusé, aucun avis n'est créé, et la page affiche
               l'erreur avec ma saisie

AC-05.10 Given un objet disponible m'appartient
         When  je consulte sa page
         Then  le formulaire pour le réserver ne m'est pas proposé, alors qu'un autre
               utilisateur connecté le voit ; si je tente quand même de le réserver,
               c'est refusé et aucune réservation n'est créée

AC-05.11 Given un objet est indisponible
         When  un utilisateur connecté, propriétaire ou non, consulte sa page
         Then  il voit que l'objet est indisponible et le formulaire pour le réserver
               ne lui est pas proposé ; s'il tente quand même de le réserver,
               c'est refusé et aucune réservation n'est créée

AC-05.12 Given une demande en attente
         When  je consulte la page de l'objet
         Then  si l'objet m'appartient, je vois « Accepter » et « Refuser » ;
               si j'ai fait la demande, je vois seulement « Retirer la demande »

AC-05.13 Given une demande acceptée, pas encore payée
         When  je consulte la page de l'objet
         Then  si j'ai fait la demande, je vois seulement le bouton pour payer ;
               si l'objet m'appartient, je ne vois aucun bouton
```

### US-06 — Lire les avis d'un objet

En tant qu'étudiant ou visiteur, je veux lire les avis complets d'un objet afin de décider si
je le réserve.

```text
AC-06.1  Given un objet a reçu un avis avec une note et un commentaire
         When  un visiteur non connecté consulte la page de l'objet
         Then  il voit, dans une section « Avis », la note, le commentaire
               et la date de l'avis

AC-06.2  Given un objet a reçu un avis
         When  je consulte sa page, connecté ou non
         Then  la section « Avis » ne montre ni le nom de l'auteur ni les dates du prêt

AC-06.3  Given un objet a reçu plusieurs avis
         When  je consulte sa page
         Then  tous les avis sont affichés, du plus récent au plus ancien

AC-06.4  Given un objet a reçu un avis sans commentaire
         When  je consulte sa page
         Then  je vois sa note et sa date

AC-06.5  Given un objet n'a reçu aucun avis
         When  je consulte sa page
         Then  je vois qu'il n'a pas encore d'avis

AC-06.6  Given un objet a des prêts terminés avec avis
         When  je consulte sa page en étant connecté
         Then  le tableau des créneaux n'indique pas quel créneau a reçu un avis

AC-06.7  Given deux objets, dont un seul a reçu des avis
         When  je consulte la page de l'autre
         Then  les avis du premier n'y apparaissent pas

AC-06.8  Given un commentaire contient du code HTML
         When  je consulte une page qui l'affiche
         Then  il apparaît comme du texte et n'est pas exécuté

AC-06.9  Given un objet n'existe pas
         When  je tente de consulter ses avis
         Then  on m'indique qu'il est introuvable
```

## 5. Hors périmètre

- Les actions sur les nouvelles pages : annuler, clôturer et laisser un avis restent sur la
  page de l'objet.
- Un compteur ou un résumé sur la page « Mes réservations ».
- La pagination, les filtres, la recherche et l'export.
- Toute modification des règles d'annulation et de clôture : seul l'affichage change.
- La modification, la suppression et la modération des avis.
- La réponse du prêteur à un avis, et les avis sur l'emprunteur.
- Les notifications, les rappels et la clôture automatique.
- L'enregistrement de la date de clôture d'un prêt.
- La conservation de l'historique après la suppression d'un objet.
- La messagerie et l'affichage de l'email : seul le nom affiché est montré.

### Limites connues

- **Anonymat partiel des avis** : le nom de l'auteur n'est pas public, mais le prêteur le
  connaît, car « Mes prêts » montre l'avis à côté du nom de l'emprunteur. Sur un objet très peu
  prêté, un utilisateur connecté peut aussi deviner à quel créneau correspond un avis.
- **Objet supprimé** : ses réservations et ses avis sont supprimés avec lui. Ils disparaissent
  donc aussi de « Mes emprunts » chez l'emprunteur, comme aujourd'hui dans les données.

## 6. Évaluation technique

### 6.1. Impacts par couche

| Couche | Impact |
|---|---|
| Base de données (tables, contraintes, migration) | Aucune migration prévue. « À venir », « en cours » et « à clôturer » se déduisent des dates d'une réservation `active` ; les autres statuts stockés sont affichés tels quels. |
| Modèle métier (règles, où elles sont vérifiées) | `ReservationService` : lecture limitée à l'emprunteur et au propriétaire, listes « mes prêts » et « mes emprunts ». Lecture publique des avis d'un objet. Calcul du statut affiché (date du jour à Paris) et des actions permises (réserver, annuler, clôturer, laisser un avis). Règles de réservation, d'annulation, de clôture et d'avis inchangées. |
| API (routes, codes de statut) | `GET /reservations` et `GET /reservations/{id}` limités aux personnes concernées (403 sur le détail). Nouvelle lecture séparée des créneaux d'un objet : sans emprunteur, avec le statut affiché et les actions permises, les plus récents en premier. Nouvelles lectures des prêts, des emprunts, des avis publics et de l'action permise sur un objet (le réserver ou non). Le contrat change : la page d'un objet lit les réservations des autres et devra être adaptée. Les tests existants, eux, ne lisent que des réservations qui concernent l'utilisateur connecté : aucun ne couvre la fuite, et `test_autorisations.py` sera à compléter. |
| Autorisation (qui a le droit de quoi) | Détail d'une réservation : emprunteur et propriétaire. Créneaux sans identité et action permise sur un objet : tout utilisateur connecté. Avis sans auteur : tout le monde. L'identité vient toujours du jeton. |
| Frontend (écrans, formulaires) | Lien dans le menu, page « Mes réservations » et ses deux sous-pages. Page d'un objet : section « Avis », colonne « Avis » retirée, nouveaux libellés de statut, boutons, formulaire d'avis et formulaire de réservation selon les droits, phrase sur l'avis public. |
| Prérequis absents de l'existant | Aucune lecture ne renvoie le **commentaire** d'un avis (`AvisResume` ne contient que la note). Aucune route publique ne liste les avis. Aucune route ne liste les réservations d'un utilisateur. `ReservationRead` ne contient ni l'objet ni les noms. Aucune réponse n'indique les actions permises à l'utilisateur, et le frontend ne sait pas qui est connecté. La page d'un objet ne charge que ses 100 réservations les plus anciennes : à corriger ici. |

### 6.2. Risques

- **Sécurité** :
  - oublier un chemin de lecture laisserait la fuite ouverte : la liste, le détail **et** les
    créneaux doivent être vérifiés ;
  - masquer un bouton ne protège rien : le backend doit continuer de refuser ;
  - des commentaires libres deviennent publics sans modération.
- **Données existantes** : les commentaires déjà enregistrés deviennent publics. C'est accepté,
  car ce ne sont que des données de recette.
- **Performance** :
  - « Mes prêts » et « Mes emprunts » affichent tout, sans pagination : la page peut devenir
    lente pour un utilisateur très actif ;
  - la section « Avis » affiche aussi tous les avis : la liste peut devenir longue pour un
    objet très prêté ;
  - objet, propriétaire, emprunteur et avis sont affichés dans des listes : risque de N+1.
- **Fusion** : la branche part de `feature/mon-compte`, qui sera fusionnée dans `main` avant elle.
  Si `feature/mon-compte` change d'ici là, il faudra remettre cette branche à jour.

### 6.3. Taille estimée

**L** : pas de migration ni de nouvelle technologie, mais six user stories, un contrat d'API
existant à restreindre, des tests à adapter, trois nouvelles pages et une page d'objet à
revoir.

## 7. Options et compromis

| Question | Option A | Option B | Décision et raison |
|---|---|---|---|
| Quelle métrique principale ? | Part des prêts terminés qui reçoivent un avis | Part des prêts clôturés dans les 7 jours | **A** : calculable avec les données existantes. B demande une date de clôture, donc une migration ; c'est une piste pour plus tard. |
| Quelles réservations afficher ? | Toutes, avec leur statut | Seulement celles en cours | **A** : le but est de retrouver l'ensemble de ses prêts et emprunts. |
| Que faire d'un objet jamais prêté ? | Ne pas l'afficher | L'afficher sans prêt | **A** : la page liste des prêts, pas des objets. |
| Où sont les actions ? | Sur la page de l'objet, avec un lien | Aussi sur les nouvelles pages | **A** : elles y existent déjà, inutile de les dupliquer. |
| Que contient « Mes réservations » ? | Deux liens | Deux liens et un résumé | **A** : la page sert seulement à choisir entre prêts et emprunts. |
| Corriger quelles lectures ? | La liste et le détail | La liste seulement | **A** : le détail montre les mêmes données à tout utilisateur connecté. |
| Réponse pour une réservation qui ne me concerne pas ? | « Pas le droit » | « Introuvable » | **A** : cohérent avec annuler et clôturer ; l'existence des créneaux est déjà visible sur la page de l'objet. |
| Qui voit le nom de l'emprunteur sur la page d'un objet ? | Personne | Le propriétaire | **A** : une règle unique et simple ; le propriétaire trouve le nom dans « Mes prêts ». |
| Que voit un visiteur dans le menu ? | Pas de lien | Un lien vers la connexion | **A** : la page ne lui sert à rien ; l'adresse directe passe par la connexion. |
| Nom d'un prêt non clôturé après sa date de fin ? | « à clôturer » | « en retard » | **A** : le matériel est peut-être déjà rendu sans que le prêteur ait clôturé. |
| Où utiliser les nouveaux libellés de statut ? | Partout | Seulement sur les nouvelles pages | **A** : une même réservation garde le même statut d'une page à l'autre. |
| Quel ordre ? | Date de début, de la plus récente à la plus ancienne | Date de création | **A** : c'est la date qui compte pour l'utilisateur, et la date de création n'est pas enregistrée. |
| Paginer les deux pages ? | Non, tout afficher | Oui | **A** : volumes faibles, et une coupure séparerait les prêts d'un même objet. Risque noté en 6.2. |
| Qui voit un avis complet ? | Tout le monde, sans l'auteur | Le prêteur et l'emprunteur seulement | **A** : les avis sont publics, les réservations sont privées. Les commentaires étaient prévus en V2 dans la fiche avis. |
| Que faire des commentaires existants ? | Les rendre publics | Ne publier que les nouveaux | **A** : ce ne sont que des données de recette. Le formulaire prévient pour les suivants. |
| Quelle date sur un avis public ? | Celle de l'avis | Celles du prêt | **A** : les dates du prêt révéleraient un créneau au visiteur. |
| Où afficher les avis ? | Dans une section séparée | Dans le tableau des créneaux | **A** : un avis n'est pas rattaché à un créneau précis, et le visiteur peut le lire sans voir les créneaux. |
| Garder l'historique d'un objet supprimé ? | Non, comme aujourd'hui | Oui | **A** : changer la suppression est une autre feature. Noté dans les limites connues. |
| Livrer en une ou plusieurs fois ? | Tout dans le MVP | Les pages d'abord | **A** : pages, confidentialité, boutons et avis sont liés par la même règle. |
| Comment la page d'un objet sait-elle quelles actions proposer ? | Le backend indique les actions permises | Le frontend compare avec l'utilisateur connecté | **A** : les règles restent à un seul endroit. |
| Qui calcule « à venir », « en cours » et « à clôturer » ? | Le backend | Le frontend | **A** : on peut tester le calcul avec pytest. |
| À qui proposer le formulaire de réservation ? | Seulement si le backend indique que c'est permis : pas au propriétaire, ni pour un objet indisponible | À tout le monde, et le backend refuse ensuite | **A** : même règle que pour les boutons. Défaut trouvé pendant la recette. |
| Et pour un visiteur non connecté ? | Garder le formulaire, même si l'objet est indisponible | Le remplacer par un lien de connexion, ou par « pas disponible » | **B**, décidé à l'intégration dans `main` (c'était A) : le visiteur ne remplit plus un formulaire pour rien. |
| Quel jour est « aujourd'hui » ? | Heure de Paris | Heure du serveur | **A** : c'est l'heure des utilisateurs ; avec celle du serveur, le statut pourrait changer avec une ou deux heures de retard. |
| D'où viennent les créneaux d'un objet ? | Une lecture séparée, sans emprunteur | La liste actuelle, filtrée par objet | **A** : la frontière entre public et privé est nette, le risque de fuite est plus faible. |
| Que faire de la limite des 100 réservations sur la page d'un objet ? | La corriger ici, les plus récentes en premier | La laisser en limite connue | **A** : aujourd'hui, ce sont les créneaux les plus récents qui manquent, donc les plus utiles pour choisir des dates. |
| Combien d'avis afficher sur la page d'un objet ? | Tous | Seulement les plus récents | **A** : même choix que pour les deux pages. Risque d'une liste longue noté en 6.2. |

## 8. MVP et itérations suivantes

- **MVP** : US-01 à US-06, livrées ensemble.
- **V2** : pagination et filtres si les volumes le demandent ; modération des avis.
- **Plus tard / backlog** : date de clôture et part des prêts clôturés dans les 7 jours ;
  rappels ; avis sur l'emprunteur ; réponse du prêteur ; historique conservé après la
  suppression d'un objet.

## 9. Questions ouvertes

Aucune : toutes ont été tranchées (voir section 7).
