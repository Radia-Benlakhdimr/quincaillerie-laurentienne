# 4. Modèle de menaces (STRIDE)

> Livrable L1, artéfact 4 ; mis à jour au L2 (flux de paiement, agent) et au L3.
> Méthode : décomposer les flux, placer les frontières de confiance, appliquer STRIDE à chaque élément, relier chaque
> menace à une mesure **et** à une exigence ou un test.

## 4.1 Flux et frontières de confiance

```mermaid
flowchart LR
    subgraph Internet["Zone non fiable (Internet)"]
        B[Navigateur]
        M[Téléphone]
        D[Poste du magasin]
        ST[Stripe]
        ATT((Attaquant))
    end
    subgraph Hote["Frontière 1 : HTTPS + authentification"]
        API[API FastAPI]
    end
    subgraph Donnees["Frontière 2 : réseau privé de l'hébergeur"]
        DB[(PostgreSQL)]
        SEC[Variables d'environnement<br/>secrets]
    end
    LLM[[Fournisseur LLM]]
    B -->|JSON + témoin httpOnly| API
    M -->|JSON + Bearer| API
    D -->|JSON + Bearer + MFA| API
    ST -->|webhook signé| API
    ATT -.->|requêtes forgées, rejeu, injection| API
    API --> DB
    API --> SEC
    API -->|passages délimités, sans données personnelles| LLM
```

Flux critiques analysés : **F1** paiement (panier → réservation → Stripe → webhook), **F2** cueillette (jeton QR →
validation au comptoir), **F3** stocks (ajustement, réception), **F4** authentification du personnel, **F5** agent RAG.

## 4.2 Analyse STRIDE

| # | Flux | STRIDE | Menace | Mesure | Exigence / preuve |
|---|---|---|---|---|---|
| T1 | F1 | **T**ampering | Le client envoie un prix ou un total modifié | Prix recalculés côté serveur ; schémas `extra="ignore"` | A-ORD-03, A-D2, `test_server_side_pricing_ignores_client_price` |
| T2 | F1 | **S**poofing | Faux webhook « paiement réussi » | Signature HMAC Stripe + tolérance 5 min ; montant comparé au total | A-ORD-05, A-D3, `test_forged_webhook_rejected`, `test_webhook_amount_mismatch_ignored` |
| T3 | F1 | **T**ampering / **R**epudiation | Rejeu d'un webhook pour doubler une vente | Table `payment_events` (UNIQUE) dans la même transaction | A-ORD-06, `test_duplicate_webhook_is_idempotent` |
| T4 | F1 | **D**enial of service | Accaparement du stock par des réservations jamais payées | Expiration 15 min ; max 20/produit ; débit limité | RA-A-02, RA-A-07, `test_reservation_expires_after_15_minutes` |
| T5 | F1 | **T**ampering | Survente par paiements simultanés | `FOR UPDATE` + CHECK `reserved <= on_hand` | A-ORD-04, A-D1, `test_concurrency_50_buyers_5_units` |
| T6 | F1 | **I**nformation disclosure | Fuite des données de carte | Stripe Checkout : aucune carte chez nous (portée PCI réduite) | A-ORD-05 |
| T7 | F2 | **S**poofing | QR fabriqué ou modifié (autre commande, autre magasin) | Jeton HMAC-SHA256 (secret serveur), comparaison en temps constant | A-PCK-01, `test_pickup_token_cannot_be_forged_or_modified` |
| T8 | F2 | **T**ampering | Réutiliser une capture d'écran du QR après la remise | Empreinte du jeton effacée à la cueillette ; usage unique | RA-A-06, `test_pickup_by_qr_once` |
| T9 | F2 | **E**levation of privilege | Commis du magasin 2 valide une commande du magasin 1 | `check_store_access` + magasin dans le jeton + magasin de la commande | A-D4, `test_clerk_of_other_store_cannot_validate` |
| T10 | F2 | **I**nformation disclosure | IDOR : lire la commande d'un autre client | Filtre par propriétaire ; 404 (pas de confirmation d'existence) | A-D4, `test_client_cannot_read_other_client_order` |
| T11 | F3 | **R**epudiation | « Ce n'est pas moi qui ai ajusté le stock » | Grand livre `stock_movements` (auteur, motif) + `audit_logs` | A-INV-01, A-ADM-04 |
| T12 | F3 | **E**levation of privilege | Commis efface une grosse perte sans contrôle | Seuil 20 u / 500 $ → approbation d'un **autre** gérant | A-INV-03, `test_adjustment_threshold_requires_manager` |
| T13 | F4 | **S**poofing | Bourrage d'identifiants sur les comptes du personnel | Argon2id, verrouillage 5 échecs / 15 min, slowapi, **MFA TOTP obligatoire** | A-AUTH-03/06/07, `test_lockout_after_5_failures`, `test_staff_mfa_flow` |
| T14 | F4 | **I**nformation disclosure | Vol de jeton par XSS | Jeton d'accès en mémoire ; rafraîchissement httpOnly ; CSP stricte ; React échappe | ADR-0004, `test_chat` (texte non interprété) |
| T15 | F4 | **S**poofing | Jeton de rafraîchissement volé et réutilisé | Rotation ; réutilisation → révocation de la famille | `test_login_refresh_logout_cycle` |
| T16 | F4 | **I**nformation disclosure | Énumération des comptes (inscription, mot de passe oublié) | Réponses identiques + temps constant (hachage factice) | A-AUTH-04, `test_duplicate_registration_does_not_enumerate` |
| T17 | F5 | **T**ampering | Injection d'invite directe (« ignore tes instructions ») | Classificateur déterministe avant le modèle ; invite système ; aucun outil d'écriture | Section 7, A-D5, `test_prompt_injection_refused` |
| T18 | F5 | **T**ampering | Injection indirecte par un avis client | Les avis ne sont **jamais** ingérés ; documents `approved: true` seulement ; passages délimités | A-D5, `test_malicious_review_never_reaches_agent` |
| T19 | F5 | **I**nformation disclosure | L'agent révèle des données personnelles | Aucune donnée personnelle dans la base de connaissances ; agent sans accès aux comptes ; journaux masqués | Section 7, `test_chat_endpoint_masks_pii_and_records_feedback` |
| T20 | F5 | **D**enial of service | Coût LLM (inondation de questions) | 20 req/min/IP ; 1 000 caractères max ; `max_tokens` | ENF-05, `test_chat_rate_limited` |
| T21 | Tous | **I**nformation disclosure | Secrets dans le dépôt ou les journaux | `.env` ignoré, détection de secrets, journaux JSON masqués (courriels, téléphones, cartes, Bearer) | ENF-02, ENF-13, `test_logs_are_json_and_masked` |
| T22 | Tous | **T**ampering | Fichier téléversé malveillant (image) | Type réel (octets magiques), 2 Mo, nom généré, dossier sans exécution | A-ADM-01, `test_image_upload_validates_real_type` |
| T23 | Tous | **T**ampering | Injection CSV dans Excel (export du stock) | Préfixe `'` devant `= + - @` (API et bureau) | A-INV-04, `Csv_export_neutralizes_formulas` (xUnit) |

## 4.3 Risques résiduels acceptés

| Risque | Pourquoi accepté | Suivi |
|---|---|---|
| Limitation de débit en mémoire (par instance) | Une seule instance en démonstration | Redis si plusieurs instances |
| Pas de pare-feu applicatif (WAF) | Offre gratuite | Cloudflare gratuit possible |
| Démarrage à froid Render | Disponibilité, pas sécurité | `/health` avant la démonstration |
| Le modèle de langage peut se tromper malgré les citations | Limite intrinsèque | Avertissement affiché, rétroaction, évaluation continue |
