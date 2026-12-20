# Traces d'utilisation des agents

## Outils

- **Agents de code** : Claude Code et GitHub Copilot.
- **Instructions communes** : `AGENTS.md`, ainsi que le skill `fiche-feature` et les agents
  `planificateur` et `relecteur`, en double dans `.claude/` et `.github/` pour servir aux deux outils.
- **Claude (chat)**, à côté, pour comprendre les notions et préparer nos réponses aux questions de
  l'agent.

## Notre démarche

1. **Fiche** avec le skill `fiche-feature` : l'agent lit le code et nous pose ses questions ; nous
   tranchons chaque décision avant de valider.
2. **Plan** avec l'agent `planificateur`, relu et validé avant tout code.
3. **Implémentation** : un commit par étape, tous les tests au vert avant chaque commit, et un arrêt
   pour relire chaque migration avant de l'appliquer.
4. **Relecture** par l'agent `relecteur`, puis corrections validées par nous.
5. **Recette dans le navigateur**, faite par nous, puis pull request.

L'agent ne pousse jamais : nous poussons nous-mêmes après vérification.

## Ce que l'agent nous a apporté

Il a souvent trouvé des problèmes que nous n'avions pas vus, par exemple :

- les erreurs 422 de l'API recopiaient la saisie, mots de passe compris ;
- n'importe quel utilisateur connecté pouvait lire toutes les réservations des autres ;
- un mauvais mot de passe actuel renvoyait 401, ce qui aurait déconnecté l'utilisateur ;
- deux façons de contourner la règle de suppression de compte (supprimer l'objet emprunté, ou
  annuler un prêt déjà commencé) ;
- un blocage possible de tout le serveur au moment d'une confirmation de paiement Stripe ;
- trois erreurs 500 apparues en réunissant deux features, que Git ne signalait pas.

Les relectures ont aussi montré des tests trop faibles. Nous avons pris l'habitude de demander à
l'agent de casser le code sur une copie, pour prouver que chaque test échoue sans sa protection.

## Où l'agent s'est trompé

- Il est parfois sorti du plan, par exemple en ajoutant des liens entre deux pages qui n'étaient pas
  prévus. Il les a retirés.
- Il a écrit dans une fiche un exemple impossible (deux moyennes présentées comme différentes alors
  qu'elles étaient égales), qu'il a lui-même repéré en préparant le plan.
- Une de ses vérifications n'était pas fiable au premier essai ; il l'a reconnu et l'a refaite.
- Il s'est parfois dit d'accord avec une remarque sans l'avoir vérifiée.
- Sa recette par script n'a pas vu un défaut visible à l'écran : le propriétaire voyait le
  formulaire « Réserver » sur son propre objet. Nous l'avons trouvé dans le navigateur.

## Ce que nous avons appris en travaillant à deux

- Des pull requests ouvertes « en chaîne » ont été fusionnées dans des branches de feature au lieu
  de `main` ; il a fallu une PR d'intégration pour rattraper leur code.
- Une même feature a été codée deux fois en parallèle ; nous n'en avons gardé qu'une.
- Plusieurs PR ont été fusionnées sans « Approve » visible.

## Retour d'expérience

- **Utile** : les questions de la fiche forcent les décisions ; l'agent trouve des problèmes réels ;
  lui faire prouver ses tests.
- **À surveiller** : relire ce qu'il affirme, surtout sur la sécurité et les droits ; un script ne
  remplace pas une recette dans le navigateur.
- **À refaire autrement** : des features plus petites, fusionnées plus souvent, avec une
  répartition claire du travail.
