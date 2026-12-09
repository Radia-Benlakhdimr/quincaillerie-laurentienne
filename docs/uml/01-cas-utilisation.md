# 1. Cas d'utilisation

## 1.1 Acteurs

| Acteur | Type | Description (A.3) |
|---|---|---|
| Visiteur | Principal, humain | Non authentifié : consulte le catalogue, la disponibilité, utilise l'agent, s'inscrit. |
| Client | Principal, humain | Généralisation du Visiteur : panier, paiement, commandes, code QR, profil, vie privée. |
| Commis | Principal, humain | Employé d'un magasin (application de bureau) : stocks de son magasin, préparation, cueillette. |
| Gérant | Principal, humain | Généralisation du Commis : réception, approbation des ajustements, annulation. |
| Administrateur | Principal, humain | Siège social (web) : produits, prix, promotions, utilisateurs, rapports, audit, base de connaissances. |
| Stripe | Secondaire, système | Traite le paiement et appelle le webhook signé. |
| Fournisseur de courriel | Secondaire, système | Livre les courriels transactionnels. |
| Fournisseur LLM | Secondaire, système | Calcule les embeddings et génère les réponses de l'agent. |
| Horloge (planificateur) | Secondaire, système | Déclenche l'expiration des réservations et la purge des données. |

Relations entre acteurs : **Client ⟶ Visiteur** et **Gérant ⟶ Commis** (généralisation : l'acteur spécialisé peut tout
faire ce que fait l'acteur général).

## 1.2 Diagramme de cas d'utilisation

Notation UML standard : voir [`puml/cas-utilisation.puml`](puml/cas-utilisation.puml). Vue Mermaid (rendue sur GitHub) :

```mermaid
flowchart LR
    V((Visiteur))
    C((Client))
    K((Commis))
    G((Gérant))
    A((Administrateur))
    S[/Stripe/]
    L[/Fournisseur LLM/]
    H[/Horloge/]

    subgraph Boutique["Système Quincaillerie Laurentienne — Boutique"]
        UC1([Consulter le catalogue])
        UC2([Rechercher un produit])
        UC3([Voir la disponibilité par magasin])
        UC4([Poser une question à l'agent])
        UC5([Créer un compte])
        UC6([Gérer son panier])
        UC7([Passer une commande])
        UC8([Payer la commande])
        UC9([Suivre sa commande])
        UC10([Présenter le code QR])
        UC11([Annuler sa commande])
        UC12([Exporter / supprimer ses données])
    end
    subgraph Magasin["Système — Opérations en magasin (bureau)"]
        UC20([S'authentifier avec MFA])
        UC21([Préparer une commande])
        UC22([Valider une cueillette])
        UC23([Ajuster le stock])
        UC24([Recevoir de la marchandise])
        UC25([Approuver un ajustement])
        UC26([Annuler et rembourser])
        UC27([Exporter le stock faible])
    end
    subgraph Siege["Système — Administration (web)"]
        UC30([Gérer les produits])
        UC31([Gérer les utilisateurs et rôles])
        UC32([Gérer les promotions])
        UC33([Consulter le tableau de bord])
        UC34([Consulter le journal d'audit])
        UC35([Gérer la base de connaissances])
        UC36([Expirer les réservations])
    end

    V --- UC1 & UC2 & UC3 & UC4 & UC5
    C -. généralise .-> V
    C --- UC6 & UC7 & UC9 & UC10 & UC11 & UC12
    UC7 -. "«include»" .-> UC8
    UC8 --- S
    UC4 --- L
    K --- UC20 & UC21 & UC22 & UC23 & UC27
    G -. généralise .-> K
    G --- UC24 & UC25 & UC26
    UC23 -. "«extend» au-delà du seuil" .-> UC25
    A --- UC20 & UC30 & UC31 & UC32 & UC33 & UC34 & UC35
    H --- UC36
```

## 1.3 Liste des cas d'utilisation, priorités et traçabilité

| # | Cas d'utilisation | Acteur | Priorité | Exigences | Itération (livrable) |
|---|---|---|---|---|---|
| UC1 | Consulter le catalogue | Visiteur | Must | A-CAT-01, A-CAT-02 | L1 |
| UC2 | Rechercher un produit (FR/EN, sans accents) | Visiteur | Must | A-CAT-03, A-CAT-04 | L1 |
| UC3 | Voir la disponibilité par magasin | Visiteur | Must | A-CAT-02 | L1 |
| UC4 | Poser une question à l'agent | Visiteur | Must | Section 7, A.9 | L2 (v1), L3 (v2) |
| UC5 | Créer un compte et confirmer son courriel | Visiteur | Must | A-AUTH-01, 03 | L1 |
| UC6 | Gérer son panier | Client | Must | A-ORD-01, 02 | L2 |
| UC7 | Passer une commande | Client | Must | A-ORD-03, 04, RA-A-01, 07 | L2 |
| UC8 | Payer la commande (Stripe) | Client, Stripe | Must | A-ORD-05, 06 | L2 |
| UC9 | Suivre sa commande | Client | Must | A-ORD-07, A-ORD-08 | L2 |
| UC10 | Présenter le code QR | Client | Must | A-PCK-01 | L2 |
| UC11 | Annuler sa commande | Client | Should | A-ORD-09, RA-A-05 | L2 |
| UC12 | Exporter / supprimer ses données | Client | Should | A-PRV-02, 03 | L3 |
| UC20 | S'authentifier avec MFA | Personnel | Should (exigé au L3) | A-AUTH-02, 06, 07 | L1 / L3 |
| UC21 | Préparer une commande | Commis | Must | A-INV-05 | L2 |
| UC22 | Valider une cueillette | Commis | Must | A-PCK-02, 03, RA-A-06 | L2 |
| UC23 | Ajuster le stock | Commis | Should | A-INV-01, 03 | L2 |
| UC24 | Recevoir de la marchandise | Gérant | Must | A-INV-02 | L2 |
| UC25 | Approuver un ajustement | Gérant | Should | A-INV-03 | L3 |
| UC26 | Annuler et rembourser | Gérant | Should | A-PCK-04, RA-A-05 | L3 |
| UC27 | Exporter le stock faible | Commis | Should | A-INV-04 | L3 |
| UC30 | Gérer les produits | Administrateur | Must | A-ADM-01 | L1 |
| UC31 | Gérer les utilisateurs et rôles | Administrateur | Must | A-ADM-02, A-AUTH-05 | L1 / L3 |
| UC32 | Gérer les promotions | Administrateur | Could | A-ORD-10 | L3 |
| UC33 | Consulter le tableau de bord | Administrateur | Should | A-ADM-03 | L3 |
| UC34 | Consulter le journal d'audit | Administrateur | Should | A-ADM-04 | L3 |
| UC35 | Gérer la base de connaissances | Administrateur | Should | A-ADM-05 | L3 |
| UC36 | Expirer les réservations | Horloge | Must | RA-A-02 | L2 |

## 1.4 Descriptions textuelles (gabarit de Roques)

### UC7 + UC8 — Passer et payer une commande

| Rubrique | Contenu |
|---|---|
| **Acteur principal** | Client |
| **Acteurs secondaires** | Stripe, Fournisseur de courriel |
| **Objectif** | Acheter des articles disponibles dans un magasin choisi et les réserver pour la cueillette. |
| **Préconditions** | Le client est authentifié ; son courriel est vérifié ; son panier contient au moins un article ; un magasin de cueillette est choisi. |
| **Postconditions (succès)** | Une commande `paid` existe ; le stock du magasin est diminué (mouvements `reservation` puis `sale`) ; un courriel de confirmation est envoyé. |
| **Postconditions (échec)** | Aucune donnée partielle : pas de commande payée, stock et réservations inchangés (ENF-08). |

**Scénario nominal**

1. Le client demande à payer son panier.
2. Le système vérifie que le courriel est confirmé et que le magasin est choisi.
3. Le système recalcule les prix, rabais, TPS et TVQ à partir du catalogue (les prix envoyés par le client sont ignorés).
4. Le système verrouille les lignes de stock du magasin, vérifie la disponibilité et **réserve** les quantités pour 15 minutes.
5. Le système crée la commande `pending_payment` et une session Stripe Checkout au montant calculé.
6. Le client paie sur la page sécurisée de Stripe.
7. Stripe envoie l'événement `checkout.session.completed` **signé** au webhook.
8. Le système vérifie la signature, enregistre l'identifiant d'événement (idempotence), transforme la réservation en vente et passe la commande à `paid`.
9. Le système envoie le courriel de confirmation ; le client voit sa commande « Payée ».

**Scénarios alternatifs**

- 2a. Courriel non vérifié → message « Vérifiez votre courriel » ; fin en échec.
- 4a. Stock insuffisant pour au moins un article → le système annule la transaction et indique les articles manquants (409). Le client change de magasin ou retire l'article (retour à 1).
- 4b. Code promotionnel saisi → le système verrouille le code, vérifie dates et limite d'utilisation ; limite atteinte → message, fin en échec.
- 6a. Le client ne paie pas en 15 minutes → l'Horloge (UC36) expire la commande et libère la réservation.
- 7a. Le même événement est reçu deux fois → le second est ignoré (« duplicate ») : aucune double vente.
- 7b. Événement sans signature valide → réponse 400, rien n'est modifié.
- 7c. Paiement reçu après expiration → si le stock est encore là, la vente est faite ; sinon remboursement automatique.

**Exigences non fonctionnelles** : concurrence (50 acheteurs pour 5 unités → 5 commandes, A-D1), montants en cents (A-D6), HTTPS.

### UC22 — Valider une cueillette

| Rubrique | Contenu |
|---|---|
| **Acteur principal** | Commis (application de bureau) |
| **Préconditions** | Le commis est authentifié avec MFA et affecté au magasin ; la commande est `ready_for_pickup`. |
| **Postconditions** | La commande est `picked_up`, avec le commis et l'heure ; le jeton de cueillette est inutilisable. |

**Scénario nominal**

1. Le client présente le code QR (téléphone ou compte web).
2. Le commis le lit avec le lecteur USB (mode clavier) ou la caméra.
3. Le système vérifie la signature HMAC et l'expiration du jeton.
4. Le système vérifie que la commande appartient au magasin du commis et qu'elle est prête.
5. Le système passe la commande à `picked_up`, enregistre le commis et efface l'empreinte du jeton.
6. L'application affiche « Commande remise » et la liste des articles à remettre.

**Scénarios alternatifs**

- 2a. Pas de téléphone : le commis saisit le numéro de commande et le nom de famille.
- 3a. Jeton modifié ou fabriqué → « Code QR invalide » ; rien ne change.
- 4a. Commande d'un autre magasin → « Commande appartenant à un autre magasin (nom) » ; rien ne change.
- 4b. Commande déjà récupérée → « Déjà récupérée le <date> par <commis> ».
- 4c. Commande pas encore prête → message ; rien ne change.

### UC21 — Préparer une commande

1. Le commis ouvre l'écran Préparation : le système liste les commandes `paid` / `preparing` de son magasin.
2. Le commis choisit une commande ; le système affiche la liste de prélèvement (SKU, nom, quantité).
3. Le commis imprime le bon de préparation (facultatif) et coche chaque article prélevé (la 1re coche fait passer la commande à `preparing`).
4. Le commis marque la commande comme prête.
5. Le système passe la commande à `ready_for_pickup`, émet le jeton de cueillette signé et envoie le courriel « prête ».

Alternatif 4a : tous les articles ne sont pas cochés → confirmation demandée. Alternatif 5a : la commande a changé
d'état entre-temps (annulée par le client) → 409 « transition invalide », la liste est actualisée.

### UC23 / UC25 — Ajuster le stock et approuver

1. Le commis choisit un produit, saisit une quantité (+/−) et un **motif obligatoire**.
2. Si |quantité| < 20 unités et valeur < 500 $, le système applique l'ajustement et l'inscrit au grand livre.
3. Sinon (commis), le système crée une **demande d'approbation** ; le gérant la voit dans « Approbations ».
4. Le gérant approuve (application + grand livre + audit) ou refuse. Il ne peut pas approuver sa propre demande.

Alternatif : l'ajustement rendrait le stock inférieur aux quantités réservées → refus (409).

### UC4 — Poser une question à l'agent

1. Le visiteur écrit sa question dans le widget.
2. Le système applique les garde-fous d'entrée (injection d'invite, hors sujet, danger électricité / gaz / structure).
3. Si la question porte sur un prix ou un stock, le système interroge l'API en temps réel (`get_availability`).
4. Le système récupère les passages les plus pertinents (pgvector + plein texte), dans la langue de la question.
5. Le système génère une réponse **uniquement** à partir des passages et cite les titres des documents.
6. Le système masque les renseignements personnels et conserve l'échange 90 jours ; le visiteur peut noter la réponse.

Alternatifs : 2a injection → refus poli ; 2b hors sujet → refus ; 2c danger → message de sécurité + recommandation
d'un maître électricien ; 4a aucun passage pertinent → « Je ne sais pas » + numéro du magasin.
