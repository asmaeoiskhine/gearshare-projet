# Fiche feature — Mon compte

**Statut** : validée
**Auteurs** : Asmae, avec Claude Code (agent)
**Date** : 2026-12-18

## 1. Le problème

Les informations d'un compte GearShare sont figées à l'inscription. Par ordre de gravité :

1. Un utilisateur dont le mot de passe a pu être connu par quelqu'un d'autre ne peut pas
   reprendre le contrôle de son compte.
2. Un utilisateur qui change d'adresse email doit recréer un compte, et perd ses objets, ses
   réservations et ses avis.
3. Un utilisateur qui a fait une faute dans son nom la garde, visible par tous sur ses annonces.

- **Signal** : c'est une supposition, basée sur notre propre usage. Les applications que nous
  utilisons permettent de modifier son profil, alors que dans GearShare la seule solution est
  de recréer un compte. Aucun retour d'utilisateur n'a été recueilli.

## 2. L'hypothèse et la métrique

> *Si nous permettons aux utilisateurs de modifier eux-mêmes leur mot de passe, leur email et
> leur nom, alors ils garderont leur compte à jour au lieu d'en recréer un.*

- **Métrique** : la part des utilisateurs qui modifient leur profil au moins une fois en un mois.
- **Signal secondaire, estimé** : la baisse du nombre de comptes recréés par une même personne.
  GearShare ne sait pas relier deux comptes à une même personne : ce chiffre ne peut être
  qu'estimé, par exemple en interrogeant quelques étudiants.

## 3. Les utilisateurs concernés

- **Utilisateur connecté**, prêteur ou emprunteur sans distinction : veut protéger son compte et
  garder ses informations à jour sans perdre son historique.
- **Visiteur** (non connecté) : n'a pas accès à la page. Il voit le nom à jour des prêteurs sur
  les annonces.

## 4. User stories et critères d'acceptation

Chacun ne peut agir que sur son propre compte. Le cas « ressource inexistante » correspond donc à
un compte qui n'existe plus alors que sa session est encore ouverte (AC-04.4).

### US-01 — Changer mon mot de passe

En tant qu'utilisateur connecté, je veux changer mon mot de passe afin de reprendre le contrôle
de mon compte si quelqu'un d'autre a pu le connaître.

```text
AC-01.1  Given je suis connecté
         When  je donne mon mot de passe actuel et deux fois le même nouveau mot de passe
               valide
         Then  je peux me connecter avec le nouveau mot de passe, et plus avec l'ancien

AC-01.2  Given je suis connecté sur deux appareils
         When  je change mon mot de passe sur l'un d'eux
         Then  les deux sessions sont coupées : il faut se reconnecter sur chaque appareil

AC-01.3  Given je suis connecté
         When  je change mon mot de passe depuis la page « Mon compte »
         Then  j'arrive sur la page de connexion, avec un message qui confirme le changement

AC-01.4  Given un visiteur non connecté
         When  il tente de changer un mot de passe
         Then  l'action est refusée : il doit se connecter, et aucun mot de passe ne change

AC-01.5  Given je suis connecté
         When  je donne un mot de passe actuel erroné, ou aucun
         Then  l'action est refusée avec un message, mon mot de passe ne change pas et je reste
               connecté

AC-01.6  Given je suis connecté
         When  les deux saisies du nouveau mot de passe sont différentes
         Then  l'action est refusée avec un message et mon mot de passe ne change pas

AC-01.7  Given je suis connecté
         When  je choisis un nouveau mot de passe identique à l'actuel
         Then  l'action est refusée avec un message et mes sessions restent ouvertes

AC-01.8  Given je suis connecté
         When  je choisis un nouveau mot de passe de moins de 12 ou de plus de 128 caractères
         Then  la saisie est refusée comme invalide et mon mot de passe ne change pas

AC-01.9  Given je suis connecté
         When  je tente de changer le mot de passe d'un autre utilisateur
         Then  l'action est refusée et son mot de passe ne change pas

AC-01.10 Given un autre utilisateur est connecté
         When  je change mon mot de passe
         Then  sa session reste ouverte
```

### US-02 — Changer mon email

En tant qu'utilisateur connecté, je veux changer mon adresse email afin de garder mon compte, avec
mes objets, mes réservations et mes avis, quand je change d'adresse.

```text
AC-02.1  Given je suis connecté
         When  je donne une nouvelle adresse libre et mon mot de passe actuel
         Then  je peux aussitôt me connecter avec la nouvelle adresse, et plus avec l'ancienne

AC-02.2  Given j'ai des objets, des réservations et des avis
         When  je change d'email
         Then  ils sont toujours rattachés à mon compte

AC-02.3  Given je suis connecté sur deux appareils
         When  je change d'email
         Then  mes deux sessions restent ouvertes

AC-02.4  Given j'ai changé d'email
         When  quelqu'un crée un compte avec mon ancienne adresse
         Then  son compte est créé, car l'adresse est redevenue libre

AC-02.5  Given un visiteur non connecté
         When  il tente de changer une adresse email
         Then  l'action est refusée : il doit se connecter, et aucune adresse ne change

AC-02.6  Given je suis connecté
         When  je donne une nouvelle adresse avec un mot de passe actuel erroné, ou aucun
         Then  l'action est refusée avec un message, mon adresse ne change pas et je reste
               connecté

AC-02.7  Given un autre compte utilise déjà une adresse
         When  je demande cette adresse, même écrite avec d'autres majuscules
         Then  l'action est refusée avec le même message qu'à l'inscription (« Un compte existe
               déjà avec cet email ») et mon adresse ne change pas

AC-02.8  Given je suis connecté
         When  je donne une adresse vide ou mal formée
         Then  la saisie est refusée comme invalide et mon adresse ne change pas

AC-02.9  Given je suis connecté
         When  je donne mon adresse actuelle, même écrite avec d'autres majuscules, et mon mot de
               passe actuel
         Then  la demande est acceptée et rien ne change

AC-02.10 Given je suis connecté
         When  je tente de changer l'email d'un autre utilisateur
         Then  l'action est refusée et son adresse ne change pas
```

### US-03 — Changer mon nom affiché

En tant qu'utilisateur connecté, je veux changer mon nom affiché afin que les autres étudiants
voient le bon nom sur mes annonces.

```text
AC-03.1  Given je suis connecté et j'ai publié une annonce
         When  je change mon nom affiché
         Then  le nouveau nom apparaît sur mon annonce, dans la liste et sur la page de détail

AC-03.2  Given je suis connecté
         When  je saisis «   Alice   », avec des espaces autour
         Then  mon nom est enregistré sans ces espaces : « Alice »

AC-03.3  Given un autre utilisateur s'appelle déjà « Alice »
         When  je choisis le nom « Alice »
         Then  la demande est acceptée : deux utilisateurs peuvent avoir le même nom

AC-03.4  Given je suis connecté
         When  je donne mon nom actuel
         Then  la demande est acceptée et rien ne change

AC-03.5  Given un visiteur non connecté
         When  il tente de changer un nom affiché
         Then  l'action est refusée : il doit se connecter, et aucun nom ne change

AC-03.6  Given je suis connecté
         When  je donne un nom vide ou composé uniquement d'espaces
         Then  la saisie est refusée comme invalide et mon nom ne change pas

AC-03.7  Given je suis connecté
         When  je donne un nom qui, sans les espaces autour, fait moins de 2 ou plus de 80
               caractères
         Then  la saisie est refusée comme invalide et mon nom ne change pas

AC-03.8  Given je suis connecté
         When  je tente de changer le nom d'un autre utilisateur
         Then  l'action est refusée et son nom ne change pas
```

### US-04 — Accéder à la page « Mon compte »

En tant qu'utilisateur connecté, je veux voir mes informations sur une seule page afin de savoir
ce qui est enregistré et de le corriger.

```text
AC-04.1  Given je suis connecté
         When  j'ouvre « Mon compte » depuis le menu
         Then  je vois mon nom et mon email actuels, et trois formulaires séparés : mot de passe,
               email et nom

AC-04.2  Given je suis connecté
         When  ma saisie est refusée dans un des formulaires
         Then  la page affiche la raison du refus, et aucun mot de passe saisi n'est réaffiché

AC-04.3  Given un visiteur non connecté
         When  il tente d'ouvrir la page
         Then  il arrive sur la page de connexion et ne voit aucune information de compte

AC-04.4  Given ma session est ouverte mais mon compte n'existe plus
         When  j'ouvre la page ou j'envoie un des formulaires
         Then  je suis traité comme un visiteur non connecté
```

## 5. Hors périmètre

- Vérification de la nouvelle adresse par email.
- Récupération d'un mot de passe oublié.
- Notification après un changement d'email ou de mot de passe.
- Suppression du compte.
- Photo de profil, téléphone ou autres nouveaux champs.
- Historique des anciens noms et des anciennes adresses.
- Double authentification.
- Liste des sessions ouvertes, ou déconnexion d'un appareil précis.
- Modification du compte d'un autre utilisateur, y compris par un administrateur.
- Blocage après plusieurs mots de passe actuels erronés.
- Modification des règles de l'inscription.

## 6. Évaluation technique

### 6.1. Impacts par couche

| Couche | Impact |
|---|---|
| Base de données (tables, contraintes, migration) | Les colonnes `email`, `password_hash` et `display_name` existent déjà dans `users`, ainsi que l'unicité de l'email (`uq_users_email`). Une seule migration, avec `downgrade()`, ajoute deux colonnes à `users` : un numéro de version, pour couper les sessions, et la date de dernière modification du profil, pour la métrique (voir section 7). |
| Modèle métier (règles, où elles sont vérifiées) | Dans les services : mot de passe actuel exact, nouveau mot de passe différent de l'actuel, email libre, coupure des sessions. Dans les schémas d'entrée : longueurs, format de l'email, double saisie, nettoyage du nom. |
| API (routes, codes de statut) | Trois modifications à ajouter. La lecture de son propre compte existe déjà (`GET /auth/me`). Les codes suivent les conventions du projet. |
| Autorisation (qui a le droit de quoi) | Chacun modifie uniquement son compte, désigné par le jeton (`CurrentUser`). La vérification du jeton change pour toutes les routes protégées : elle doit aussi refuser une session coupée. |
| Frontend (écrans, formulaires) | Nouvelle page avec trois formulaires, lien dans le menu pour les utilisateurs connectés, message de confirmation sur la page de connexion, nouveaux appels dans `api_client.py`. |
| Prérequis absents de l'existant | **Aucune route ne permet de modifier un utilisateur.** **Aucun mécanisme ne permet de couper une session** : un jeton reste valable jusqu'à son expiration (60 minutes par défaut). **Rien n'enregistre les modifications d'un profil** : `users` n'a que `created_at`, donc la métrique principale n'est pas mesurable en l'état. |

### 6.2. Risques

- **Sécurité** :
  - Sans vérification de la nouvelle adresse, une faute de frappe dans l'email empêche de se
    reconnecter avec l'adresse voulue, et rien ne permet de récupérer le compte une fois la
    session terminée.
  - Une personne qui connaît le mot de passe peut aussi changer l'email et le mot de passe, et
    exclure le vrai propriétaire. Sans notification ni récupération, celui-ci n'a pas de recours.
  - Sans blocage, une session volée permet d'essayer plusieurs mots de passe actuels.
  - Le frontend déconnecte l'utilisateur quand le backend répond « non connecté » : un mot de
    passe actuel erroné doit donc être signalé autrement (AC-01.5, AC-02.6).
- **Données existantes** : les comptes existants doivent rester utilisables après la migration.
  Les sessions ouvertes au moment de la mise en production n'ont pas de numéro de version : le
  plan doit prévoir leur cas (au pire, une reconnexion). Les noms déjà enregistrés avec des espaces autour ne sont pas corrigés.
- **Concurrence** : deux demandes simultanées pour la même adresse peuvent passer la
  vérification du service. La base refuse la seconde, et ce refus doit donner le message prévu,
  pas une erreur interne.
- **Performance** : faible impact. L'utilisateur est déjà relu en base à chaque requête
  authentifiée. Le hachage du mot de passe est lent par conception, mais ces actions sont rares.

### 6.3. Taille estimée

**M** : les modifications de l'email et du nom sont simples, mais la coupure des sessions demande
une migration et touche l'authentification de toutes les routes protégées.

## 7. Options et compromis

Toutes les décisions ont été prises par Asmae pendant le cadrage.

| Question | Option A | Option B | Décision et raison |
|---|---|---|---|
| Que deviennent les sessions ouvertes après un changement de mot de passe ? | Elles restent valables jusqu'à 60 minutes : rien à construire, mais un intrus déjà connecté garde l'accès | Elles sont toutes coupées : il faut un nouveau mécanisme et une migration | **B** : c'est ce qui répond au problème n° 1, le mot de passe connu par quelqu'un d'autre. |
| La session qui change le mot de passe est-elle coupée aussi ? | Oui, retour à la page de connexion | Non, elle est conservée | **A** : plus simple, et l'utilisateur vérifie aussitôt son nouveau mot de passe. |
| Faut-il le mot de passe actuel pour changer d'email ? | Oui | Non | **A** : l'email sert à se connecter ; une session laissée ouverte ne doit pas suffire pour prendre le compte. |
| Que dire si l'adresse est déjà prise ? | Le même message qu'à l'inscription | Un message vague, qui ne révèle pas que l'adresse a un compte | **A** : l'inscription révèle déjà cette information, on ne révèle rien de plus. |
| Un ou plusieurs formulaires ? | Un formulaire unique | Trois formulaires séparés | **B** : une erreur sur l'email n'empêche pas de changer le nom. |
| Comment reconnaître une session coupée ? | Un numéro de version par utilisateur, copié dans le jeton et augmenté à chaque changement : exact, mais le contenu du jeton change | La date du dernier changement, comparée à la date de création du jeton : le jeton ne change pas, mais sa date est à la seconde près, donc une connexion dans la même seconde est ambiguë | **A** : c'est exact, sans aucun cas ambigu à la seconde près. |
| Comment mesurer la métrique principale ? | Enregistrer en base la date de dernière modification du profil : mesurable, mais une donnée de plus à maintenir | Ne rien ajouter au MVP : plus simple, mais la métrique n'est pas mesurable | **A** : sinon la métrique principale n'est pas mesurable. La date est ajoutée dans la même migration que le numéro de version. |

## 8. MVP et itérations suivantes

- **MVP** : US-01 (mot de passe), US-02 (email), US-03 (nom) et US-04 (page « Mon compte »),
  livrées ensemble. En cas de retard, l'ordre de priorité est : mot de passe, email, nom.
- **V2 et plus tard / backlog** : rien n'est encore réparti. Les candidats sont dans le hors
  périmètre (section 5).

## 9. Questions ouvertes

- Faut-il aligner l'inscription sur la nouvelle règle du nom ? Aujourd'hui, elle accepte un nom
  composé uniquement d'espaces et conserve les espaces autour. Hors de cette feature.
- À partir de quelle part d'utilisateurs l'hypothèse est-elle considérée comme juste ? Aucun
  seuil n'est fixé.
- Parmi les éléments hors périmètre, lesquels vont en V2 ? La récupération d'un mot de passe
  oublié et la vérification de l'email réduiraient les risques de la section 6.2.
- Comment corriger l'inscription simultanée ? Si deux personnes demandent la même adresse au même
  instant, l'inscription peut afficher une erreur interne au lieu de « Un compte existe déjà avec
  cet email ». Ce défaut existe déjà ; il sera traité à part, hors de cette feature.
- Faut-il traduire les messages d'erreur de longueur et de format ? Ils s'affichent en anglais, à
  l'inscription comme sur la page « Mon compte ».
- Faut-il aussi refuser le caractère NUL dans le nom à l'inscription ? Elle a la même faiblesse que
  celle corrigée sur « Mon compte » après la relecture : un nom qui contient ce caractère invisible
  provoque une erreur interne au lieu d'être refusé. Hors de cette feature.
