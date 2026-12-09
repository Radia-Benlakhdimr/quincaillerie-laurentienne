# 2. Diagrammes de séquence système (DSS)

Au niveau « système », l'application est une **boîte noire** : on ne montre que les messages échangés entre les
acteurs et le système (Roques, chap. 4). Les détails internes sont au [chapitre 7](07-conception.md).

## 2.1 Passer et payer une commande (UC7 + UC8)

```mermaid
sequenceDiagram
    actor C as Client
    participant Sys as Système QL
    participant S as Stripe
    C->>Sys: choisirMagasin(storeId)
    Sys-->>C: panier recalculé (disponibilité par article)
    C->>Sys: payer(codePromo?)
    alt courriel non vérifié / stock insuffisant
        Sys-->>C: erreur 403 / 409 (articles manquants)
    else disponible
        Sys->>Sys: réserver le stock 15 min, créer commande pending_payment
        Sys->>S: créer session Checkout (montant calculé par le serveur)
        S-->>Sys: url de paiement
        Sys-->>C: redirection vers Stripe
        C->>S: saisir la carte (jamais vue par QL)
        S->>Sys: webhook checkout.session.completed (signé)
        Sys->>Sys: vérifier signature + idempotence, vendre, passer à paid
        Sys-->>S: 200
        Sys-->>C: courriel « Commande confirmée »
    end
    opt pas de paiement en 15 min
        Note over Sys: L'Horloge expire la commande et libère le stock
    end
```

## 2.2 Valider une cueillette (UC22)

```mermaid
sequenceDiagram
    actor Cl as Client
    actor K as Commis
    participant Sys as Système QL
    Cl->>K: présente le code QR
    K->>Sys: validerCueillette(storeId, jeton)
    alt jeton falsifié / expiré
        Sys-->>K: 400 « Code QR invalide »
    else autre magasin
        Sys-->>K: 409 « Commande appartenant à un autre magasin »
    else déjà récupérée
        Sys-->>K: 409 « Déjà récupérée le … par … »
    else valide
        Sys-->>K: 200 commande picked_up + articles
        K->>Cl: remet la commande
    end
```

## 2.3 Préparer une commande (UC21)

```mermaid
sequenceDiagram
    actor K as Commis
    participant Sys as Système QL
    actor Cl as Client
    K->>Sys: listerCommandes(storeId, "to_prepare")
    Sys-->>K: commandes paid / preparing
    loop pour chaque article prélevé
        K->>Sys: cocherArticle(orderId, itemId)
        Sys-->>K: commande (preparing)
    end
    K->>Sys: marquerPrete(orderId)
    Sys-->>K: commande ready_for_pickup
    Sys-->>Cl: courriel « Commande prête » + code QR dans le compte
```

## 2.4 Poser une question à l'agent (UC4)

```mermaid
sequenceDiagram
    actor V as Visiteur
    participant Sys as Système QL
    participant L as Fournisseur LLM
    V->>Sys: question(texte, langue)
    alt injection / hors sujet
        Sys-->>V: refus poli
    else
        Sys->>L: embedding(question)
        L-->>Sys: vecteur
        Sys->>Sys: récupération top-k + plein texte
        Sys->>L: générer(invite système + passages délimités + question)
        L-->>Sys: réponse
        Sys-->>V: réponse + sources citées
        V->>Sys: noter(utile / pas utile)
    end
```

## 2.5 Opérations système

| Opération | Route (API) | Préconditions | Postconditions |
|---|---|---|---|
| `choisirMagasin(storeId)` | `PUT /cart` | client connecté | panier rattaché au magasin |
| `ajouterAuPanier(productId, qte)` | `POST /cart/items` | produit actif ; qte ≤ 20 | ligne créée ou incrémentée |
| `payer(codePromo?)` | `POST /checkout` | courriel vérifié ; magasin choisi ; stock suffisant | commande `pending_payment`, stock réservé 15 min |
| `confirmerPaiement(événement)` | `POST /webhooks/stripe` | signature valide ; événement jamais vu | commande `paid`, stock vendu, courriel envoyé |
| `annuler(orderId)` | `POST /orders/{id}/cancel` | propriétaire ; état `paid` | `cancelled` → `refunded`, stock remis |
| `marquerPrete(orderId)` | `POST /staff/orders/{id}/ready` | commis du magasin ; `paid`/`preparing` | `ready_for_pickup`, jeton émis |
| `validerCueillette(storeId, jeton)` | `POST /staff/pickups/validate` | commis du magasin ; jeton valide ; `ready_for_pickup` | `picked_up`, jeton révoqué |
| `ajusterStock(storeId, productId, delta, motif)` | `POST /staff/inventory/adjust` | motif ≥ 3 car. | appliqué ou demande d'approbation |
| `question(texte)` | `POST /chat/messages` | débit ≤ 20/min | réponse citée ou refus ; échange masqué conservé |
