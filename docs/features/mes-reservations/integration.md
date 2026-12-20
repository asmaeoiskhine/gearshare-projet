# Intégration de « Mes réservations » dans main

**Branche** : `integration/mes-reservations`, partie de `main` (`768bc14`)
**À fusionner** : `origin/feature/mes-reservations` (`1253902`), qui contient la correction de l'horloge
**Statut** : validé par Asmae le 2026-12-20

## 1. Principes

- Les règles des demandes et du paiement ne changent pas : mêmes transitions, mêmes droits, mêmes
  codes HTTP.
- Le backend calcule le statut affiché et les actions permises. Les pages ne déduisent rien du statut.
- Les réservations restent privées (US-04). Cela remplace la phrase « consultables par les
  utilisateurs connectés » de la fiche et du plan demandes-reservation.
- Aucune migration : Mes réservations n'en a pas, et `main` a une seule tête, `e82f0615a910`.

## 2. Conflits

### Signalés par Git (4 fichiers)

| Fichier | Résolution |
|---|---|
| `backend/app/repositories/reservation.py` | Garder `get_for_update` (paiement) **et** `list_concernant`. Supprimer `list_all`, qui montrait les réservations de tout le monde. |
| `backend/app/services/reservation.py` | `annuler` appelle `verifier_annulation`. La règle de `main` (demande en attente) passe dans cette fonction, voir section 4. |
| `frontend/app/templates/base.html` | Garder le nouveau menu de `main`, y ajouter « Mes réservations » avant « Mon compte ». |
| `frontend/app/templates/items/detail.html` | Garder la mise en page de `main` (cartes, panneau latéral, messages du paiement). Y mettre nos données : `creneaux`, boutons selon `peut_...`, section « Avis », formulaire selon `peut_reserver`. Retirer la note affichée sur chaque carte (AC-06.6). |

### Non signalés par Git

Constatés en lançant les tests sur une copie fusionnée jetable, ou en lisant le code.

| Problème | Effet | Résolution |
|---|---|---|
| `accepter` et `refuser` appellent `self.get`, renommée `_get` | Erreur 500 à chaque acceptation ou refus | Appeler `_get` |
| `StatutAffiche` ne connaît pas `en_attente`, `a_payer`, `refusee` | Erreur 500 sur les créneaux, les prêts et les emprunts dès qu'une demande existe. **Aucun test actuel ne le voit** | Ajouter les trois codes, et des tests |
| `LIBELLES_STATUT` ne les connaît pas non plus | Statut vide à l'écran | Ajouter les trois libellés |
| Le nouveau `style.css` n'a plus de style pour les tableaux | « Mes prêts » et « Mes emprunts » sans mise en forme | Ajouter un style de tableau et les couleurs de badge manquantes |
| 25 des 60 tests du frontend dépendent de l'ancien HTML | Tests rouges avec la mise en page de `main` | Adapter la lecture du HTML, sans retirer de vérification |

## 3. Statuts

| Statut en base | Statut affiché | Libellé | Occupe le créneau |
|---|---|---|---|
| `en_attente` | `en_attente` | En attente | oui |
| `a_payer` | `a_payer` | Paiement requis | oui |
| `active`, avant le début | `a_venir` | À venir | oui |
| `active`, du début à la fin incluse | `en_cours` | En cours | oui |
| `active`, fin dépassée | `a_cloturer` | À clôturer | oui |
| `refusee` | `refusee` | Refusée | non |
| `annulee` | `annulee` | Annulée | non |
| `terminee` | `terminee` | Terminée | non |

- Les dates ne précisent que le statut `active`. Une demande en attente reste « en attente » même si
  ses dates sont passées : l'expiration est hors périmètre de la fiche demandes-reservation.
- « Confirmée », affiché aujourd'hui par `main`, devient « à venir », « en cours » ou « à clôturer ».
- L'occupation ne change pas : `find_chevauchements` et la contrainte `ex_reservations_item_creneau`
  de `main` utilisent déjà ces trois statuts. Seul le commentaire de `find_chevauchements` est à corriger.
- « Mes prêts » et « Mes emprunts » montrent tous les statuts, demandes refusées comprises
  (décision de la fiche : « toutes, avec leur statut »).

## 4. Actions permises

| Statut en base | Propriétaire | Emprunteur | Autre utilisateur |
|---|---|---|---|
| `en_attente` | accepter, refuser | annuler | rien |
| `a_payer` | rien | payer | rien |
| `active` | annuler, clôturer | annuler, jusqu'à la veille du début (US-06 de [supprimer-compte](../supprimer-compte/fiche.md)) | rien |
| `terminee` | rien | laisser un avis, s'il n'y en a pas | rien |
| `refusee`, `annulee` | rien | rien | rien |

- `regles_reservation.py` reçoit `verifier_acceptation`, `verifier_refus` et `verifier_paiement`, avec
  les règles et les messages de `main`. `ReservationService` et `PaymentService` les appellent.
- `verifier_annulation`, dans l'ordre de `main` : 403 si un autre que l'emprunteur annule une demande en
  attente (le propriétaire doit la refuser), 403 si l'utilisateur n'est pas concerné, puis 409 si le statut n'est ni `en_attente` ni `active`.
- `GET /items/{id}/creneaux` renvoie en plus `peut_accepter`, `peut_refuser` et `peut_payer`.
- `peut_payer` ne dépend que de l'emprunteur et du statut. Il n'appelle pas Stripe : si les clés
  manquent, le clic répond 503, comme aujourd'hui.
- Accepter envoie toujours `statut: active` et donne `a_payer`. Seul le webhook signé donne `active`.
- Sur une demande en attente, le bouton d'annulation garde le libellé de `main`, « Retirer la demande ».
- Messages après un 409 : « Cette demande ou réservation ne peut plus être annulée. » et « Ce prêt ne
  peut pas être clôturé. » L'ancien message, « déjà clôturée ou annulée », serait faux pour une
  demande refusée ou à payer.

## 5. Étapes

1. **Commit de fusion** : les conflits des deux tableaux de la section 2 (sauf les styles), les règles
   de la section 4, les tests adaptés. Tout va dans ce commit pour qu'il soit vert.
   Les erreurs 500 de la section 2 sont d'abord reproduites par des tests, qui doivent échouer avant
   la correction.
   Nouveaux tests backend : les trois statuts dans les créneaux, les prêts et les emprunts ; chaque
   case du tableau de la section 4, en comparant `peut_...` à la réponse réelle de l'API.
   Nouveaux tests frontend : les huit libellés ; les boutons accepter, refuser, payer et retirer,
   avec leur adresse et le statut envoyé.
2. **Styles** : tableaux et badges, version de `style.css` dans `base.html`.
3. **Documentation** : fiche Mes réservations (tableau des statuts, AC-05.1 à AC-05.4), tableau des
   droits de `test_autorisations.py`, fixture `reservation_en_attente` dans `AGENTS.md`.
4. **Recette** dans le navigateur, puis pull request **vers `main`**.

```bash
docker compose build
docker compose run --rm backend pytest
docker compose run --rm --no-deps frontend pytest
docker compose run --rm backend alembic heads    # une seule tête
```

Point de départ : 287 tests backend verts sur `main`. La copie fusionnée en a 386, dont 16 rouges,
avec notre ancienne règle d'annulation et sans les corrections de la section 2.

Recette : Bob demande, Alice accepte, Bob paie, Alice clôture, Bob laisse un avis. À chaque étape,
vérifier les boutons et le statut pour Alice, Bob et Carol, sur la page de l'objet et dans
« Mes réservations ». Refaire avec un refus et un retrait. Le paiement demande les clés Stripe de
test et `stripe listen` : sans eux, une nouvelle réservation ne peut pas devenir « à venir ».

## 6. Questions tranchées

Toutes les propositions ont été acceptées par Asmae le 2026-12-20.

| N° | Question | Décision |
|---|---|---|
| 1 | Personne ne peut annuler une réservation `a_payer` : si l'emprunteur ne paie pas, le créneau reste bloqué sans fin. Le corriger ici ? | **Non**, garder la règle et traiter le sujet à part avec Assia. Il faut aussi fermer la session Stripe, sinon l'emprunteur pourrait payer une réservation annulée. |
| 2 | Que voit un visiteur non connecté à la place du formulaire ? Notre fiche garde le formulaire, même si l'objet est indisponible. `main` montre un bouton de connexion, ou « pas disponible ». | **La version de `main`**, plus claire. Cela change une décision de notre fiche, un test et la recette R2. |
| 3 | Un autre utilisateur connecté voit-il « en attente », « paiement requis » et « refusée » sur les créneaux des autres ? | **Oui**, sans l'emprunteur, comme le prévoit AC-04.6. Sinon : un simple « réservé », et les demandes refusées cachées. |
| 4 | Accepter, refuser et payer aussi depuis « Mes prêts » et « Mes emprunts » ? | **Non**, ces pages restent en lecture seule (AC-02.7, AC-03.8). À revoir ensuite : le prêteur doit ouvrir l'objet pour répondre. |
| 5 | Qui corrige la phrase sur la visibilité dans la fiche et le plan demandes-reservation ? | **Nous**, dans cette pull request. Assia a donné son accord. |

## 7. Limites connues, non traitées ici

- **À traiter à part, avec Assia** : l'annulation d'une réservation « paiement requis ». Aujourd'hui,
  personne ne peut l'annuler et son créneau reste bloqué tant que l'emprunteur ne paie pas.
- Annuler une réservation déjà payée ne rembourse pas : hors périmètre de la fiche paiement-stripe.
- Accepter et retirer la même demande au même instant : la dernière écriture l'emporte, car ces
  actions ne verrouillent pas la ligne. Ce comportement existe déjà sur `main`.

## 8. Résultat

- **Erreurs 500** : 11 tests ajoutés dans `backend/tests/test_integration_demandes.py` avant la
  correction. Les 11 échouaient (2 pour accepter et refuser, 3 pour les créneaux, 3 pour « Mes
  emprunts », 3 pour « Mes prêts »). Ils passent depuis la correction.
- **Actions** : `test_l_action_annoncee_est_celle_que_l_api_accepte` essaie chaque action, pour chaque
  statut et chaque personne (AC-05.12 et AC-05.13 compris), et compare `peut_...` à la réponse de l'API.
- **Tests** : 512 backend et 71 frontend, tous verts.
- **Parcours complet** joué par script, par Claude, le 2026-12-20, sur une copie Docker isolée : demande,
  acceptation, clôture, avis, refus et retrait, avec Alice, Bob, Carol et un visiteur. Aucune erreur.
  Sans clés Stripe, **le paiement a été simulé en SQL** ; sans clés, le bouton répond bien 503.
- **Recette dans le navigateur** faite par Asmae le 2026-12-20, tout est OK : page d'un objet en
  propriétaire et en emprunteur (une seule colonne), demande en attente, acceptation jusqu'à
  « Paiement requis », refus, « Mes prêts » et « Mes emprunts » avec leur mise en page.
- **Pas encore testé** : le vrai paiement Stripe. Assia le testera pendant la relecture.

## 9. Corrections après relecture

Le 2026-12-20, l'agent relecteur a comparé la branche à `main`. Il n'a trouvé aucun défaut bloquant ni
important, mais huit défauts mineurs. Asmae a choisi d'en corriger quatre maintenant. Ces corrections
n'ont pas été vérifiées sur une copie cassée du code.

| N° | Défaut trouvé | Suite |
|---|---|---|
| 1 | Page d'un objet : colonne vide pour le propriétaire, et titre « Demander cet objet » sur un objet indisponible | Corrigé : une seule colonne sans panneau, titre « Objet indisponible » |
| 2 | Le test des actions acceptait 403 ou 409 : une inversion entre « pas le droit » et « mauvais statut » passait inaperçue | Corrigé : le code exact est vérifié |
| 3 | AC-05.12 et AC-05.13 sont testés, mais sans leur numéro dans le nom des tests ni dans le tableau de `plan.md` | Non corrigé, pour plus tard |
| 4 | AC-05.4 cite « refusée », mais ses tests ne couvrent que « terminée » et « annulée » | Non corrigé, pour plus tard |
| 5 | Frontend : un paiement refusé (409) ou Stripe indisponible (503) n'est pas testé | Non corrigé, pour plus tard |
| 6 | Le test du visiteur ne vérifie pas l'adresse du lien de connexion | Non corrigé, pour plus tard |
| 7 | Un tiers qui annule une demande en attente recevait un autre message que sur `main` | Corrigé : même ordre et même message que `main` |
| 8 | Recettes pas à jour (acceptation, paiement, boutons de Carol), AC-02.2 et AC-03.2 limités à cinq statuts | Corrigé dans les deux plans et la fiche |

**Tests après corrections** : 513 backend et 71 frontend, tous verts.
