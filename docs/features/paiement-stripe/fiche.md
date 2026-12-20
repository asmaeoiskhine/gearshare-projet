# Fiche feature — Paiement par carte avec Stripe Checkout

**Statut** : implémentée en mode test
**Date** : 2026-12-20

## 1. Le problème

Une réservation acceptée ne dispose pas encore d'un parcours de paiement par carte.
L'application ne doit jamais collecter ni stocker les données de carte.

## 2. L'hypothèse et la métrique

> Si l'emprunteur peut régler une réservation acceptée par un formulaire hébergé par Stripe,
> il peut payer par carte sans transmettre les données de carte à GearShare.

- **Métrique** : taux de paiements test finalisés par rapport aux Checkout Sessions créées.

## 3. Utilisateurs concernés

- **Emprunteur** : paie par carte le montant serveur calculé pour les dates demandées.
- **Prêteur** : accepte une demande, puis attend le paiement avant que le prêt soit confirmé.

## 4. Critères d'acceptation

```text
AC-01 Given une demande en attente sur mon matériel
     When  je l'accepte
     Then  elle passe à « paiement requis », pas à « active »

AC-02 Given une réservation acceptée et des clés Stripe de test configurées
     When  l'emprunteur démarre le paiement
     Then  il est redirigé vers Stripe Checkout pour le montant calculé côté serveur

AC-03 Given un webhook Stripe dont la signature, la session et le montant sont valides
     When  le paiement est confirmé
     Then  le paiement est marqué payé et la réservation devient active

AC-04 Given un webhook non signé, incohérent ou rejoué
     When  il est reçu
     Then  il n'active pas la réservation et un rejeu valide est idempotent

AC-05 Given des clés absentes ou une clé de production
     When  un paiement est demandé
     Then  le paiement est refusé sans appel à Stripe
```

## 5. Hors périmètre

- Paiements en mode production, remboursements et versements aux prêteurs (Stripe Connect).
- Taxes, commissions, litiges, facturation et politique d'annulation après paiement.
- Collecte ou stockage de données de carte par GearShare.

## 6. Évaluation technique et décisions

- Checkout Stripe hébergé, carte uniquement, devise EUR ; le montant est le tarif journalier
  multiplié par le nombre de jours entre les deux dates.
- Seul un webhook signé confirme le paiement. Le retour navigateur ne modifie aucun statut.
- La session, le montant en centimes, la devise et l'état sont stockés ; aucune donnée de carte
  ni donnée personnelle de paiement n'est stockée.
- Les clés `sk_test_` sont obligatoires pour démarrer Checkout. Aucun transfert au prêteur n'est
  créé : l'intégration reste une démonstration en mode test, pas une solution de paiement réelle.
- Stripe Checkout réduit l'exposition aux données de carte ; cela ne suffit pas à garantir la
  conformité RGPD de GearShare (information, base légale, conservation, DPA, droits, etc.).
