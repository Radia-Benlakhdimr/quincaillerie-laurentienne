# 6. Modélisation de la navigation

Roques (chap. 6) modélise la navigation avec un diagramme d'états : chaque **état** est une page (ou un écran),
chaque **transition** une action de l'utilisateur. Les états grisés exigent une authentification.

## 6.1 Site web — client

```mermaid
stateDiagram-v2
    [*] --> Accueil
    Accueil --> Catalogue : Voir le catalogue / catégorie
    Accueil --> Recherche : rechercher(q)
    Catalogue --> FicheProduit : choisir un produit
    Recherche --> FicheProduit
    FicheProduit --> Panier : Ajouter au panier
    Accueil --> Magasins
    state "Espace client (authentifié)" as Espace {
        Panier --> Connexion : [non connecté] Se connecter pour payer
        Connexion --> Panier : succès (fusion du panier invité)
        Panier --> StripeCheckout : Payer [magasin choisi, stock OK]
        StripeCheckout --> DetailCommande : retour success_url
        MesCommandes --> DetailCommande
        DetailCommande --> CodeQR : [ready_for_pickup]
        Profil --> ViePrivee : Mes données
        ViePrivee --> Accueil : Supprimer mon compte
    }
    Connexion --> Inscription : Créer un compte
    Inscription --> VerificationCourriel : lien reçu par courriel
    Connexion --> MotDePasseOublie
    Accueil --> Agent : widget (toutes les pages publiques)
```

## 6.2 Site web — administration (rôle administrateur + MFA)

```mermaid
stateDiagram-v2
    [*] --> Connexion
    Connexion --> MFA : mot de passe valide [personnel]
    MFA --> TableauDeBord : code TOTP valide
    TableauDeBord --> Produits
    TableauDeBord --> Utilisateurs
    TableauDeBord --> Promotions
    TableauDeBord --> Avis
    TableauDeBord --> Audit
    TableauDeBord --> BaseConnaissances
    Produits --> FormulaireProduit : Nouveau / Modifier
    FormulaireProduit --> Produits : Enregistrer (audit before/after)
```

## 6.3 Application de bureau (personnel)

```mermaid
stateDiagram-v2
    [*] --> Connexion
    Connexion --> MFA : mot de passe valide
    MFA --> TableauDeBord : code valide
    state "Espace de travail (magasin sélectionné)" as Travail {
        TableauDeBord --> Preparation
        TableauDeBord --> Cueillette
        TableauDeBord --> Stocks
        TableauDeBord --> Reception : [gérant]
        TableauDeBord --> Approbations : [gérant]
        Preparation --> Impression : Imprimer le bon
        Cueillette --> Camera : Lire avec la caméra
        Stocks --> ExportCSV
    }
    Travail --> Connexion : Se déconnecter / session expirée
```

## 6.4 Application mobile (client)

```mermaid
stateDiagram-v2
    [*] --> Catalogue
    state "Onglets" as Tabs {
        Catalogue
        Panier
        Commandes
        Conseiller
        Compte
    }
    Catalogue --> Produit
    Produit --> Panier : Ajouter
    Panier --> PaiementStripe : Payer
    PaiementStripe --> DetailCommande
    Commandes --> DetailCommande
    DetailCommande --> QRPleinEcran : [prête] (fonctionne hors ligne)
```
