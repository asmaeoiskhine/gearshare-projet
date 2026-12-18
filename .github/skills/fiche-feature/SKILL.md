---
name: fiche-feature
description: Rédige la fiche d'une nouvelle fonctionnalité de GearShare dans
  docs/features/<nom>/fiche.md. À utiliser quand on demande de cadrer, spécifier,
  décrire, écrire la spec ou rédiger la PRD d'une feature (« on va ajouter X, tu peux
  m'écrire la spec ? »), avant tout plan ou tout code.
---

# Rédiger une fiche feature

1. Ne rédige rien tout de suite. Pose d'abord des questions, une série à la fois, sur :
   le problème, les utilisateurs, les cas de refus, ce qui est hors périmètre.
   Attends mes réponses avant la série suivante.
2. Lis le code concerné (modèles, services, routers, migrations) pour remplir l'évaluation
   technique. Signale explicitement tout prérequis absent de l'existant (une route, un
   statut, une table qui n'existe pas encore).
3. Remplis docs/templates/fiche-feature.md et écris le résultat dans
   docs/features/<nom>/fiche.md, avec le statut « brouillon ».
4. Dans la section « Options et compromis », propose des options mais laisse la colonne
   « Décision » vide : c'est à moi de trancher.
5. Le problème est formulé sans solution, et l'hypothèse a une métrique mesurable.
6. Chaque user story a au moins un critère de refus. Couvre systématiquement : non
   connecté, pas le droit, ressource inexistante, doublon, donnée invalide.
7. Les critères d'acceptation sont observables de l'extérieur, au format Given / When /
   Then, numérotés AC-<story>.<n> (ex. AC-02.3). Ils ne mentionnent ni route, ni code
   HTTP, ni nom de classe : ce sont des comportements, le plan fera la traduction.
8. Le hors périmètre est explicite : liste ce qu'on ne fait volontairement pas.
9. N'invente pas de règle métier que je n'ai pas validée : mets-la dans « Questions
   ouvertes ».
10. Ne modifie aucun fichier de code. Ton seul livrable est la fiche.
