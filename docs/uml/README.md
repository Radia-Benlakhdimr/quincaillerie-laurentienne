# Modélisation UML — Quincaillerie Laurentienne (Projet A)

Cette modélisation suit la démarche de Pascal Roques (*UML 2 — Modéliser une application web*, Eyrolles) et les
notations de *UML 2 par la pratique* (Roques) et de *Modélisation objet avec UML* (Muller), fournis comme références :

| Étape (Roques) | Diagramme | Fichier | Lien avec le cahier des charges |
|---|---|---|---|
| 1. Spécification des exigences | Diagramme de cas d'utilisation + descriptions textuelles | [01-cas-utilisation.md](01-cas-utilisation.md) | A.3 Acteurs, A.4 Exigences, récits utilisateurs |
| 2. Spécification détaillée | Diagrammes de séquence système (DSS) + opérations système | [02-sequences-systeme.md](02-sequences-systeme.md) | A-ORD, A-PCK, section 7 (RAG) |
| 3. Analyse (statique) | Diagramme de classes du domaine + classes participantes (dialogue / contrôle / entité) | [03-classes.md](03-classes.md) | A.6 Modèle de données |
| 4. Analyse (dynamique) | Diagrammes d'états (Commande, jeton de cueillette, demande d'ajustement) | [04-etats.md](04-etats.md) | A-ORD-07, RA-A-06, A-INV-03 |
| 5. Activités | Diagrammes d'activité (paiement, webhook, ingestion RAG) | [05-activites.md](05-activites.md) | A-ORD-04/05/06, section 7.1 |
| 6. Navigation | Diagrammes de navigation (web client, bureau) | [06-navigation.md](06-navigation.md) | A.8 Applications clientes |
| 7. Conception | Diagrammes d'interaction de conception + classes de conception (API et MVVM) | [07-conception.md](07-conception.md) | A.10 Défis A-D1, A-D3, A-D4 |
| 8. Architecture | Diagrammes de composants et de déploiement | [08-composants-deploiement.md](08-composants-deploiement.md) | Section 4, 6.3 |

## Format des diagrammes

- **Mermaid** (dans les fichiers `.md`) : rendu automatique sur GitHub, versionné avec le code.
- **PlantUML** (dossier [`puml/`](puml/)) : notation UML standard (bonshommes d'acteurs, ellipses de cas d'utilisation,
  stéréotypes). Rendu : extension « PlantUML » de VS Code ou https://www.plantuml.com/plantuml.

Les diagrammes décrivent le système **tel qu'il est implémenté** : les noms de classes, d'états et de routes
correspondent au code (`api/app/...`, `desktop/src/...`). Toute modification du code doit être reflétée ici
(Définition de « terminé », section 11).
