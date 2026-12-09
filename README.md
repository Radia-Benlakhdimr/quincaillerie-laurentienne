# Quincaillerie Laurentienne — achat en ligne et cueillette en magasin

Plateforme omnicanale pour une chaîne fictive de trois quincailleries (Projet A, cours RCW, Institut Teccart).
Le client cherche un produit en français ou en anglais, voit la disponibilité réelle par magasin, paie en ligne
(Stripe, mode test) et récupère sa commande avec un code QR signé à usage unique. Le personnel prépare et remet
les commandes et gère les stocks dans une application de bureau Windows. L'administrateur pilote les produits, les
promotions, les utilisateurs et l'audit dans un tableau de bord web. Un assistant IA (RAG) répond aux questions
avec citations et refuse de répondre hors de sa base de connaissances.

| | Lien |
|---|---|
| Site web | `https://<à-remplir>.vercel.app` |
| API + documentation OpenAPI | `https://<à-remplir>.onrender.com/docs` |
| Application de bureau | GitHub Releases → `QuincaillerieLaurentienne-Desktop-win-x64.zip` |
| Application mobile | lien APK EAS : `<à-remplir>` |
| Vidéo de démonstration | `<à-remplir>` |

Comptes de démonstration : transmis **en privé** au responsable du projet (jamais dans ce dépôt).

> Étapes restantes pour l’équipe (comptes, clés, vidéo, captures) : [A-FAIRE-AVANT-REMISE.md](A-FAIRE-AVANT-REMISE.md).

---

## Architecture

```mermaid
flowchart LR
  subgraph Clients
    W[Web React<br/>Vercel]
    M[Mobile Expo<br/>Android / iOS]
    D[Bureau WPF .NET 8<br/>Windows]
  end
  W -- "/api (même origine, témoin httpOnly)" --> A
  M -- "HTTPS + JWT" --> A
  D -- "HTTPS + JWT + MFA" --> A
  A[API FastAPI<br/>Render] --> P[(PostgreSQL 16<br/>+ pgvector · Neon)]
  A -- "Checkout + webhook signé" --> S[Stripe test]
  A -- "embeddings + génération" --> L[OpenAI / Azure OpenAI]
  A -- SMTP --> E[Courriel]
```

Détails : [docs/02-architecture.md](docs/02-architecture.md) (C4), [ADR](docs/adr/), [UML](docs/uml/README.md).

| Couche | Technologies |
|---|---|
| API | Python 3.12, FastAPI, SQLAlchemy 2, Alembic, PostgreSQL 16 (citext, unaccent, plein texte FR/EN, pgvector), Argon2id, JWT + jeton de rafraîchissement rotatif, TOTP, Stripe, slowapi |
| Web | React 18, Vite, React Router 7, TanStack Query 5, i18next (FR/EN), Recharts |
| Mobile | Expo SDK 58 (React Native), expo-router, SecureStore, notifications push, QR |
| Bureau | C# .NET 8 WPF, MVVM (CommunityToolkit.Mvvm), ZXing.Net + OpenCvSharp (webcam), impression du bon de cueillette |
| IA | RAG hybride (cosinus 0,65 + plein texte 0,35), garde-fous (injection, hors sujet, danger, seuil de couverture), outil de disponibilité en direct |
| DevOps | GitHub Actions (CI par composante, CodeQL, gitleaks, Dependabot), Vercel, Render (Docker), Neon |

---

## Structure du dépôt

```
api/        FastAPI : app/ (routeurs, services, modèles), alembic/, scripts/ (amorçage, démo concurrence, charge), tests/
rag/        sources/ (42 documents approuvés), ingest.py, evaluate.py, eval/ (40 questions, résultats v1/v2)
web/        client web React (public + /admin)
mobile/     client Expo
desktop/    solution .NET : QL.Desktop (WPF), QL.Desktop.Core (logique testable), tests/
docs/       exigences, architecture, UML, menaces, sécurité, Loi 25, exploitation, guides, gestion de projet
.github/    CI/CD, gabarits de PR et d'issues, Dependabot, CODEOWNERS
```

---

## Installation locale

**Prérequis :** Docker, Python 3.12, Node 22, .NET 8 SDK (Windows pour le bureau), application Expo Go (mobile).

```bash
# 1. Base de données (PostgreSQL 16 + pgvector)
docker compose up -d db

# 2. API
cd api
python -m venv .venv && source .venv/bin/activate        # Windows : .venv\Scripts\activate
pip install -r requirements-dev.txt
cp .env.example .env                                     # remplir JWT_SECRET, PICKUP_SECRET, FERNET_KEY
alembic upgrade head
python -m scripts.seed                                   # comptes → seed-credentials.local.txt (ignoré par git)
python ../rag/ingest.py                                  # base de connaissances de l'assistant
uvicorn app.main:app --reload                            # http://localhost:8000/docs

# 3. Web (autre terminal)
cd web && npm ci && npm run dev                          # http://localhost:5173

# 4. Mobile
cd mobile && npm ci && npx expo start                    # modifier expo.extra.apiUrl dans app.json (IP du poste)

# 5. Bureau (Windows)
cd desktop && dotnet run --project src/QL.Desktop        # URL de l'API : appsettings.json ou variable QL_API_URL
```

Sans clé Stripe, le paiement est **simulé** (développement seulement, désactivé en production).
Sans clé OpenAI, l'assistant utilise un générateur extractif local (mêmes garde-fous et citations).
Toutes les variables : [`api/.env.example`](api/.env.example) et [guide d'exploitation §2](docs/ops/guide-exploitation.md#2-variables-denvironnement-api).

---

## Tests

| Suite | Commande | Résultat actuel |
|---|---|---|
| API (unitaires + intégration, PostgreSQL réel) | `cd api && pytest --cov=app` | 186 tests, couverture 90 % |
| Lint / sécurité API | `ruff check .` · `bandit -r app -ll` · `pip-audit -r requirements.txt` | aucun problème |
| Web | `cd web && npm run lint && npm test` | 13 tests |
| Mobile | `cd mobile && npm run typecheck && npm test` | 5 tests |
| Bureau (logique MVVM) | `cd desktop && dotnet test` | 24 tests |
| Concurrence (défi A-D1) | `cd api && python -m scripts.concurrency_demo --api http://localhost:8000 --buyers 50` | exactement 5 ventes, 45 refus 409 |
| Charge (ENF-07) | `cd api && locust -f scripts/locustfile.py --host http://localhost:8000 --users 50 --spawn-rate 10 --run-time 1m --headless` | médiane 65 ms, p95 148 ms, 0 erreur |
| Évaluation RAG | `cd api && python ../rag/evaluate.py` | voir [06-evaluation-rag.md](docs/06-evaluation-rag.md) |

Rapport complet : [docs/05-rapport-tests.md](docs/05-rapport-tests.md).

---

## Déploiement

- **Web** : Vercel (dossier `web`), redéploiement automatique sur `main` ; `/api/*` relayé vers l'API (même origine).
- **API** : Render (Docker), migrations appliquées au démarrage ; `/health` pour la surveillance.
- **Base** : Neon PostgreSQL 16 + `vector`.
- **Bureau** : étiquette `v*` → `desktop-ci` publie le `.zip` dans GitHub Releases.
- **Mobile** : `npx eas build -p android --profile preview` (APK).
- **Versions** : `v0.1.0` (L1), `v0.2.0` (L2), `v1.0.0` (L3).

Pas à pas, sauvegarde/restauration, rotation des clés, redéploiement : [docs/ops/guide-exploitation.md](docs/ops/guide-exploitation.md).

---

## Équipe et rôles

| Membre | Rôles (L1 / L2 / L3) | Composantes principales |
|---|---|---|
| Membre 1 | | API + bureau C# |
| Membre 2 | | API + … |
| Membre 3 | | API + … |
| Membre 4 | | API + … |

Rotation prévue : [docs/project/plan-sprints.md](docs/project/plan-sprints.md).

---

## Documentation

Index complet : **[docs/README.md](docs/README.md)** (exigences, UML, menaces, défis, tests, RAG, OWASP, Loi 25,
exploitation, guide utilisateur, sprints, risques).

## Limites connues

- Non retenus (Could) : connexion Google, transferts entre magasins, import CSV du catalogue.
- Offres gratuites : premier appel lent après inactivité (démarrage à froid de Render, ≈ 30 s).
- Courriels : sans SMTP configuré, ils restent dans une boîte d'envoi en mémoire (démonstration).
- Paiements en mode test Stripe uniquement. Données entièrement fictives.

## Licence

[MIT](LICENSE) — projet scolaire, données fictives.
