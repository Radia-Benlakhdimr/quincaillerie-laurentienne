# À faire par l'équipe avant la remise

Ce qui ne peut pas être fait sans vos comptes, vos clés ou vos personnes. Cochez au fur et à mesure.

## 1. Dépôt GitHub (jour 1)
- [ ] Créer le dépôt de l'équipe, pousser ce code sur `main`, protéger `main` (PR + 1 revue + CI verte).
- [ ] Remplacer `@membre-N` dans `.github/CODEOWNERS` et « Membre N » dans `README.md`, `docs/project/plan-sprints.md`.
- [ ] Activer : Dependabot, analyse de secrets, CodeQL (Settings → Code security).
- [ ] Créer le tableau GitHub Projects ; lancer `./scripts/create-issues.sh` (une issue par récit).
- [ ] Intégrer le code en 6 PR dans l'ordre : `docs/project/plan-integration.md` (fichier `ql-integration.bundle`).
- [ ] Étiquettes de version : `v0.1.0` (L1), `v0.2.0` (L2), `v1.0.0` (L3).

## 2. Comptes et clés (jamais dans le dépôt)
- [ ] Neon (base), Render (API), Vercel (web), Stripe **mode test**, Expo (EAS).
- [ ] Clé OpenAI fournie par le responsable du projet → variable `OPENAI_API_KEY` sur Render seulement.
- [ ] Suivre `docs/ops/guide-exploitation.md` §3 ; remplacer `REMPLACER-PAR-URL-API` dans `web/vercel.json`.
- [ ] Remplir les URL dans `README.md`.
- [ ] Envoyer `seed-credentials.local.txt` **en privé** au responsable du projet.

## 3. Vérifications qui demandent l'environnement réel
- [ ] Bureau : premier build sous Windows (`dotnet build`) et test de la webcam + imprimante.
- [ ] Mobile : APK EAS installé sur un vrai téléphone ; notification « Commande prête » reçue.
- [ ] Scan OWASP ZAP sur le web et l'API en ligne (avant/après) → joindre les rapports dans `docs/security/`.
- [ ] Évaluation RAG avec la vraie clé : `cd api && python ../rag/evaluate.py`, puis noter à la main
      `grading-*.csv` (2ᵉ évaluateur sur 25 % des questions) et mettre à jour `docs/06-evaluation-rag.md`.
- [ ] Rendre les diagrammes `docs/uml/puml/*.puml` (PlantUML ou extension VS Code) si l'enseignant veut des images.

## 4. Gestion de projet (chaque semaine)
- [ ] Rapport de sprint `docs/sprints/sprint-0N.md` (vélocité, rétrospective).
- [ ] Compte rendu de la rencontre dans `docs/meetings/`.
- [ ] Heures dans `docs/project/feuille-de-temps.csv`.
- [ ] Registre des risques mis à jour.

## 5. L3
- [ ] Captures d'écran dans `docs/user-guide/img/` (repères `[CAPTURE: …]` du guide).
- [ ] Vidéo de 3 à 5 min (script : guide utilisateur §6) → lien dans `README.md`.
- [ ] Réflexion individuelle de chacun (`docs/project/modele-reflexion-individuelle.md`), avec liens vers ses PR.
- [ ] Chacun relit et sait expliquer son code (entrevue technique individuelle).
- [ ] Après l'évaluation : supprimer les services et révoquer les clés (guide d'exploitation §9).

## Points du cahier à confirmer avec l'enseignant
- Dates des livrables : la page de garde dit L1 semaine 2 / L2 semaine 4 / L3 semaine 5 ; la section 9 et
  l'échéancier disent semaines 3, 6 et 8. Le plan suit 3 / 6 / 8.
- Taille d'équipe : page de garde « 4 à 5 », section 3.1 « 3 à 4 » (votre équipe de 4 respecte les deux).
- Les 3 exigences « Could » non retenues (connexion Google, transferts entre magasins, import CSV) : accord du client.
