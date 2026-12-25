# Backlog HydroFrance

Le travail est suivi dans les [jalons Gitea](https://gitea.nufnuf.net/jeremy/ha-hydrofrance/milestones) (réseau du mainteneur) :
- **J3 — Mon domicile et publication** : allègement de l’expérience (#246) et mise au propre avant l’annonce publique ;
- **Phase 6** à **Phase 9** : fonctions suivantes, à prioriser d’après les retours des utilisateurs ;
- **Vers 1.0 — Stabilisation et publication** : EPIC-15 ;
- l’étiquette `plus-tard` marque les tickets gardés ouverts sans planification (EPIC-13).

Les tickets utilisateurs arrivent sur [GitHub](https://github.com/nufnuf37/ha-hydrofrance/issues).

## Plan initial (historique)

Index des issues créées au départ. Les versions de ce tableau étaient des cibles provisoires : les versions réellement publiées (0.5.0 à 0.6.x) ont suivi les PR, pas ce découpage. Voir le [CHANGELOG](../CHANGELOG.md).

| Version | Epics | Issues techniques | Nombre |
|---|---|---|---:|
| v0.0.1 | #1, #2 | #16–#22 | 7 |
| v0.1.0 | #3, #4, #6 | #23–#29 | 7 |
| v0.2.0 | #5 | #30–#37 | 8 |
| v0.3.0 | #8 | #38–#46 | 9 |
| v0.4.0 | #7 | #47–#52 | 6 |
| v0.5.0 | #9 | #53–#60 | 8 |
| v0.6.0 | #11 | #61–#65 | 5 |
| v0.7.0 | #12 | #66–#73 | 8 |
| v0.8.0 | #10 | #74–#78 | 5 |
| v0.9.0 | #13, #14 | #79–#92 | 14 |
| v1.0.0 | #15 | #93–#98 | 6 |
| Total | 15 epics | 83 tickets techniques | 98 issues au total |

## Ordre initial recommandé
- Vérifier les contrats MVP (#19), la distribution (#93) et les conventions/licence (#18) en amont ou en parallèle du squelette (#16) et de la CI (#17).
- Construire le client et les modèles (#20, #21), puis coordinators et diagnostics (#22).
- Découverte géographique et stations (#25, #26), collecte (#27), configuration (#23, #24), entités (#28), recette (#29). Ajuster l'ordre au graphe réel des dépendances.
- Démarrer migrations (#94) et confidentialité (#95) dès les fondations ; ne pas attendre la version stable.
- Détailler les tickets au fur et à mesure des preuves API et ADR ; aucune fonctionnalité n'est considérée implémentée à la création d'une issue.

## Definition of Ready
Contrats de source vérifiés si applicables, périmètre et dépendances explicites, critères testables, données de test anonymisées, choix d'architecture validés.

## Definition of Done
Tests exécutés et résultats documentés, lint et CI selon configuration, prise en compte des erreurs et de la confidentialité, documentation et traductions pertinentes, revue avant fusion. Les limites non résolues doivent rester visibles. Une issue Epic n'est terminée que lorsque ses tickets nécessaires et sa recette sont validés.

Les liens entre issues sont des références textuelles, non des sous-issues natives. Voir [les tickets de travail](https://gitea.nufnuf.net/jeremy/ha-hydrofrance/issues) (Gitea, réseau du mainteneur ; tickets publics sur [GitHub](https://github.com/nufnuf37/ha-hydrofrance/issues)) (importés de GitHub le 18 décembre 2026, numéros conservés).
