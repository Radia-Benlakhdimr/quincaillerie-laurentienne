# ADR-0003 — Verrouillage pessimiste pour les stocks (défi A-D1)

- **Statut** : accepté
- **Contexte** : 50 clients peuvent payer en même temps les 5 dernières unités ; aucune survente n'est permise.
- **Options** :
  1. **Pessimiste** : `SELECT … FOR UPDATE` sur les lignes `inventory` dans la transaction de paiement.
  2. **Optimiste** : colonne `version`, `UPDATE … WHERE version = :v`, réessai en cas de conflit.
  3. Mise à jour atomique conditionnelle : `UPDATE inventory SET reserved = reserved + :q WHERE on_hand - reserved >= :q`.
- **Décision** : option 1, avec ordre de verrouillage fixe (code promo, puis stock par `product_id` croissant) et la
  contrainte `CHECK (reserved <= on_hand)` comme filet de sécurité.
- **Raisons** : la contention est forte précisément quand il reste peu d'unités — l'optimiste provoquerait beaucoup de
  réessais ; le pessimiste donne une réponse définitive au premier essai et un message clair (409) ; la transaction est
  très courte (aucun appel réseau pendant le verrou : la session Stripe est créée **après** le COMMIT).
- **Conséquences** : les acheteurs du même produit dans le même magasin sont sérialisés pendant quelques
  millisecondes ; les autres produits ne sont pas bloqués. La colonne `version` est conservée et incrémentée pour
  permettre une évolution vers l'optimiste. Preuve : `test_concurrency_50_buyers_5_units` (5 réussites / 45 refus)
  et `scripts/concurrency_demo.py` contre l'API en production.
