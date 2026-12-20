# Plan d'implémentation — Paiement Stripe Checkout

**Fiche** : [fiche.md](fiche.md)
**Statut** : livré

## Décisions

- Stripe Checkout hébergé et moyen de paiement carte uniquement, en euros.
- Le montant est calculé dans le backend à partir du tarif journalier et des dates.
- L'acceptation passe la réservation à `a_payer`; seul un webhook signé et vérifié la passe à
  `active`.
- Les événements sont dédupliqués en base et le montant, la devise, la session et les
  métadonnées sont contrôlés avant toute activation.
- Les clés `sk_test_` sont obligatoires. Aucun paiement live, remboursement ou versement au
  prêteur n'est inclus.

## Étapes réalisées

1. Ajouter la table des tentatives de paiement et des événements Stripe, les contraintes de
   statut et la migration réversible.
2. Créer une session Checkout authentifiée pour l'emprunteur, réutiliser les sessions ouvertes
   et permettre une nouvelle tentative après expiration.
3. Vérifier la signature du webhook et confirmer le paiement sans se fier au retour navigateur.
4. Relier le parcours au formulaire de réservation et afficher l'état « paiement requis ».
5. Tester l'accès, le montant serveur, l'absence de clés, les webhooks invalides, la
   déduplication et l'expiration.

## Démarrage en mode test

1. Renseigner les clés de test `STRIPE_SECRET_KEY` et `STRIPE_WEBHOOK_SECRET` dans `.env`.
2. Démarrer l'écoute locale : `stripe listen --forward-to localhost:8000/paiements/stripe/webhook`.
   Utiliser le secret `whsec_...` affiché par la CLI comme `STRIPE_WEBHOOK_SECRET`.
3. Relancer `docker compose up --build`; accepter une demande puis payer avec une carte de test
   fournie par Stripe, par exemple `4242 4242 4242 4242`.

La redirection vers GearShare n'active pas la réservation : la confirmation dépend du webhook.
Stripe Checkout évite à l'application de manipuler les données de carte, mais n'assure pas à lui
seul la conformité RGPD.
