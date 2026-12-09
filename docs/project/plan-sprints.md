# Plan des sprints (8 sprints d'une semaine)

> Rythme (cahier 3.3) : planification le lundi, mêlée quotidienne de 15 min (Teams ou GitHub Discussions),
> revue + rétrospective le vendredi, rencontre de 30 min avec le responsable du projet (compte rendu dans `/docs/meetings/`).
> Répartition proposée à partir du carnet (`backlog.csv`). À ajuster en planification ; le tableau GitHub Projects fait foi.

| Sprint | Orientation | Récits prévus | Points |
|---|---|---|---|
| S1 | Lancement, analyse, conception | A-AUTH-01, A-AUTH-03, A-CAT-01, A-CAT-02, A-PRV-04 | 18 |
| S2 | Fondations | A-AUTH-02, A-AUTH-04, A-CAT-03, A-CAT-04 | 16 |
| S3 | Incrément de fondation — L1 (v0.1.0) | A-ADM-01, A-ADM-02, A-AUTH-05, A-AUTH-07 | 16 |
| S4 | Cœur transactionnel + session RAG | A-INV-05, A-ORD-04, A-ORD-08, A-ORD-09, A-PCK-01 | 23 |
| S5 | Concurrence, clients, construction du RAG | A-ORD-01, A-ORD-02, A-ORD-06, A-PCK-02, A-PCK-03, RAG-01 | 23 |
| S6 | Intégration — L2 (v0.2.0) | A-INV-01, A-INV-02, A-ORD-03, A-ORD-05, A-ORD-07, A-PRV-01 | 23 |
| S7 | Renforcement sécurité et conformité | A-ADM-05, A-AUTH-06, A-CAT-06, A-INV-03, A-INV-06, A-PRV-02, RAG-02 | 25 |
| S8 | Version finale — L3 (v1.0.0) | A-ADM-03, A-ADM-04, A-CAT-05, A-INV-04, A-ORD-10, A-PCK-04, A-PRV-03 | 24 |

Non retenus (Could, hors portée) : A-AUTH-08 (Me connecter avec Google), A-INV-07 (Transférer du stock entre magasins), A-ADM-06 (Importer des produits par CSV)

## Rotation des rôles (cahier 3.1 : chacun occupe au moins deux rôles)

| Rôle | L1 (S1–S3) | L2 (S4–S6) | L3 (S7–S8) |
|---|---|---|---|
| Responsable produit / Scrum | Membre 1 | Membre 2 | Membre 3 |
| Responsable technique / architecte | Membre 2 | Membre 3 | Membre 4 |
| Responsable sécurité | Membre 3 | Membre 4 | Membre 1 |
| Responsable DevOps / qualité | Membre 4 | Membre 1 | Membre 2 |

Rappel : chaque membre écrit du code dans l'API **et** dans au moins un client.

## Définition de « terminé » (cahier 11)

- Fusionné dans `main` par une PR révisée, CI verte.
- Critères d'acceptation vérifiés ; tests automatisés pour les règles d'affaires et les autorisations.
- API documentée dans OpenAPI ; textes d'interface FR et EN.
- Impact sécurité considéré (liste de contrôle du gabarit de PR).
- Déployé en production (démonstration) et vérifié.
- Documentation mise à jour si le comportement ou l'installation a changé.
