# 8. Composants et déploiement

## 8.1 Diagramme de composants

```mermaid
flowchart LR
    subgraph Clients
        WEB[Application web<br/>React + Vite]
        MOB[Application mobile<br/>Expo / React Native]
        DESK[Application de bureau<br/>C# WPF MVVM]
    end
    subgraph API["API FastAPI (/api/v1)"]
        AUTH[Auth + RBAC + MFA]
        CAT[Catalogue + recherche]
        ORD[Panier, commandes, webhooks]
        STAFF[Personnel : préparation,<br/>cueillette, stocks]
        ADM[Administration, rapports, audit]
        RAG[Agent RAG + garde-fous]
        JOBS[Tâches planifiées]
    end
    DB[(PostgreSQL 16<br/>+ pgvector)]
    STRIPE[[Stripe — mode test]]
    MAIL[[Fournisseur de courriel]]
    LLM[[OpenAI / Azure OpenAI]]

    WEB -- "HTTPS JSON + témoin httpOnly" --> API
    MOB -- "HTTPS JSON + SecureStore" --> API
    DESK -- "HTTPS JSON (jetons en mémoire)" --> API
    ORD --> STRIPE
    STRIPE -- "webhook signé" --> ORD
    AUTH --> MAIL
    ORD --> MAIL
    RAG --> LLM
    API --> DB
```

Aucun client n'accède directement à la base de données (section 4).

## 8.2 Diagramme de déploiement (production de démonstration)

```mermaid
flowchart TB
    subgraph Poste["«device» Poste du magasin (Windows 10/11)"]
        EXE["«artifact» QuincaillerieLaurentienne.Personnel.exe<br/>(GitHub Releases, .NET 8 autonome)"]
        SCAN["«device» Lecteur QR USB (clavier) / webcam"]
    end
    subgraph Tel["«device» Téléphone Android"]
        APK["«artifact» APK Expo (EAS Build)"]
    end
    subgraph Nav["«device» Navigateur"]
        SPA["«artifact» SPA React"]
    end
    subgraph Vercel["«execution environment» Vercel"]
        STATIC["Fichiers statiques + réécriture /api → API"]
    end
    subgraph Render["«execution environment» Render (Docker)"]
        UV["«artifact» api : uvicorn + FastAPI<br/>alembic upgrade head au démarrage"]
    end
    subgraph Neon["«execution environment» Neon"]
        PG[("PostgreSQL 16 + pgvector")]
    end
    Nav -- HTTPS --> Vercel
    STATIC -- "HTTPS (même origine pour le navigateur)" --> UV
    Poste -- HTTPS --> UV
    Tel -- HTTPS --> UV
    UV -- "TLS 5432" --> PG
    UV -- HTTPS --> STRIPE[[Stripe]]
    UV -- HTTPS --> LLM[[OpenAI]]
    UV -- SMTP TLS --> SMTP[[Courriel]]
```

Choix justifiés dans [ADR-0005](../adr/0005-hebergement-et-proxy-vercel.md) : la réécriture Vercel `/api/*` rend l'API
« même origine » pour le navigateur, ce qui permet un témoin `SameSite=Strict` sans exposer de CORS permissif.
