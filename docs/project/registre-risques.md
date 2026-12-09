# Registre des risques

> Mis à jour à chaque rétrospective (cahier 12). Probabilité / impact : Faible, Moyen, Élevé.
> Colonne « État » : Ouvert, Surveillé, Atténué, Fermé.

| # | Risque | Prob. | Impact | Atténuation appliquée dans le projet | Responsable | État |
|---|---|---|---|---|---|---|
| R1 | Portée trop large pour 8 semaines | Élevée | Élevé | MoSCoW ; Must d'abord ; 3 Could explicitement non retenus (connexion Google, transferts entre magasins, import CSV) ; gel au jour 2 de la semaine 8 | Resp. produit | Atténué |
| R2 | Contribution inégale | Moyenne | Élevé | Rotation des rôles (`plan-sprints.md`), tableau Projects visible, PR revues par un autre membre | Resp. produit | Surveillé |
| R3 | Problèmes de déploiement en fin de projet | Moyenne | Élevé | Déploiement continu dès S1 (Vercel/Render/Neon), `guide-exploitation.md`, vérification `/health` | Resp. DevOps | Atténué |
| R4 | Limites des offres gratuites (démarrage à froid, taille BD, quota LLM) | Moyenne | Moyen | Amorçage modeste (174 produits), générateur extractif de repli sans clé, démarrage à froid documenté | Resp. DevOps | Surveillé |
| R5 | Fuite de secrets sur GitHub | Moyenne | Élevé | `.gitignore` (`.env`, `seed-credentials.local.txt`), `.env.example`, analyse de secrets GitHub, rotation documentée (guide d'exploitation §5) | Resp. sécurité | Atténué |
| R6 | Configuration mobile/bureau difficile | Moyenne | Moyen | Expo Go en repli ; WPF compilé par CI Windows ; logique bureau dans une bibliothèque testable `QL.Desktop.Core` | Resp. technique | Atténué |
| R7 | Absence ou départ d'un membre | Faible | Élevé | Revues de code croisées, documentation, renégociation de portée | Resp. produit | Ouvert |
| R8 | Survente sous concurrence | Moyenne | Élevé | Verrous `SELECT … FOR UPDATE` en ordre fixe + contrainte `CHECK` ; test et script `concurrency_demo.py` | Resp. technique | Fermé |
| R9 | Hallucinations / injection d'invite dans l'assistant | Moyenne | Moyen | Seuil de couverture → « je ne sais pas », filtres d'injection, citations obligatoires, 40 questions d'évaluation | Resp. sécurité | Atténué |
| R10 | Paiement accepté mais commande expirée | Faible | Élevé | Webhook idempotent ; remboursement automatique si la réservation a expiré | Resp. technique | Fermé |
