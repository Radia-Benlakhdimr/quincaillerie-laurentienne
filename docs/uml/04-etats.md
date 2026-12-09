# 4. Diagrammes d'états

## 4.1 Classe `Order` (A-ORD-07)

Toute transition absente est refusée par `app/services/order_states.py` (HTTP 409). Chaque transition est
horodatée avec son auteur dans `order_status_history`. Tests : `tests/test_orders.py::test_valid_transitions` et
`test_invalid_transitions_refused` (toutes les paires).

```mermaid
stateDiagram-v2
    [*] --> pending_payment : payer() / réserver le stock 15 min
    pending_payment --> paid : webhook signé [montant = total] / vendre le stock
    pending_payment --> expired : after(15 min) / libérer la réservation
    pending_payment --> cancelled : annulation avant paiement / libérer
    expired --> paid : paiement tardif [stock encore disponible]
    paid --> preparing : 1er article coché (commis)
    paid --> cancelled : annuler() [client ou gérant] / rembourser, remettre en stock
    preparing --> ready_for_pickup : marquerPrête() / émettre jeton QR, courriel
    preparing --> cancelled : annuler() [gérant]
    ready_for_pickup --> picked_up : validerCueillette() [jeton valide, bon magasin] / révoquer jeton
    ready_for_pickup --> cancelled : annuler() [gérant, > 7 jours]
    cancelled --> refunded : remboursement Stripe
    picked_up --> refunded : retour [≤ 30 jours]
    refunded --> [*]
    picked_up --> [*]
    expired --> [*]
```

Règles d'affaires représentées : RA-A-02 (15 min), RA-A-05 (annulation client seulement à `paid`),
RA-A-06 (jeton valide une fois, un magasin, tant que `ready_for_pickup`), RA-A-08 (retours 30 jours).

## 4.2 Jeton de cueillette (A-PCK-01, RA-A-06)

```mermaid
stateDiagram-v2
    [*] --> Inexistant
    Inexistant --> Valide : commande ready_for_pickup / signer HMAC(order, store, nonce, exp), stocker empreinte
    Valide --> Utilise : lecture valide au bon magasin / empreinte = NULL
    Valide --> Expire : after(14 jours)
    Valide --> Revoque : commande annulée / empreinte = NULL
    Utilise --> [*]
    Expire --> [*]
    Revoque --> [*]
    note right of Valide
        Une 2e lecture d'un jeton Utilise
        renvoie « Déjà récupérée le … par … ».
        Un jeton modifié échoue à la
        vérification HMAC (temps constant).
    end note
```

## 4.3 Demande d'ajustement de stock (A-INV-03)

```mermaid
stateDiagram-v2
    [*] --> Appliquee : |delta| < 20 et valeur < 500 $ ou auteur = gérant
    [*] --> EnAttente : commis et seuil dépassé
    EnAttente --> Approuvee : gérant approuve [gérant ≠ demandeur] / appliquer + grand livre + audit
    EnAttente --> Refusee : gérant refuse / audit
    Appliquee --> [*]
    Approuvee --> [*]
    Refusee --> [*]
```

## 4.4 Session de l'employé (application de bureau)

```mermaid
stateDiagram-v2
    [*] --> Deconnecte
    Deconnecte --> MotDePasseValide : connexion (courriel + mot de passe)
    MotDePasseValide --> ConfigurationMFA : première connexion [MFA non configurée]
    ConfigurationMFA --> Authentifie : code TOTP valide
    MotDePasseValide --> Authentifie : code TOTP valide
    Authentifie --> Authentifie : jeton expiré / rafraîchissement automatique (rotation)
    Authentifie --> Deconnecte : déconnexion / révoquer le jeton de rafraîchissement
    Authentifie --> Deconnecte : jeton révoqué ou réutilisé / « Session expirée »
```
