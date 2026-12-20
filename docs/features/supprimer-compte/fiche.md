# Fiche feature — Supprimer mon compte

**Statut** : validée
**Auteurs** : Asmae, avec Claude Code (agent)
**Date** : 2026-12-20

## 1. Le problème

Un compte GearShare existe pour toujours. Par ordre de gravité :

1. Un étudiant qui quitte l'école ou n'utilise plus GearShare y laisse ses données personnelles :
   nom, email, établissement.
2. Les annonces d'un prêteur parti restent en ligne. D'autres étudiants envoient des demandes qui
   n'auront jamais de réponse.
3. Une personne inscrite par erreur ou en double ne peut pas revenir en arrière.

- **Signal** : c'est une supposition, basée sur notre propre usage. Aucun retour d'utilisateur n'a
  été recueilli. Le RGPD, qui prévoit un droit à l'effacement des données personnelles, est une
  motivation. Cette feature ne rend pas à elle seule GearShare conforme au RGPD.

## 2. L'hypothèse et la métrique

> *Si nous permettons aux utilisateurs de supprimer eux-mêmes leur compte, alors ceux qui n'ont
> plus besoin de GearShare le feront au lieu de laisser un compte et des annonces à l'abandon.*

- **Métrique principale** : le nombre de comptes supprimés par mois.
- **Métrique secondaire** : la part des demandes de réservation restées sans réponse, c'est-à-dire
  encore en attente alors que leur date de début est passée. Elle devrait baisser.

**Limites de ces métriques**

- Le nombre de suppressions **ne prouve pas à lui seul que le problème est résolu**. Il montre que
  la fonction sert, pas que les comptes abandonnés disparaissent ni que les suppressions refusées
  finissent par aboutir.
- La part des demandes sans réponse dépend aussi d'autres causes, comme un prêteur toujours inscrit
  qui ne répond pas. De plus, les demandes refusées automatiquement au départ d'un prêteur
  comptent comme ayant reçu une réponse, ce qui la fait baisser mécaniquement.
- La date d'envoi d'une demande n'est pas enregistrée : la part se calcule donc par mois de début
  de réservation.

## 3. Les utilisateurs concernés

- **Utilisateur connecté qui veut partir**, prêteur ou emprunteur : veut que ses données
  personnelles disparaissent, et savoir ce qu'il doit régler avant.
- **Étudiants qui lui ont prêté ou emprunté du matériel** : veulent garder leur historique de
  prêts, les avis et la trace des paiements.
- **Étudiants qui cherchent du matériel** : ne veulent plus voir d'annonces sans prêteur.

## 4. User stories et critères d'acceptation

Dans ces critères, « supprimer mon compte » signifie : donner son mot de passe actuel, cocher « Je
comprends que c'est définitif » et valider. Une réservation est dite :

- **paiement requis** : acceptée par le prêteur, pas encore payée ;
- **à venir** : payée, pas encore commencée ;
- **en cours** : commencée, date de fin pas encore dépassée ;
- **à clôturer** : date de fin dépassée, mais le prêteur n'a pas confirmé le retour de l'objet.

Ces quatre états bloquent la suppression. Une réservation en attente, refusée, annulée ou terminée
ne la bloque pas.

### US-01 — Supprimer mon compte

En tant qu'utilisateur connecté, je veux supprimer mon compte afin que mes données personnelles ne
restent pas sur GearShare.

```text
AC-01.1  Given je suis connecté et aucune réservation ne bloque
         When  je supprime mon compte
         Then  j'arrive sur la page de connexion, avec un message qui confirme la suppression

AC-01.2  Given j'ai supprimé mon compte
         When  je tente de me connecter avec mon ancien email et mon ancien mot de passe
         Then  la connexion est refusée avec le même message que pour un compte inconnu

AC-01.3  Given je suis connecté sur deux appareils
         When  je supprime mon compte depuis le premier
         Then  le second est traité comme un visiteur non connecté à sa prochaine action

AC-01.4  Given j'ai supprimé mon compte
         When  quelqu'un consulte les annonces, les pages d'objets ou ses réservations
         Then  mon nom, mon email et mon établissement n'apparaissent plus comme informations de
               compte

AC-01.5  Given j'ai supprimé mon compte
         When  je m'inscris de nouveau avec le même email
         Then  l'inscription est acceptée, et le nouveau compte est vide, sans objet, réservation ni
               avis de l'ancien

AC-01.6  Given j'ai envoyé une demande encore en attente
         When  je supprime mon compte
         Then  la demande est annulée et son créneau est de nouveau libre

AC-01.7  Given un visiteur non connecté
         When  il tente de supprimer un compte
         Then  l'action est refusée : il doit se connecter, et aucun compte n'est supprimé

AC-01.8  Given je suis connecté
         When  je donne un mot de passe actuel erroné
         Then  l'action est refusée avec un message, mon compte ne change pas et je reste connecté

AC-01.9  Given je suis connecté
         When  je valide sans mot de passe ou sans cocher la case
         Then  la saisie est refusée comme invalide et mon compte ne change pas

AC-01.10 Given je suis connecté
         When  je tente de supprimer le compte d'un autre utilisateur
         Then  l'action est refusée et son compte ne change pas

AC-01.11 Given mon compte est déjà supprimé, mais une page « Mon compte » est restée ouverte
         When  j'envoie de nouveau la suppression
         Then  je suis traité comme un visiteur non connecté et rien d'autre ne change

AC-01.12 Given la suppression m'est refusée, quelle que soit la raison
         When  la page se réaffiche
         Then  je vois la raison du refus, et le mot de passe saisi n'est pas réaffiché

AC-01.13 Given une réservation bloque la suppression de mon compte
         When  je donne un mot de passe actuel erroné
         Then  je vois seulement l'erreur de mot de passe, sans la liste de ce qui bloque
```

### US-02 — Savoir ce qui bloque la suppression

En tant qu'utilisateur connecté, je veux voir les réservations qui empêchent la suppression afin de
les régler avant de partir.

```text
AC-02.1  Given j'emprunte un objet et le prêt est en cours
         When  je tente de supprimer mon compte
         Then  l'action est refusée et ce prêt apparaît dans la liste de ce qui bloque

AC-02.2  Given un de mes objets est prêté et le prêt est en cours
         When  je tente de supprimer mon compte
         Then  l'action est refusée et ce prêt apparaît dans la liste de ce qui bloque

AC-02.3  Given un prêt à clôturer dont je suis le prêteur
         When  je tente de supprimer mon compte
         Then  l'action est refusée et il m'est demandé de clôturer ce prêt d'abord

AC-02.4  Given un prêt à clôturer dont je suis l'emprunteur
         When  je tente de supprimer mon compte
         Then  l'action est refusée et il m'est indiqué que le prêteur doit d'abord clôturer ce prêt

AC-02.5  Given une réservation à venir dont je suis le prêteur ou l'emprunteur
         When  je tente de supprimer mon compte
         Then  l'action est refusée et il m'est demandé d'annuler d'abord cette réservation, en
               précisant que l'annulation ne rembourse pas

AC-02.6  Given une réservation « paiement requis » dont je suis le prêteur ou l'emprunteur
         When  je tente de supprimer mon compte
         Then  l'action est refusée et cette réservation apparaît dans la liste de ce qui bloque

AC-02.7  Given plusieurs réservations bloquent
         When  je tente de supprimer mon compte
         Then  je les vois toutes, chacune avec le nom de l'objet, ses dates et son état

AC-02.8  Given une réservation bloque et j'ai aussi des demandes en attente
         When  je tente de supprimer mon compte
         Then  l'action est refusée en entier : mon compte, mes annonces et ces demandes ne changent
               pas

AC-02.9  Given j'ai réglé tout ce qui bloquait
         When  je supprime mon compte
         Then  la suppression aboutit

AC-02.10 Given un autre utilisateur a un prêt en cours qui ne me concerne pas
         When  je supprime mon compte
         Then  ce prêt ne me bloque pas et ne m'est jamais montré
```

### US-03 — Ne plus voir les annonces d'un prêteur parti

En tant qu'étudiant qui cherche du matériel, je veux que les annonces d'un prêteur parti
disparaissent afin de ne pas envoyer une demande qui n'aura jamais de réponse.

```text
AC-03.1  Given un prêteur a supprimé son compte
         When  je parcours ou je recherche les annonces, connecté ou non
         Then  aucun de ses objets n'apparaît

AC-03.2  Given un prêteur parti avait un objet pour lequel il a déjà reçu une demande, quelle que
               soit son issue
         When  j'ouvre la page de cet objet
         Then  je vois la mention « Cet objet n'est plus proposé », son titre et ses avis, sans sa
               description, et le prêteur est « Utilisateur supprimé », sans lien vers un profil

AC-03.3  Given un prêteur parti avait un objet pour lequel il n'a jamais reçu de demande
         When  j'ouvre la page de cet objet
         Then  elle n'existe plus

AC-03.4  Given j'ai envoyé à un prêteur une demande encore en attente
         When  il supprime son compte
         Then  je vois ma demande comme refusée dans mes réservations

AC-03.5  Given je suis connecté et la page d'un objet était déjà ouverte avant le départ du prêteur
         When  j'envoie une demande pour cet objet
         Then  la demande est refusée avec un message et aucune réservation n'est créée

AC-03.6  Given un visiteur non connecté
         When  il tente de réserver l'objet d'un prêteur parti
         Then  l'action est refusée : il doit se connecter, et aucune réservation n'est créée

AC-03.7  Given un prêteur a supprimé son compte
         When  j'ouvre l'ancienne adresse de son profil public
         Then  je vois la même page que pour un profil qui n'a jamais existé
```

### US-04 — Garder mon historique quand l'autre est parti

En tant qu'étudiant qui a prêté ou emprunté du matériel, je veux garder mon historique afin de ne
rien perdre quand l'autre personne supprime son compte.

```text
AC-04.1  Given j'ai emprunté un objet et le prêt est terminé
         When  le prêteur supprime son compte
         Then  je vois toujours ce prêt, avec le titre de l'objet et ses dates, et le prêteur est
               « Utilisateur supprimé »

AC-04.2  Given j'ai prêté un objet et le prêt est terminé
         When  l'emprunteur supprime son compte
         Then  je vois toujours ce prêt et ses dates, et l'emprunteur est « Utilisateur supprimé »

AC-04.3  Given un emprunteur a laissé un avis sur mon objet
         When  il supprime son compte
         Then  la note, le commentaire et la moyenne de l'objet ne changent pas

AC-04.4  Given j'ai laissé un avis sur un objet
         When  le prêteur supprime son compte
         Then  mon avis reste visible sur la page de l'objet et dans mon historique

AC-04.5  Given un prêt payé et terminé
         When  l'une des deux personnes supprime son compte
         Then  la trace du paiement est conservée, avec son montant et son état

AC-04.6  Given je ne suis ni le prêteur ni l'emprunteur d'un prêt
         When  je tente de le consulter après le départ de l'un des deux
         Then  l'accès m'est refusé, comme avant son départ

AC-04.7  Given j'ai emprunté un objet, le prêt est terminé et je n'ai pas encore laissé d'avis
         When  le prêteur supprime son compte, puis je laisse un avis sur ce prêt
         Then  mon avis est accepté et visible sur la page de l'objet
```

AC-04.5 ne se voit sur aucune page aujourd'hui : il se vérifie sur les données conservées.

### US-05 — Garder un objet tant qu'une réservation est engagée

En tant qu'étudiant qui a une réservation acceptée, je veux que le prêteur ne puisse pas supprimer
l'objet afin que la réservation ne disparaisse pas, et qu'il ne contourne pas ainsi l'US-02.

```text
AC-05.1  Given un de mes objets a une réservation « paiement requis », à venir, en cours ou à
               clôturer
         When  je tente de supprimer cet objet
         Then  l'action est refusée avec un message qui en donne la raison, et l'objet, ses
               réservations, ses paiements et ses avis ne changent pas

AC-05.2  Given un de mes objets n'a aucune réservation dans un de ces quatre états
         When  je supprime cet objet
         Then  la suppression aboutit, comme aujourd'hui

AC-05.3  Given un visiteur non connecté
         When  il tente de supprimer un objet
         Then  l'action est refusée : il doit se connecter, et l'objet ne change pas

AC-05.4  Given un objet qui appartient à un autre utilisateur et qui a une réservation engagée
         When  je tente de le supprimer
         Then  l'action est refusée parce que je n'en suis pas le propriétaire, sans rien révéler de
               ses réservations

AC-05.5  Given un objet qui n'existe pas
         When  je tente de le supprimer
         Then  il m'est répondu que l'objet est introuvable
```

### US-06 — Ne pas laisser un emprunteur annuler un prêt commencé

En tant que prêteur, je veux que l'emprunteur ne puisse plus annuler un prêt commencé afin qu'il ne
contourne pas l'US-02 en annulant, puis en supprimant son compte avec mon objet.

Cette règle remplace en partie AC-05.2 de la fiche « Mes réservations », où l'emprunteur peut annuler
une réservation confirmée quelles que soient ses dates.

```text
AC-06.1  Given une réservation payée dont je suis l'emprunteur, et la date de début est aujourd'hui
               ou passée (prêt en cours ou à clôturer)
         When  je tente de l'annuler
         Then  l'action est refusée avec un message et la réservation ne change pas

AC-06.2  Given la même réservation
         When  je consulte la page de l'objet
         Then  « Annuler » ne m'est pas proposé

AC-06.3  Given une réservation à venir dont je suis l'emprunteur
         When  je l'annule avant la date de début
         Then  elle est annulée et son créneau est de nouveau libre, comme aujourd'hui

AC-06.4  Given un prêt en cours ou à clôturer dont je suis le prêteur
         When  je consulte la page de l'objet
         Then  « Annuler » et « Clôturer le prêt » me sont proposés, et les deux actions marchent

AC-06.5  Given un visiteur non connecté
         When  il tente d'annuler un prêt commencé
         Then  l'action est refusée : il doit se connecter, et la réservation ne change pas

AC-06.6  Given un prêt commencé dont je ne suis ni le prêteur ni l'emprunteur
         When  je tente de l'annuler
         Then  l'action est refusée faute de droits, sans rien révéler de son état

AC-06.7  Given une réservation qui n'existe pas
         When  je tente de l'annuler
         Then  il m'est répondu qu'elle est introuvable

AC-06.8  Given une demande en attente que j'ai envoyée, même si sa date de début est passée
         When  je la retire
         Then  elle est annulée, comme aujourd'hui
```

## 5. Hors périmètre

- Suppression d'un compte par un administrateur : ce rôle n'existe pas.
- Restauration d'un compte supprimé et délai de rétractation.
- Export de ses données avant de partir.
- Désactivation temporaire d'un compte.
- Suppression automatique des comptes inactifs.
- Annulation des réservations « paiement requis » et remboursements.
- Effacement des données détenues par Stripe.
- Email de confirmation.
- Conformité complète au RGPD.

### Limites connues

- **Prêteur qui ne clôture jamais** : l'emprunteur reste bloqué sans limite de temps, car seul le
  prêteur peut clôturer.
- **Objet jamais remis** : dès la date de début, l'emprunteur ne peut plus annuler, même s'il n'a pas
  reçu l'objet. Il doit demander au prêteur d'annuler ou de clôturer.
- **Réservation « paiement requis »** : personne ne peut l'annuler et elle n'expire pas. La
  personne reste bloquée jusqu'au paiement, puis jusqu'à l'annulation ou la clôture. Le prêteur
  dépend entièrement de l'emprunteur. Ce point sera traité à part, avec la binôme d'Asmae.
- **Objet supprimé par son propriétaire** : si aucune réservation n'est engagée, supprimer un objet
  efface toujours ses prêts terminés, leurs paiements et leurs avis. L'historique garanti par
  l'US-04 concerne la suppression d'un compte, pas celle d'un objet.
- **Textes libres conservés** : un commentaire d'avis ou un titre d'annonce peut contenir un nom ou
  un numéro de téléphone. Ils ne sont pas effacés.

## 6. Évaluation technique

### 6.1. Impacts par couche

| Couche | Impact |
|---|---|
| Base de données (tables, contraintes, migration) | Une migration, avec `downgrade()`, pour ajouter à `users` la date de suppression, vide pour un compte actif. `email` et `password_hash` sont obligatoires et `email` est unique (`uq_users_email`) : il faut soit les rendre facultatifs, soit y mettre une valeur neutre. La ligne de `users` est gardée, donc `fk_reservations_borrower` n'est pas touchée et la cascade `fk_items_owner` ne se déclenche pas. |
| Modèle métier (règles, où elles sont vérifiées) | Dans les services : mot de passe exact, réservations qui bloquent (statuts `a_payer` et `active`, en tant qu'emprunteur ou propriétaire), annulation et refus des demandes `en_attente`, retrait ou effacement des objets, anonymisation. Le tout dans une seule transaction. La suppression d'un objet est refusée s'il a une réservation `a_payer` ou `active`. L'annulation par l'emprunteur est refusée dès la date de début : cette règle dépend désormais de la date du jour à Paris. La réservation d'un objet retiré doit aussi être refusée. Dans le schéma d'entrée : mot de passe et case cochée. |
| API (routes, codes de statut) | Une action de suppression à ajouter, dont le refus renvoie la liste des réservations qui bloquent. La suppression d'un objet gagne un cas de refus. Les réponses sur un objet doivent dire s'il est retiré. La liste des objets et le profil public changent de comportement. |
| Autorisation (qui a le droit de quoi) | Chacun supprime uniquement son compte, désigné par le jeton (`CurrentUser`). La coupure des sessions existe déjà (`token_version`). |
| Frontend (écrans, formulaires) | Nouvelle section sur « Mon compte » avec mot de passe, case à cocher et liste de ce qui bloque ; message sur la page de connexion ; page d'un objet retiré ; pas de lien vers le profil d'un utilisateur supprimé ; nouvel appel dans `api_client.py`. |
| Prérequis absents de l'existant | **Aucune route ne supprime un compte.** **Rien ne distingue un compte supprimé d'un compte actif.** **Rien ne permet de retirer un objet de la liste sans l'effacer** : un objet indisponible y reste affiché. **Les erreurs métier ne portent qu'un message** : aucune ne sait transmettre une liste de réservations. |

### 6.2. Risques

- **Sécurité** :
  - **Contournement par la suppression d'un objet.** Aujourd'hui, un propriétaire peut supprimer un
    objet même s'il est prêté, ce qui efface ses réservations, ses paiements et ses avis. Un prêteur
    bloqué pourrait donc supprimer l'objet, puis son compte. L'US-05 ferme ce contournement.
  - **Contournement par l'annulation.** Aujourd'hui, un emprunteur peut annuler un prêt déjà commencé.
    Il pourrait donc garder l'objet, annuler, puis supprimer son compte. L'US-06 ferme ce
    contournement.
  - Le nom « Utilisateur supprimé » peut être choisi par n'importe qui à l'inscription. Il ne doit
    donc jamais servir à reconnaître un compte supprimé.
  - L'action est irréversible : une personne qui a la session et le mot de passe peut détruire le
    compte, sans recours pour son titulaire.
  - Aucun ancien email ou nom ne doit rester dans la base ou dans les journaux de l'application.
- **Données existantes** : les comptes existants restent actifs après la migration. Le
  `downgrade()` ne peut pas restaurer les données effacées, et doit fonctionner même si des comptes
  ont déjà été supprimés.
- **Concurrence** : pendant la suppression, une demande peut arriver sur un objet, être acceptée ou
  être payée. Le résultat ne doit jamais être un compte supprimé avec une réservation qui bloque.
  La même question se pose quand un objet est supprimé pendant qu'une demande est acceptée.
- **Performance** : faible impact, car l'action est rare. La liste des objets gagne un filtre et ne
  doit pas créer de N+1.

### 6.3. Taille estimée

**L** : l'écran est simple, mais la suppression touche à la fois les comptes, les objets, les
réservations et les profils. Elle demande une migration et un traitement soigné de la concurrence.

## 7. Options et compromis

Toutes les décisions ont été prises par Asmae pendant le cadrage.

| Question | Option A | Option B | Décision et raison |
|---|---|---|---|
| Que veut dire « supprimer » ? | Effacer le compte et tout ce qui s'y rattache | Anonymiser : les données personnelles disparaissent, le compte devient « Utilisateur supprimé » | **B** : les autres gardent leur historique, les avis et la trace des paiements. Cela respecte aussi la décision de la séance 3 de garder l'historique. |
| Peut-on partir avec un prêt en cours ? | Non, ni l'emprunteur ni le prêteur | Oui | **A** : un objet est encore entre les mains de quelqu'un, et les deux personnes doivent rester joignables. |
| Et avec un prêt à clôturer, côté prêteur ? | Non, il doit clôturer d'abord | Oui, le prêt est clôturé automatiquement | **A** : il peut se débloquer lui-même, et lui seul sait si l'objet est revenu. |
| Et avec un prêt à clôturer, côté emprunteur ? | Non, tant que le prêteur n'a pas clôturé | Oui, dès la date de fin ou après un délai | **A** : seule la clôture prouve le retour de l'objet. Le prêteur qui ne clôture jamais est une limite connue. |
| Et avec une réservation à venir ? | Non, il faut d'abord l'annuler | Oui, elle est annulée automatiquement | **A**, pour le prêteur comme pour l'emprunteur : l'annulation ne rembourse pas, donc personne ne doit perdre d'argent sans l'avoir vu. |
| Et avec une réservation « paiement requis » ? | Non, limite connue | Faire de son annulation un prérequis | **A** : cette annulation sera traitée à part, avec la binôme, car elle touche aussi au paiement Stripe. |
| Que deviennent les demandes en attente ? | Elles bloquent la suppression | Les demandes envoyées sont annulées, les demandes reçues sont refusées | **B** : rien n'est payé ni promis, et chaque demande reçoit une réponse. |
| Peut-on supprimer un objet qui a une réservation engagée ? | Non, c'est interdit dans cette feature | Oui, comme aujourd'hui, et c'est une limite connue | **A** : sinon un prêteur bloqué contournerait la règle en supprimant l'objet. Les objets dont les prêts sont terminés restent une limite connue. |
| L'emprunteur peut-il annuler un prêt commencé ? | Non, à partir de la date de début ; le prêteur garde « Annuler » et « Clôturer » | Oui, comme aujourd'hui, et c'est une limite connue | **A** : sinon la règle du prêt en cours ne protège plus le prêteur. Cela modifie une règle de « Mes réservations » ; la binôme est prévenue. |
| Comment confirmer ? | Mot de passe et case « Je comprends que c'est définitif » | Un simple bouton | **A** : l'action est définitive, et une session laissée ouverte ne doit pas suffire. |
| Quand la suppression prend-elle effet ? | Immédiatement, sans retour possible | Après un délai de rétractation | **A** : plus simple pour un MVP, et les données disparaissent tout de suite. |
| Que voit-on en cas de blocage ? | La liste des réservations qui bloquent | Un message général | **A** : la personne sait exactement quoi régler. |
| Que voit-on si le mot de passe est faux et que des réservations bloquent ? | Seulement l'erreur de mot de passe | Les deux | **A** : rien d'autre n'est examiné tant que la personne n'a pas prouvé que c'est son compte. |
| Que deviennent les annonces ? | Elles quittent la liste et ne sont plus réservables | Elles restent, marquées indisponibles | **A** : c'est ce qui répond au problème n° 2. |
| Et les objets qui n'ont jamais reçu de demande ? | Effacés complètement | Gardés comme les autres | **A** : personne n'en a besoin pour son historique. |
| Que montre la page d'un objet retiré ? | « Cet objet n'est plus proposé », avec ses avis | La page n'existe plus | **A** : les liens depuis l'historique des autres continuent de marcher. |
| Que devient la description des objets gardés ? | Effacée | Conservée | **A** : c'est un texte libre qui peut contenir des données personnelles, et l'historique n'a besoin que du titre. |
| Que deviennent les avis laissés ? | Conservés en entier | Note gardée, commentaire effacé | **A** : les autres gardent les avis, déjà affichés sans auteur. Le contenu du texte libre est une limite connue. |
| Peut-on encore laisser un avis après le départ du prêteur ? | Oui | Non | **A** : les règles actuelles le permettent, on ne change rien. |
| Que devient le profil public ? | Il n'est plus accessible | Il reste, au nom d'« Utilisateur supprimé » | **A** : un profil sans personne n'a plus d'utilité. Les avis restent sur les pages des objets. |
| Peut-on se réinscrire avec le même email ? | Oui, avec un compte neuf | Non | **A** : refuser obligerait à garder une trace de l'email effacé. |
| Comment reconnaître un compte supprimé ? | Par sa date de suppression | Par un simple indicateur, sans date | **A** : la même information sert aussi à calculer la métrique principale. |
| Quelle métrique principale ? | La part des suppressions demandées qui aboutissent | Le nombre de comptes supprimés par mois, complété par la part des demandes sans réponse | **B** : les deux se calculent sans rien enregistrer de plus pour la mesure, alors que A obligerait à compter les refus. Ses limites sont en section 2. |

## 8. MVP et itérations suivantes

- **MVP** : US-01 à US-06, livrées ensemble. Supprimer un compte sans retirer ses annonces ou sans
  protéger l'historique des autres créerait de nouveaux problèmes.
- **V2 et plus tard / backlog** : rien n'est encore réparti. Les candidats sont dans le hors
  périmètre (section 5). Le déblocage des deux limites connues, « paiement requis » et prêteur qui
  ne clôture jamais, aiderait le plus les personnes bloquées.

## 9. Questions ouvertes

- Que mettre à la place de l'email et du mot de passe effacés : rien, ou une valeur neutre ? À
  trancher dans le plan.
- À partir de quels chiffres l'hypothèse est-elle considérée comme juste ? Aucun seuil n'est fixé.
