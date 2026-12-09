# 5. Diagrammes d'activité

## 5.1 Paiement d'un panier — `orders.checkout()` (A-ORD-03/04, A-D1, A-D2)

```mermaid
flowchart TD
    start([Début : POST /checkout]) --> v1{Courriel vérifié?}
    v1 -- non --> e1[403 email_not_verified] --> fin([Fin])
    v1 -- oui --> v2{Panier non vide et magasin choisi?}
    v2 -- non --> e2[400 cart_empty / store_required] --> fin
    v2 -- oui --> p1[Lire produits et quantités<br/>prix du client ignorés]
    p1 --> v3{Code promo?}
    v3 -- oui --> p2[SELECT promo FOR UPDATE<br/>vérifier dates et limite] --> v4{Valide?}
    v4 -- non --> e3[400/409 promo] --> fin
    v4 -- oui --> p3
    v3 -- non --> p3[Calculer sous-total, rabais,<br/>TPS 5 %, TVQ 9,975 % en cents]
    p3 --> p4[Créer commande pending_payment]
    p4 --> p5[SELECT inventory FOR UPDATE<br/>ordre croissant de product_id]
    p5 --> v5{disponible ≥ quantité<br/>pour chaque ligne?}
    v5 -- non --> r1[ROLLBACK] --> e4[409 insufficient_stock + articles] --> fin
    v5 -- oui --> p6[reserved += qté ; mouvements « reservation »<br/>expiration = maintenant + 15 min]
    p6 --> c1[COMMIT]
    c1 --> p7[Créer session Stripe Checkout]
    p7 --> v6{Stripe répond?}
    v6 -- non --> p8[Expirer la commande, libérer] --> e5[502] --> fin
    v6 -- oui --> ok[201 checkout_url] --> fin
```

## 5.2 Réception d'un webhook Stripe — `handle_stripe_event()` (A-ORD-05/06, A-D3)

```mermaid
flowchart TD
    s([POST /webhooks/stripe]) --> sig{Signature HMAC valide<br/>et horodatage ≤ 5 min?}
    sig -- non --> x1[400 invalid_signature] --> f([Fin])
    sig -- oui --> ins[INSERT payment_events<br/>ON CONFLICT DO NOTHING]
    ins --> dup{Ligne insérée?}
    dup -- non --> x2[200 duplicate<br/>rien n'est modifié] --> f
    dup -- oui --> typ{Type d'événement}
    typ -- autre --> x3[200 ignored] --> f
    typ -- session expirée --> exp[Expirer la commande] --> f
    typ -- paiement réussi --> lock[SELECT order FOR UPDATE]
    lock --> amt{Montant = total?}
    amt -- non --> x4[Audit « mismatch », ignorer] --> f
    amt -- oui --> st{État de la commande}
    st -- pending_payment --> sale[on_hand -= q ; reserved -= q<br/>mouvements « sale » ; état paid] --> mail[Courriel de confirmation] --> f
    st -- expired --> stock{Stock encore disponible?}
    stock -- oui --> sale
    stock -- non --> refund[Rembourser ; paid → cancelled → refunded] --> f
    st -- déjà payée --> x5[200 ignored] --> f
```

## 5.3 Ingestion de la base de connaissances (section 7.1)

```mermaid
flowchart TD
    a([python rag/ingest.py]) --> b[Pour chaque fichier .md de rag/sources]
    b --> c{approved: true?}
    c -- non --> b
    c -- oui --> d[Empreinte SHA-256 métadonnées + contenu]
    d --> e{Empreinte inchangée?}
    e -- oui --> b
    e -- non --> g[Découper par paragraphes<br/>~320 mots, chevauchement 50]
    g --> h[Calculer les embeddings]
    h --> i[Remplacer les fragments du document<br/>dans document_chunks]
    i --> b
    b -- terminé --> j[Supprimer de l'index les documents retirés du dossier]
    j --> k([COMMIT + statistiques])
```
