# 1. Vision et exigences — Quincaillerie Laurentienne (Projet A)

> Livrable L1, artéfact 1. Version 1.0.0. Les récits sont aussi dans [`project/backlog.csv`](project/backlog.csv)
> (importables comme issues GitHub avec [`scripts/create-issues.sh`](../scripts/create-issues.sh)).

## 1.1 Contexte

Quincaillerie Laurentienne (fictive) est une chaîne familiale fondée en 1978 : trois magasins (Saint-Jérôme,
Sainte-Agathe-des-Monts, Mont-Tremblant), environ 70 employés et 4 000 produits. Aujourd'hui : site web statique,
logiciel de stocks non partagé entre les magasins, appels téléphoniques entre employés pour vérifier la disponibilité,
aucune vente en ligne et aucun rapport de ventes.

## 1.2 Problèmes et objectifs d'affaires

| Problème (A.1.1) | Objectif | Indicateur de réussite (démonstration) | Où c'est prouvé |
|---|---|---|---|
| Aucun canal en ligne | Boutique bilingue avec paiement sécurisé | Trouver, payer (Stripe test) et recevoir la confirmation en < 3 min | Démo L3, `web/` |
| Stocks non fiables | Intégrité des stocks | 50 acheteurs simultanés, 5 unités → 5 commandes | `test_concurrency_50_buyers_5_units`, `scripts/concurrency_demo.py` |
| Cueillette improvisée | Cueillette rapide et sûre | QR validé en < 30 s ; impossible de remettre au mauvais client | `tests/test_staff.py`, app de bureau |
| Questions répétitives | Agent conversationnel | ≥ 80 % de réponses correctes et citées | [`06-evaluation-rag.md`](06-evaluation-rag.md) |
| Aucun rapport | Tableau de bord | Ventes par magasin, top produits, ruptures imminentes | `/admin` (web) |

## 1.3 Portée

**Inclus** : boutique web, cueillette dans 3 magasins avec stocks par magasin, application mobile client, application
de bureau du personnel, administration web, agent RAG « Conseiller Laurentien », sécurité, Loi 25, tests, CI/CD.

**Exclu** (A.2.2) : livraison à domicile, paiements réels (Stripe **mode test seulement**), intégration comptable,
bons de commande fournisseurs, programme de fidélité.

## 1.4 Acteurs

Voir [UML — cas d'utilisation](uml/01-cas-utilisation.md) : Visiteur, Client, Commis, Gérant, Administrateur,
Stripe, Fournisseur de courriel, Fournisseur LLM, Horloge.

## 1.5 Règles d'affaires (A.5) et leur implémentation

| Règle | Implémentation | Test |
|---|---|---|
| RA-A-01 Stock par magasin ; tous les articles dans le même magasin | `services/orders.checkout` + `inventory.lock_rows(store)` | `test_cart_flags_unavailable_items_in_store` |
| RA-A-02 Disponible = en main − réservé ; réservation 15 min | `Inventory.available`, `expire_stale_reservations` | `test_reservation_expires_after_15_minutes` |
| RA-A-03 TPS 5 % et TVQ 9,975 % sur le sous-total après rabais, arrondi au cent | `services/pricing.tax_cents` (ROUND_HALF_UP) | `test_taxes_rounding_with_integer_cents` |
| RA-A-04 Montants en cents entiers | Toutes les colonnes `*_cents INTEGER` | `test_taxes_rounding_with_integer_cents` |
| RA-A-05 Annulation client seulement à `paid` | `cancel_by_client` | `test_client_cannot_cancel_once_preparing` |
| RA-A-06 Jeton : son magasin, une fois, tant que `ready_for_pickup` | `services/pickup` + empreinte effacée | `test_pickup_by_qr_once`, `test_clerk_of_other_store_cannot_validate` |
| RA-A-07 Max 20 par produit et par commande | CHECK SQL + validation | `test_quantity_limit_20` |
| RA-A-08 Retours 30 jours, remboursement d'origine | `process_return` | `test_return_within_30_days` |
| RA-A-09 Prix non rétroactifs | `order_items.unit_price_cents` (instantané) + taux dans `orders` | `test_price_change_not_retroactive` |

## 1.6 Carnet de produit (récits utilisateurs, MoSCoW)

Gabarit : annexe A du cahier. **Tous les Must (28/28) et tous les Should (12/12) sont terminés**, soit 100 % des
Should (exigence : ≥ 60 %). Trois Could ne sont pas retenus (connexion Google, transferts entre magasins, import CSV) :
voir la section « Limites connues » du [README](../README.md).

| ID | Récit utilisateur | Critères d'acceptation | Priorité | Pts | Livrable | Statut |
|---|---|---|---|---|---|---|
| A-AUTH-01 | En tant que visiteur, je veux créer un compte avec consentement explicite et confirmer mon courriel, afin de commander en ligne. | Compte non vérifié ne peut pas commander; horodatage + version du consentement enregistrés | Must | 5 | L1 | Terminé |
| A-AUTH-02 | En tant que utilisateur, je veux me connecter avec un jeton court et un jeton de rafraîchissement httpOnly, afin de rester connecté de façon sécuritaire. | Jeton expiré → 401; rafraîchissement OK; jeton révoqué rejeté; rotation | Must | 5 | L1 | Terminé |
| A-AUTH-03 | En tant que utilisateur, je veux que mon mot de passe soit robuste et haché Argon2id, afin de protéger mon compte. | < 12 car. ou courant refusé avec message; aucun mot de passe en clair | Must | 3 | L1 | Terminé |
| A-AUTH-04 | En tant que utilisateur, je veux réinitialiser mon mot de passe par un lien à usage unique de 30 min, afin de retrouver l'accès. | Réutilisation échoue; même réponse que le courriel existe ou non | Must | 3 | L1 | Terminé |
| A-AUTH-05 | En tant que administrateur, je veux attribuer des rôles et des magasins, afin de limiter l'accès de chacun. | Tests automatisés pour chaque rôle sur chaque route protégée | Must | 5 | L1 | Terminé |
| A-AUTH-06 | En tant que employé, je veux utiliser la MFA TOTP, afin de protéger les stocks et l'argent. | Aucune route du personnel sans MFA complétée | Should | 5 | L3 | Terminé |
| A-AUTH-07 | En tant que responsable sécurité, je veux bloquer 15 min après 5 échecs et limiter le débit, afin de contrer le bourrage d'identifiants. | Démontré par test automatisé | Must | 3 | L1 | Terminé |
| A-AUTH-08 | En tant que client, je veux me connecter avec Google, afin de aller plus vite. | OIDC Google | Could | 5 | — | Non retenu (Could) |
| A-CAT-01 | En tant que visiteur, je veux parcourir le catalogue paginé par catégorie et le trier, afin de trouver un produit. | ≤ 50 par page; arborescence; tri prix/nom/nouveauté; web et mobile | Must | 5 | L1 | Terminé |
| A-CAT-02 | En tant que visiteur, je veux voir la fiche bilingue et la disponibilité par magasin, afin de savoir où aller. | Disponibilité calculée depuis les stocks réels | Must | 3 | L1 | Terminé |
| A-CAT-03 | En tant que visiteur, je veux chercher en français ou en anglais, sans accents, afin de trouver vite. | « perceuse » et « drill » trouvent les perceuses; « equerre » trouve « équerre » | Must | 5 | L1 | Terminé |
| A-CAT-04 | En tant que visiteur, je veux filtrer par prix, marque et magasin, afin de affiner. | Filtres combinables | Should | 3 | L1 | Terminé |
| A-CAT-05 | En tant que client, je veux évaluer un produit acheté, après modération, afin de aider les autres. | Pas d'avis sans achat; HTML échappé | Could | 3 | L3 | Terminé |
| A-CAT-06 | En tant que visiteur, je veux voir les produits souvent achetés ensemble, afin de compléter mon achat. | Cooccurrence dans les commandes payées | Could | 2 | L3 | Terminé |
| A-ORD-01 | En tant que client, je veux retrouver mon panier sur le web et le mobile, afin de changer d'appareil. | Panier serveur; panier invité fusionné à la connexion | Must | 3 | L2 | Terminé |
| A-ORD-02 | En tant que client, je veux choisir mon magasin de cueillette, afin de savoir ce qui est disponible. | Articles non disponibles clairement signalés | Must | 2 | L2 | Terminé |
| A-ORD-03 | En tant que client, je veux que les prix et taxes soient calculés par le serveur, afin de payer le bon montant. | Prix falsifié ignoré (A-D2) | Must | 3 | L2 | Terminé |
| A-ORD-04 | En tant que client, je veux que les articles soient réservés pendant que je paie, afin de ne pas perdre ma commande. | 50 acheteurs / 5 unités → 5 commandes; expiration 15 min | Must | 8 | L2 | Terminé |
| A-ORD-05 | En tant que client, je veux payer avec Stripe (mode test), afin de payer en sécurité. | Confirmée seulement par webhook signé; webhook falsifié rejeté | Must | 5 | L2 | Terminé |
| A-ORD-06 | En tant que responsable technique, je veux traiter les webhooks de façon idempotente, afin de éviter les doubles ventes. | Même événement deux fois → une commande | Must | 3 | L2 | Terminé |
| A-ORD-07 | En tant que gérant, je veux une machine à états de la commande, afin de garder un historique fiable. | Toutes les transitions valides/invalides testées; auteur + horodatage | Must | 5 | L2 | Terminé |
| A-ORD-08 | En tant que client, je veux recevoir un courriel de confirmation et « prête », afin de être informé. | Courriels envoyés | Should | 2 | L2 | Terminé |
| A-ORD-09 | En tant que client, je veux annuler avant la préparation, afin de changer d'idée. | Remboursement + stock libéré | Should | 3 | L2 | Terminé |
| A-ORD-10 | En tant que administrateur, je veux créer des promotions et des codes limités, afin de attirer des clients. | Code limité à 100 jamais utilisé 101 fois, même en concurrence | Could | 5 | L3 | Terminé |
| A-PCK-01 | En tant que client, je veux un code QR signé pour ma commande prête, afin de récupérer vite. | Code ni falsifiable ni modifiable | Must | 5 | L2 | Terminé |
| A-PCK-02 | En tant que commis, je veux lire le code QR ou saisir no + nom, afin de remettre la bonne commande. | Autre magasin ou déjà récupérée → refus clair | Must | 5 | L2 | Terminé |
| A-PCK-03 | En tant que commis, je veux marquer la commande récupérée, afin de tracer la remise. | Deuxième lecture échoue | Must | 2 | L2 | Terminé |
| A-PCK-04 | En tant que gérant, je veux voir les commandes non récupérées après 7 jours, afin de annuler et rembourser. | Signalement + annulation libère le stock | Should | 3 | L3 | Terminé |
| A-INV-01 | En tant que gérant, je veux un grand livre des mouvements de stock, afin de expliquer chaque quantité. | Stock = somme des mouvements (requête fournie) | Must | 5 | L2 | Terminé |
| A-INV-02 | En tant que gérant, je veux saisir une réception de marchandise, afin de mettre le stock à jour. | Lignes SKU + quantité; audit | Must | 3 | L2 | Terminé |
| A-INV-03 | En tant que commis, je veux ajuster le stock avec un motif, afin de corriger les pertes. | Motif obligatoire; > 20 u ou 500 $ → approbation du gérant | Should | 5 | L3 | Terminé |
| A-INV-04 | En tant que commis, je veux exporter la liste de stock faible en CSV, afin de commander à temps. | CSV protégé contre l'injection de formules | Should | 2 | L3 | Terminé |
| A-INV-05 | En tant que commis, je veux préparer les commandes de mon magasin, afin de les rendre prêtes. | Liste, cocher, marquer prête | Must | 5 | L2 | Terminé |
| A-INV-06 | En tant que commis, je veux traiter un retour dans les 30 jours, afin de rembourser et remettre en stock. | Remise en stock si revendable | Could | 3 | L3 | Terminé |
| A-INV-07 | En tant que gérant, je veux transférer du stock entre magasins, afin de équilibrer. | Demande + confirmation | Could | 5 | — | Non retenu (Could) |
| A-ADM-01 | En tant que administrateur, je veux gérer produits, catégories, images, afin de tenir le catalogue. | Type réel et taille d'image validés; audit des prix | Must | 5 | L1 | Terminé |
| A-ADM-02 | En tant que administrateur, je veux gérer les comptes du personnel, afin de contrôler l'accès. | Création, rôle, magasin, désactivation (jamais supprimer) | Must | 3 | L1 | Terminé |
| A-ADM-03 | En tant que administrateur, je veux un tableau de bord des ventes, afin de décider des achats. | Ventes/jour/magasin, top 10, panier moyen, stock faible, statuts | Should | 5 | L3 | Terminé |
| A-ADM-04 | En tant que administrateur, je veux consulter le journal d'audit, afin de enquêter. | Filtres action, date, auteur | Should | 3 | L3 | Terminé |
| A-ADM-05 | En tant que administrateur, je veux gérer la base de connaissances de l'agent, afin de garder l'agent à jour. | Téléverser, réindexer, statistiques de rétroaction | Should | 3 | L3 | Terminé |
| A-ADM-06 | En tant que administrateur, je veux importer des produits par CSV, afin de gagner du temps. | Rapport de validation | Could | 5 | — | Non retenu (Could) |
| A-PRV-01 | En tant que client, je veux gérer mon profil, afin de garder mes infos à jour. | Nom, langue, préférences | Must | 2 | L2 | Terminé |
| A-PRV-02 | En tant que client, je veux exporter mes renseignements en JSON, afin de exercer mon droit d'accès. | Fichier JSON complet | Should | 2 | L3 | Terminé |
| A-PRV-03 | En tant que client, je veux supprimer mon compte, afin de exercer mon droit à l'effacement. | Connexion impossible; champs anonymisés; dossiers financiers intacts | Should | 3 | L3 | Terminé |
| A-PRV-04 | En tant que visiteur, je veux un bandeau de témoins et l'adhésion aux courriels, afin de contrôler mon consentement. | Témoins non essentiels désactivés par défaut | Must | 2 | L1 | Terminé |
| RAG-01 | En tant que visiteur, je veux poser une question à l'agent avec sources citées, afin de avoir une réponse fiable. | Citations obligatoires; « je ne sais pas » sinon | Must | 8 | L2 | Terminé |
| RAG-02 | En tant que responsable sécurité, je veux des garde-fous contre l'injection et le hors sujet, afin de éviter les abus. | Évaluation 40 questions dont adverses | Must | 5 | L3 | Terminé |

## 1.7 Exigences non fonctionnelles

| ID | Comment c'est respecté | Preuve |
|---|---|---|
| ENF-01 | OWASP Top 10 traité | [`security/audit-owasp.md`](security/audit-owasp.md) |
| ENF-02 | Argon2id ; secrets en variables d'environnement ; `.env` ignoré | `core/security.py`, `.gitignore`, détection de secrets |
| ENF-03 | HTTPS (hébergeurs), CORS limité, HSTS, CSP, nosniff, Referrer-Policy | `main.py`, `web/vercel.json`, `test_security_headers` |
| ENF-04 | Rôle + propriété sur chaque route | `tests/test_rbac.py` (matrice), `test_staff.py` (IDOR) |
| ENF-05 | slowapi + verrouillage progressif | `test_lockout_after_5_failures`, `test_rate_limit_on_login`, `test_chat_rate_limited` |
| ENF-06 | Loi 25 | [`privacy/dossier-loi25.md`](privacy/dossier-loi25.md) |
| ENF-07 | Listes paginées ≤ 50 ; lectures indexées ; agent < 8 s | `scripts/locustfile.py`, [`05-rapport-tests.md`](05-rapport-tests.md) |
| ENF-08 | Transactions atomiques ; procédure de sauvegarde testée | [`ops/guide-exploitation.md`](ops/guide-exploitation.md) |
| ENF-09 | Clavier, étiquettes, contraste, alt ; mobile à une main (onglets bas) | `eslint-plugin-jsx-a11y`, `app.css` |
| ENF-10 | i18n FR/EN partout, français par défaut | `web/src/i18n`, `mobile/src/i18n`, `desktop/.../i18n` + tests d'égalité des clés |
| ENF-11 | ruff, ESLint/Prettier, dotnet format, tsc en CI ; couches | `.github/workflows` |
| ENF-12 | Couverture API 90 % (≥ 70 %) | [`05-rapport-tests.md`](05-rapport-tests.md) |
| ENF-13 | Journaux JSON + `request_id`, masquage, `/health` | `core/logging.py`, `test_logs_are_json_and_masked` |
| ENF-14 | Procédure unique (README) + Docker Compose | `README.md`, `docker-compose.yml` |
