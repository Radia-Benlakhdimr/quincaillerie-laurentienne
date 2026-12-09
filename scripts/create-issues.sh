#!/usr/bin/env bash
# Crée une issue GitHub par récit utilisateur (docs/project/backlog.json) avec les étiquettes MoSCoW.
# Prérequis : gh auth login ; exécuter à la racine du dépôt.   Usage : ./scripts/create-issues.sh
set -euo pipefail
command -v gh >/dev/null || { echo "Installez GitHub CLI (gh)"; exit 1; }
for label in Must Should Could user-story change-request security; do
  gh label create "$label" --force >/dev/null 2>&1 || true
done
python3 - <<'PY' | while IFS=$'\t' read -r title body prio; do
import json
for r in json.load(open("docs/project/backlog.json", encoding="utf-8")):
    body = f"**Récit** : {r['recit']}\\n\\n**Critères d'acceptation** : {r['criteres']}\\n\\n**Priorité** : {r['priorite']} · **Points** : {r['points']} · **Livrable** : {r['livrable']}"
    print(f"[{r['id']}] {r['titre']}\t{body}\t{r['priorite']}")
PY
  gh issue create --title "$title" --body "$(printf '%b' "$body")" --label "user-story" --label "$prio"
done
