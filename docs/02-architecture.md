# 2. Architecture

> Livrable L1, artéfact 2. Diagrammes C4 (niveaux 1 et 2) et décisions d'architecture (ADR).

## 2.1 C4 niveau 1 — Contexte

```mermaid
flowchart TB
    client([Client / Visiteur])
    staff([Personnel des magasins<br/>commis, gérants])
    admin([Siège social<br/>administrateurs])
    sys["Plateforme omnicanal<br/>Quincaillerie Laurentienne"]
    stripe[[Stripe<br/>paiements, mode test]]
    mail[[Fournisseur de courriel]]
    llm[[OpenAI / Azure OpenAI<br/>embeddings + génération]]
    client -- "achète, suit ses commandes, pose des questions" --> sys
    staff -- "prépare, remet, gère les stocks" --> sys
    admin -- "catalogue, utilisateurs, rapports" --> sys
    sys -- "sessions de paiement, remboursements" --> stripe
    stripe -- "webhooks signés" --> sys
    sys -- "courriels transactionnels" --> mail
    sys -- "vecteurs, réponses" --> llm
```

## 2.2 C4 niveau 2 — Conteneurs

```mermaid
flowchart LR
    subgraph Clients
        web["Application web<br/>React 18 + Vite<br/>(Vercel)"]
        mob["Application mobile<br/>Expo SDK 58 / React Native<br/>(APK EAS)"]
        desk["Application de bureau<br/>C# .NET 8 WPF, MVVM<br/>(GitHub Releases)"]
    end
    api["API REST /api/v1<br/>FastAPI, Python 3.12<br/>SQLAlchemy 2, Alembic<br/>(Render, Docker)"]
    db[("PostgreSQL 16<br/>+ pgvector<br/>(Neon)")]
    jobs["Tâches planifiées<br/>(boucle asyncio dans l'API<br/>ou cron de l'hébergeur)"]
    web -- "JSON/HTTPS (même origine via réécriture)" --> api
    mob -- "JSON/HTTPS, X-Client-Type: mobile" --> api
    desk -- "JSON/HTTPS, X-Client-Type: desktop" --> api
    api -- "SQL (psycopg 3), transactions, FOR UPDATE" --> db
    jobs --> db
    api --> stripe[[Stripe]]
    api --> llm[[OpenAI]]
    api --> mail[[SMTP]]
```

**Principes** (section 4) : un serveur, trois clients ; aucun client ne touche la base ; toutes les règles d'affaires
et décisions d'autorisation sont dans l'API ; les clients ne sont jamais considérés comme fiables.

## 2.3 Architecture de l'API (couches)

| Couche | Dossier | Rôle | Règle |
|---|---|---|---|
| Routeurs | `api/app/routers` | HTTP, validation Pydantic, dépendances d'accès | aucune règle d'affaires |
| Dépendances | `api/app/core/deps.py` | utilisateur courant, rôle, MFA, magasin | refus par défaut |
| Services | `api/app/services` | règles d'affaires, transactions, verrous | testés directement |
| Modèles | `api/app/models` | tables, contraintes CHECK/UNIQUE | la base protège l'intégrité |
| Migrations | `api/alembic` | schéma versionné, reproductible | jamais de `create_all` en production |

## 2.4 Pile technologique

| Besoin | Choix | Pourquoi |
|---|---|---|
| API | FastAPI 0.165, Pydantic 2 | Exigé ; OpenAPI automatique ; validation typée |
| ORM / migrations | SQLAlchemy 2.1 (mode synchrone) + Alembic | Exigé ; requêtes paramétrées ; voir ADR-0002 |
| Base de données | PostgreSQL 16 + pgvector, citext, unaccent, btree | Transactions, verrous de ligne, plein texte FR/EN, vecteurs dans la même base |
| Authentification | JWT 15 min + jeton de rafraîchissement opaque (rotation) ; Argon2id ; TOTP (pyotp) ; secrets MFA chiffrés (Fernet) | ADR-0004 |
| Web | React 18, Vite 8, React Router 7, TanStack Query 5, i18next | Exigé ; état serveur mis en cache ; i18n |
| Mobile | Expo SDK 58 (React Native 0.88), expo-router, SecureStore | ADR-0001 |
| Bureau | .NET 8 WPF, MVVM (CommunityToolkit.Mvvm), ZXing.Net, OpenCvSharp | Recommandé ; logique testable sans fenêtre |
| Paiements | Stripe Checkout (test) + webhooks signés | Aucune donnée de carte chez nous |
| RAG | pgvector (HNSW, cosinus) + plein texte PostgreSQL ; OpenAI `text-embedding-3-small` + `gpt-4o-mini` | ADR-0003 |
| Tests | pytest + httpx, Vitest + RTL, xUnit, Jest (jest-expo), Locust | Unitaire, intégration, concurrence, charge |
| Sécurité | ruff (règles S), Bandit, pip-audit, npm audit, CodeQL, Dependabot, détection de secrets, OWASP ZAP | ENF-01, ENF-11 |

## 2.5 Décisions d'architecture (ADR)

| ADR | Décision |
|---|---|
| [0001](adr/0001-cadre-mobile-expo.md) | Mobile en React Native / Expo plutôt que .NET MAUI |
| [0002](adr/0002-sqlalchemy-synchrone-et-monodepot.md) | SQLAlchemy synchrone + monodépôt |
| [0003](adr/0003-verrouillage-pessimiste.md) | Verrouillage pessimiste (`FOR UPDATE`) pour les stocks |
| [0004](adr/0004-stockage-des-jetons.md) | Stockage des jetons par client (témoin httpOnly / SecureStore / mémoire) |
| [0005](adr/0005-hebergement-et-proxy-vercel.md) | Hébergement Vercel + Render + Neon, réécriture `/api` |
| [0006](adr/0006-rag-pgvector-et-garde-fous.md) | RAG dans PostgreSQL (pgvector) avec garde-fous déterministes |

## 2.6 Pourquoi la base de connaissances ne contient aucun renseignement personnel

Exigence de la section 7 : l'agent répond **uniquement** à partir de documents de politique et de guides approuvés
(`rag/sources`, `approved: true`). Raisons : (1) un modèle de langage peut répéter n'importe quel passage récupéré —
si un renseignement personnel était indexé, n'importe quel visiteur pourrait le faire ressortir par une question bien
choisie ; (2) le contenu écrit par des utilisateurs (avis) peut contenir des instructions malveillantes (injection
d'invite, défi A-D5) ; (3) la Loi 25 impose la collecte minimale et la limitation des finalités. Les prix et stocks,
qui changent, viennent de l'API en temps réel (outil `get_availability`) et ne sont jamais tirés des documents.
