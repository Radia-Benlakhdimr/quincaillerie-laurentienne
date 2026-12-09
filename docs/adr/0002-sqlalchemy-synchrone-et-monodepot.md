# ADR-0002 — SQLAlchemy en mode synchrone et monodépôt

- **Statut** : accepté
- **Contexte** : FastAPI est asynchrone, mais le cœur du projet est transactionnel (verrous de ligne, transactions
  courtes) et l'équipe doit expliquer chaque ligne à l'entrevue.
- **Décision** : routes `def` (exécutées par FastAPI dans un pool de fils) avec SQLAlchemy 2 **synchrone** et psycopg 3.
  Une seule exception : le webhook Stripe est `async` pour lire le corps brut (signature), puis ouvre une session
  synchrone. Monodépôt : `/api`, `/web`, `/mobile`, `/desktop`, `/rag`, `/docs`, `/.github`.
- **Raisons** : modèle mental simple (une requête = une transaction) ; tests de concurrence directs avec des fils ;
  pas de mélange async/sync source de bogues. Le monodépôt garde contrat d'API, clients et documentation synchronisés
  dans une même PR.
- **Conséquences** : le pool de connexions (10 + 40) borne la concurrence ; suffisant pour la charge visée
  (ENF-07, voir rapport de tests). CI par dossier avec filtres `paths`.
