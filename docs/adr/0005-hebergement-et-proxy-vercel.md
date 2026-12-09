# ADR-0005 — Hébergement et réécriture /api par Vercel

- **Statut** : accepté
- **Contexte** : offres gratuites seulement (6.3) ; web et API sur des domaines différents rendraient le témoin de
  session « intersite » (SameSite=None + CORS avec identifiants).
- **Décision** : web sur **Vercel** avec réécriture `/api/*` et `/media/*` vers l'API sur **Render** (Docker) ;
  PostgreSQL géré sur **Neon** (pgvector disponible). Le navigateur ne voit qu'une origine.
- **Raisons** : témoin `SameSite=Strict` possible ; CORS limité aux clients natifs et au développement ; HTTPS fourni
  par les hébergeurs ; déploiement automatique à chaque fusion dans `main`.
- **Conséquences** : démarrages à froid de l'offre gratuite Render (~30 s après inactivité) — documentés et un appel
  `/health` est fait avant la démonstration. Les clients mobile et bureau appellent directement l'URL Render.
