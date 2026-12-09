# Plan d'intégration dans GitHub

Le code entre dans le dépôt en **6 étapes, dans l'ordre**, sur 3 jours. Chaque étape (sauf la première, poussée
directement sur `main`) passe par une PR, attend que la CI soit verte, puis est fusionnée (*merge commit*).

| Jour | Étape | Branche | Contenu | CI |
|---|---|---|---|---|
| 1 | 1 | `main` | Fichiers racine, gabarits GitHub, docs L1 (exigences, architecture, UML, menaces, ADR), gestion de projet | — |
| 1 | 2 | `feat/api-et-rag` | API FastAPI, migrations, tests, base de connaissances RAG | `api-ci` |
| 2 | 3 | `feat/web` | Client web (public + admin) | `web-ci` |
| 2 | 4 | `feat/bureau-wpf` | Application de bureau C# + tests | `desktop-ci` |
| 3 | 5 | `feat/mobile` | Application Expo | `mobile-ci` |
| 3 | 6 | `docs/l2-l3-securite` | Rapports L2-L3, OWASP, Loi 25, exploitation, guide utilisateur, CodeQL, Dependabot | `security` |

Après l'étape 6 : étiquette `v1.0.0` → `desktop-ci` publie l'installateur de bureau dans GitHub Releases.

Les branches sont empilées : chaque étape contient les précédentes, et la PR n'affiche que sa nouvelle partie
une fois la précédente fusionnée.

## Avant de fusionner chaque PR

- [ ] CI verte.
- [ ] Description de la PR remplie (gabarit) et issues liées (`Closes #…`).
- [ ] Je sais expliquer chaque fichier de l'étape.
- [ ] Tableau GitHub Projects à jour.
