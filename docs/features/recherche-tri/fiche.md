# Fiche feature — Rechercher et trier les annonces

**Statut** : validée
**Auteurs** : Équipe GearShare
**Date** : 2026-12-20

## 1. Le problème

Par ordre de priorité :

1. Un étudiant qui a besoin d'un objet précis ne peut pas aller directement à cet objet. Il doit
   faire défiler les annonces, et celle qu'il cherche peut ne jamais apparaître.
2. Quand plusieurs objets lui conviennent, il a du mal à les comparer par prix et par note.

- **Signal** : c'est une supposition, basée sur notre propre usage. Aucun retour d'utilisateur n'a
  été recueilli. Elle s'appuie sur un fait vérifiable : la page des annonces n'affiche que les
  20 plus anciennes, et la 21e n'est pas accessible depuis cette page.

## 2. L'hypothèse et la métrique

> *Si nous permettons de rechercher un objet par mot clé, de trier les annonces par prix ou par note
> et de toutes les parcourir, alors les étudiants trouveront plus facilement un objet qui leur
> convient et enverront des demandes pour des objets plus variés.*

- **Métrique principale** : la part des objets proposés qui ont au moins une demande de réservation
  sur une période de 30 jours, comparée avant et après la mise en service.
- **Calcul** : la date d'envoi d'une demande n'est pas enregistrée. Une demande est donc rattachée à
  la période qui contient sa **date de début de réservation**, quel que soit son statut.
- **Mesure idéale, non collectée** : la part des recherches suivies d'une demande de réservation.
  Rien n'enregistre les recherches aujourd'hui, et cette feature ne l'ajoute pas.

**Limites de la métrique**

- Une demande envoyée avant la mise en service peut concerner une réservation qui commence après.
- La part dépend aussi d'autres causes, comme la période de l'année ou le nombre d'inscrits.
- Les objets effacés de la base n'y figurent plus, ni leurs demandes.

## 3. Les utilisateurs concernés

- **Emprunteur** : veut trouver un objet précis, puis choisir entre ceux qui lui conviennent.
- **Prêteur** : veut comparer les prix d'objets semblables au sien. Il voit ses propres objets dans
  les résultats, comme aujourd'hui.
- **Visiteur** (non connecté) : a exactement les mêmes possibilités qu'un étudiant connecté.

## 4. User stories et critères d'acceptation

Dans ces critères :

- un objet **correspond** à une recherche si chaque mot recherché figure dans son titre ou sa
  description ;
- la **note** est la note moyenne affichée sur l'annonce, arrondie à une décimale.

Deux cas de refus habituels ne s'appliquent pas. **Pas le droit** : la recherche est ouverte à tous.
**Doublon** : elle ne crée rien.

### US-01 — Rechercher un objet par mot clé

En tant qu'emprunteur, connecté ou non, je veux rechercher un objet par mot clé afin d'aller
directement à ce dont j'ai besoin.

```text
AC-01.1  Given un objet « Vélo de ville » et un objet « Perceuse »
         When  je recherche « vélo »
         Then  je vois « Vélo de ville » et je ne vois pas « Perceuse »

AC-01.2  Given un objet dont la description contient « camping », mais pas le titre
         When  je recherche « camping »
         Then  je vois cet objet

AC-01.3  Given un objet « Vélo de ville » et un objet « Vélo de course », sans description
         When  je recherche « ville vélo »
         Then  je vois seulement « Vélo de ville » : tous les mots sont exigés, quel que soit
               leur ordre

AC-01.4  Given un objet « Vélo de ville »
         When  je recherche « VILLE »
         Then  je vois cet objet : les majuscules ne comptent pas

AC-01.5  Given un objet « Lot de vélos »
         When  je recherche « vélo »
         Then  je vois cet objet : une partie de mot suffit

AC-01.6  Given un objet « Remise 50% » et un objet « Perceuse », sans description
         When  je recherche « % »
         Then  je vois seulement « Remise 50% »

AC-01.7  Given un objet « cable_usb » et un objet « Perceuse », sans description
         When  je recherche « _ »
         Then  je vois seulement « cable_usb »

AC-01.8  Given des objets sont proposés
         When  je lance une recherche vide ou composée uniquement d'espaces
         Then  toutes les annonces me sont proposées, sans message d'erreur

AC-01.9  Given aucun objet ne correspond à « trottinette »
         When  je recherche « trottinette »
         Then  un message indique qu'il n'y a aucun résultat pour « trottinette », avec un lien
               vers toutes les annonces

AC-01.10 Given des objets sont proposés
         When  je recherche un texte de plus de 120 caractères
         Then  la recherche est refusée avec un message qui donne la limite, ma saisie est
               conservée et aucune annonce n'est affichée

AC-01.11 Given des objets sont proposés
         When  je recherche un texte d'exactement 120 caractères, ou d'un seul caractère
         Then  la recherche est acceptée

AC-01.12 Given un visiteur non connecté et un étudiant connecté
         When  ils font la même recherche avec le même tri
         Then  ils voient les mêmes objets dans le même ordre

AC-01.13 Given je suis connecté et un de mes propres objets correspond à ma recherche
         When  je lance cette recherche
         Then  mon objet figure dans les résultats

AC-01.14 Given un objet correspond à ma recherche, mais son prêteur a supprimé son compte
         When  je lance cette recherche
         Then  je ne vois pas cet objet

AC-01.15 Given un objet indisponible correspond à ma recherche
         When  je lance cette recherche
         Then  je le vois, signalé comme indisponible
```

### US-02 — Trier les annonces

En tant qu'emprunteur, connecté ou non, je veux trier les annonces par prix ou par note afin de
comparer les objets et de choisir.

```text
AC-02.1  Given trois objets disponibles à 5 €, 12 € et 8 € par jour
         When  je trie par prix croissant
         Then  je les vois dans l'ordre 5 €, 8 €, 12 €

AC-02.2  Given les mêmes objets
         When  je trie par prix décroissant
         Then  je les vois dans l'ordre 12 €, 8 €, 5 €

AC-02.3  Given trois objets disponibles notés 3,0, 4,5 et 4,0
         When  je trie par meilleure note
         Then  je les vois dans l'ordre 4,5, 4,0, 3,0

AC-02.4  Given un objet disponible noté 1,0 et un objet disponible sans avis
         When  je trie par meilleure note
         Then  l'objet sans avis vient après l'objet noté 1,0

AC-02.5  Given deux objets disponibles affichés à 4,5, l'un avec 2 avis et l'autre avec 10
         When  je trie par meilleure note
         Then  celui qui a 10 avis vient en premier, même si sa moyenne avant arrondi est plus
               basse

AC-02.6  Given deux objets disponibles de même note et de même nombre d'avis, à 5 € et 8 € par jour
         When  je trie par meilleure note
         Then  celui à 5 € vient en premier

AC-02.7  Given deux objets disponibles au même prix, notés 4,0 et 4,8
         When  je trie par prix, croissant ou décroissant
         Then  celui noté 4,8 vient en premier

AC-02.8  Given un objet indisponible à 3 € et deux objets disponibles à 5 € et 8 € par jour
         When  je trie par prix croissant
         Then  je les vois dans l'ordre 5 €, 8 €, puis 3 €

AC-02.9  Given plusieurs objets indisponibles et plusieurs objets disponibles
         When  je choisis l'un des trois tris
         Then  les objets disponibles viennent tous en premier, et chaque groupe suit le tri choisi

AC-02.10 Given deux objets disponibles, l'un publié hier et l'autre aujourd'hui
         When  je consulte les annonces sans choisir de tri
         Then  celui publié aujourd'hui vient en premier

AC-02.11 Given je n'ai fait aucune recherche
         When  je choisis un tri
         Then  toutes les annonces sont triées

AC-02.12 Given j'ai recherché « vélo »
         When  je choisis un tri
         Then  je vois toujours les seuls résultats de « vélo », dans le nouvel ordre

AC-02.13 Given l'adresse de la page contient un tri qui n'existe pas
         When  j'ouvre cette page
         Then  les annonces s'affichent dans l'ordre par défaut, sans message d'erreur

AC-02.14 Given un programme interroge directement GearShare, sans passer par la page
         When  il demande un tri qui n'existe pas
         Then  sa demande est refusée comme invalide

AC-02.15 Given un objet indisponible publié aujourd'hui et un objet disponible publié hier
         When  je consulte les annonces sans choisir de tri
         Then  l'objet disponible vient en premier

AC-02.16 Given deux objets disponibles au même prix, l'un noté 1,0 et l'autre sans avis
         When  je trie par prix, croissant ou décroissant
         Then  l'objet sans avis vient après l'objet noté 1,0

AC-02.17 Given deux objets disponibles de même prix, de même note et de même nombre d'avis, l'un
               publié hier et l'autre aujourd'hui
         When  je choisis l'un des trois tris
         Then  celui publié aujourd'hui vient en premier
```

### US-03 — Parcourir toutes les annonces

En tant qu'emprunteur, connecté ou non, je veux passer d'une page de résultats à l'autre afin
qu'aucune annonce ne me soit inaccessible.

```text
AC-03.1  Given 21 objets sont proposés
         When  je consulte les annonces
         Then  j'en vois 20, avec un lien « suivant » et sans lien « précédent »

AC-03.2  Given 21 objets sont proposés et je suis sur la première page
         When  je choisis « suivant »
         Then  je vois le 21e objet, avec un lien « précédent » et sans lien « suivant »

AC-03.3  Given 20 objets ou moins sont proposés
         When  je consulte les annonces
         Then  je ne vois ni « précédent » ni « suivant »

AC-03.4  Given une recherche triée par prix croissant donne plus de 20 résultats
         When  je choisis « suivant », puis « précédent »
         Then  la recherche et le tri sont conservés à chaque page

AC-03.5  Given plus de 20 objets, dont plusieurs au même prix et avec la même note
         When  je parcours toutes les pages et qu'aucune annonce ne change entre-temps
         Then  je vois chaque objet une fois et une seule

AC-03.6  Given l'adresse de la page contient un numéro de page invalide (zéro, négatif ou texte)
         When  j'ouvre cette page
         Then  ce numéro n'est pas pris en compte : je vois la première page, sans message
               d'erreur, avec la même recherche et le même tri

AC-03.7  Given les annonces tiennent sur 2 pages
         When  j'ouvre la page 3
         Then  aucune annonce n'est affichée, et un message m'indique que cette page n'existe pas,
               avec un lien vers la première page

AC-03.8  Given je suis sur la page 3
         When  je lance une autre recherche ou je choisis un autre tri
         Then  je reviens à la première page
```

## 5. Hors périmètre

- Filtres : fourchette de prix, note minimale, établissement, disponibilité à certaines dates.
- Catégories d'objets.
- Recherche par nom de prêteur.
- Tolérance aux fautes de frappe, synonymes et suggestions pendant la saisie.
- Classement par pertinence, par exemple le titre avant la description.
- Recherches enregistrées et alertes.
- Collecte de statistiques sur les recherches.
- Tri par note la plus basse.
- Recherche sans tenir compte des accents (voir la question ouverte en section 9).

### Limites connues

- **Mots partiels** : « clé » trouve aussi un objet dont la description contient « Clément ».
- **Accents** : « velo » ne trouve pas « Vélo ».
- **Mot trouvé dans la description** : la liste n'affiche pas la description. La raison pour laquelle
  un objet figure dans les résultats n'est donc pas toujours visible.
- **Annonces qui changent pendant la lecture** : si un objet est ajouté ou retiré entre deux pages,
  un autre objet peut apparaître deux fois ou être sauté.

## 6. Évaluation technique

### 6.1. Impacts par couche

| Couche | Impact |
|---|---|
| Base de données (tables, contraintes, migration) | Aucune migration : le titre, la description, le prix, la disponibilité et la date de publication sont déjà dans `items`. |
| Modèle métier (règles, où elles sont vérifiées) | `ItemRepository.list_all` : recherche de chaque mot dans le titre ou la description, `%` et `_` traités comme des caractères ordinaires, tris et départage des égalités. La note (`note_moyenne`) et le nombre d'avis (`nombre_avis`) sont déjà calculés dans la requête de la liste. |
| API (routes, codes de statut) | `GET /items` existe, avec `q`, `disponible`, `skip` et `limit`. Elle gagne un paramètre de tri et une longueur maximale pour `q` ; une valeur invalide donne un 422. **Son ordre par défaut change** pour tous ses clients, du plus ancien au plus récent d'abord. **`q` change de sens** : tous les mots, dans le titre ou la description, au lieu de l'expression exacte dans le titre. |
| Autorisation (qui a le droit de quoi) | Aucun changement : la liste reste publique. |
| Frontend (écrans, formulaires) | Page des annonces : champ de recherche, choix du tri, liens « précédent » et « suivant », message sans résultat, message pour une saisie trop longue. Sans JavaScript, la recherche, le tri et la page sont portés par l'adresse. `list_items` dans `api_client.py` doit transmettre ces choix. |
| Prérequis absents de l'existant | **Aucun tri n'existe**, ni dans l'API ni sur la page. **La page n'utilise ni la recherche ni la pagination de l'API.** **L'API ne dit pas s'il reste des résultats** après la page demandée : le lien « suivant » en a besoin. **La date d'envoi d'une demande n'est pas enregistrée**, d'où le calcul de la métrique en section 2. |

### 6.2. Risques

- **Sécurité** :
  - Le mot recherché et le tri viennent de l'adresse : ils ne doivent jamais être insérés tels quels
    dans une requête SQL, et le tri doit faire partie d'une liste fermée.
  - Le mot recherché est réaffiché sur la page : il doit rester échappé.
- **Données existantes** : aucune donnée modifiée. Des tests existants vérifient l'ordre actuel de la
  liste, dont `test_lister_avec_skip_saute_les_premiers` et
  `test_la_pagination_ne_compte_pas_les_objets_retires`. Ils seront à adapter au nouvel ordre par
  défaut.
- **Performance** :
  - Chercher une partie de mot dans la description oblige à lire toutes les annonces. C'est acceptable
    avec le volume actuel.
  - Trier par note oblige à calculer la note de toutes les annonces trouvées, pas seulement celle des
    20 affichées. Les tris par prix aussi, car la note y départage les égalités.
  - La liste ne doit pas créer de N+1.

### 6.3. Taille estimée

**M** : aucune migration et aucune règle d'autorisation, mais trois tris avec leurs égalités, une
recherche à réécrire et une page qui doit conserver la recherche, le tri et la position.

## 7. Options et compromis

Les décisions ont été prises par l'équipe pendant le cadrage.

| Question | Option A | Option B | Décision et raison |
|---|---|---|---|
| Où chercher le mot ? | Dans le titre seulement | Dans le titre et la description | **B** : un objet se trouve aussi par son usage ou ses détails. On accepte des résultats moins précis. |
| Que faire avec plusieurs mots ? | Chercher l'expression exacte | Exiger tous les mots, dans n'importe quel ordre | **B** : « vélo ville » doit trouver « Vélo de ville ». |
| Accepter les mots partiels ? | Oui, comme aujourd'hui | Non, mots entiers seulement | **A** : « vélo » trouve « vélos ». Le cas « clé » / « Clément » est une limite connue. |
| Ignorer les accents ? | Oui, dans cette feature | Pas dans cette feature | **B** : cela demande sans doute une extension PostgreSQL et une migration. Le sujet reste en question ouverte. |
| Que faire de `%` et `_` ? | Des caractères ordinaires | Des jokers, comme aujourd'hui | **A** : chercher « % » ne doit pas renvoyer toutes les annonces. |
| Montrer les objets indisponibles ? | Oui, signalés comme tels | Non | **A** : l'étudiant sait que l'objet existe, et la liste les montre déjà ainsi. |
| Où les placer ? | À la fin, triés entre eux, même sans tri choisi | Mêlés aux autres | **A** : un objet indisponible ne doit pas arriver en tête, et une seule règle vaut pour tous les ordres. |
| Quels tris proposer ? | Prix croissant, prix décroissant, meilleure note | Les mêmes, plus la note la plus basse | **A** : chercher les objets les moins bien notés n'aide pas à choisir. |
| Où placer les objets sans avis dans le tri par note ? | Toujours à la fin | Avec une note neutre | **A** : une absence d'avis n'est ni une bonne ni une mauvaise note. |
| Quelle note utiliser pour trier ? | La note affichée, arrondie à une décimale | La moyenne exacte | **A** : l'ordre reste cohérent avec ce que l'utilisateur voit. |
| Comment départager deux notes égales ? | Le plus d'avis, puis le prix le plus bas | Sans règle | **A** : une note appuyée sur plus d'avis est plus fiable, puis le moins cher est plus intéressant. |
| Comment départager deux prix égaux ? | La meilleure note, les objets sans avis après les objets notés | Sans règle | **A** : c'est le second critère de comparaison de l'emprunteur, et les objets sans avis viennent à la fin, comme dans le tri par note. |
| Et si deux objets restent à égalité ? | L'annonce la plus récente d'abord | Sans règle | **A** : c'est la règle de l'ordre par défaut, et un ordre stable évite de voir un objet deux fois ou jamais d'une page à l'autre. |
| Quel ordre par défaut ? | Les plus anciens d'abord, comme aujourd'hui | Les plus récents d'abord | **B** : les nouvelles annonces sont vues tout de suite, au lieu d'arriver en dernier. |
| Peut-on trier sans avoir fait de recherche ? | Oui | Non | **A** : comparer est utile aussi sur la liste complète. |
| Que faire d'une recherche vide ? | Afficher toutes les annonces | Afficher une erreur | **A** : ne rien chercher revient à tout parcourir. |
| Quelle longueur de recherche accepter ? | 120 caractères au plus, sans minimum | Sans limite, comme aujourd'hui | **A** : c'est la longueur maximale d'un titre. |
| Que voit-on au-delà de 120 caractères ? | Un message, la saisie conservée, aucune annonce | Toutes les annonces | **A** : l'utilisateur peut corriger, et ne prend pas la liste complète pour des résultats. |
| Que faire d'un tri inconnu ? | L'API le refuse, la page revient à l'ordre par défaut | Refus dans les deux cas | **A** : l'API reste stricte, et une adresse abîmée ne bloque pas un visiteur. |
| Que faire au-delà de 20 résultats ? | Des pages « précédent » et « suivant » | Relever le plafond à 100, ou garder 20 avec un message | **A** : c'est la seule option qui rend toutes les annonces accessibles. |
| Que faire d'un numéro de page invalide ? | Afficher la première page, sans erreur | Afficher une erreur | **A** : même règle que pour un tri inconnu. |
| Que montrer au-delà de la dernière page ? | Un message et un lien vers la première page | La première page | **A** : l'utilisateur comprend pourquoi il ne voit rien, et peut revenir aux annonces. |
| Où arrive-t-on en changeant de recherche ou de tri ? | Sur la première page | Sur la même page | **A** : les meilleurs résultats du nouvel ordre sont au début. |
| Quelle métrique principale ? | La part des recherches suivies d'une demande | La part des objets ayant au moins une demande sur 30 jours | **B** : A n'est pas mesurable aujourd'hui. Les limites de B sont en section 2. |
| Comment rattacher une demande à une période ? | Par la date de début de la réservation | En enregistrant la date d'envoi des demandes | **A** : calculable dès maintenant. B demande une migration et ne donnerait aucune valeur « avant » pour les demandes déjà envoyées. |

## 8. MVP et itérations suivantes

- **MVP** : US-01, US-02 et US-03. Sans l'US-03, une recherche large resterait coupée à 20 résultats
  et le premier problème ne serait résolu qu'en partie.
- **V2** : recherche sans tenir compte des accents, selon la réponse à la question ouverte de la
  section 9.
- **Plus tard / backlog** : les filtres, les catégories et les autres points du hors périmètre.

## 9. Questions ouvertes

- **Accents** : faut-il que « velo » trouve « Vélo » ? Cela demande sans doute une extension
  PostgreSQL et une migration. Cette question ne bloque pas le MVP, qui tient compte des accents.
