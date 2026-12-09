# ADR-0006 — RAG dans PostgreSQL (pgvector) avec garde-fous déterministes

- **Statut** : accepté
- **Contexte** : agent « Conseiller Laurentien » ; qualité mesurée, citations, refus, résistance à l'injection d'invite.
- **Décision** :
  - Fragments et vecteurs dans `document_chunks` (pgvector, index HNSW cosinus) **dans la même base** ; recherche
    **hybride** (65 % cosinus + 35 % plein texte) ; filtre de langue avec repli.
  - Ingestion **sans cadre** (pas de LangChain) : chaque étape est du code lisible (`services/rag.py`).
  - Garde-fous **déterministes avant** le modèle (injection, hors sujet, danger) et **après** (citations obligatoires,
    couverture des termes ≥ 40 % sinon « je ne sais pas »). Le texte récupéré est placé entre balises `<document>`.
  - Prix et stocks : outil `get_availability` (API temps réel), jamais les documents.
  - Repli local sans clé (embeddings par hachage + générateur extractif) pour les tests, la CI et une démo hors ligne.
- **Raisons** : une seule base à sauvegarder ; transactions et sauvegardes communes ; garde-fous testables
  automatiquement (pas de dépendance au comportement du modèle) ; coût maîtrisé.
- **Conséquences** : la qualité finale dépend du modèle fourni (clé du cours). L'évaluation doit être relancée avec la
  vraie clé avant L3 (`python rag/evaluate.py`). Sans pgvector (poste de dev), la migration crée un tableau
  `double precision[]` et la similarité est calculée en Python (petit corpus seulement).
