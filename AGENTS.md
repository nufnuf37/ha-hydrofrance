# Instructions de développement HydroFrance

Ce fichier suffit pour commencer. Lire ensuite les documents utiles à la tâche, pas tous :

| Tâche | Documents |
|---|---|
| Reprise, méthode, recette DEV | docs/HANDOVER.md, puis docs/DEV_ACCEPTANCE.md pour le module touché |
| Nouvelle fonction, choix d’architecture | docs/PRODUCT_VISION.md, docs/ARCHITECTURE.md, docs/adr/ |
| Source de données, client API | docs/DATA_SOURCES.md, docs/API_CONTRACTS.md, docs/api/ |
| Parcours de configuration | docs/CONFIG_FLOW.md |
| Entités, identifiants, modèle | docs/ENTITY_CATALOG.md, docs/DATA_MODEL.md |
| Module précis | son guide : PIEZOMETRY_*, HYDROMETRY_HOME_ASSISTANT, UDI_*, DRINKING_WATER_HOME_ASSISTANT, RESTRICTIONS, VIGILANCE, NOTIFICATIONS, RAINFALL, HISTORICAL_IMPORT |
| Tests, CI | docs/TESTING_STRATEGY.md, docs/HA_TEST_ENVIRONMENT.md |
| Confidentialité, publication | docs/PRIVACY.md, CONTRIBUTING.md |

- Travailler par issue, petits changements vérifiables et tests associés. Code Python et identifiants en anglais ; tickets en français ; traductions FR/EN.
- Ne pas supposer qu’un endpoint ou champ existe : vérifier la documentation et capturer un exemple réel anonymisé.
- Utiliser les API publiques HA, async I/O, modèles typés, IDs stables ; aucun SQL Recorder direct.
- Ne pas convertir les valeurs absentes ou censurées en zéro ; distinguer date de mesure, date de collecte, fraîcheur et disponibilité.
- Protéger les données personnelles, ne pas introduire de secrets, télémétrie, coordonnées de domicile ou dépendance à une infrastructure personnelle.
- Le dépôt est public (miroir GitHub). Aucune fusion, tag, release, mise en production ni changement de réglage du dépôt sans accord explicite du mainteneur.
- Documenter les hypothèses, limites, tests non exécutés et décisions d’architecture. Ruff, tests et contrôle de types selon la configuration validée du dépôt.

## Reprise et continuité

- Au début de chaque session, vérifier l'état réel sur Gitea (jalon en cours, tickets, PR, CI) avant d'agir. Sans accès à Gitea (contributeur externe), partir de `main` et des tickets du miroir GitHub, et le signaler dans la PR. docs/PROJECT_STATUS.md est une archive figée au 18/12/2026 : ne pas s'y fier pour l'état courant.
- Effectuer directement les recherches, modifications et tests accessibles. Travailler sur des branches et PR courtes. Une PR qui change l'intégration contient code, tests, doc et entrée du CHANGELOG, et prend sa propre version (`manifest.json`, `CHANGELOG.md`, `tests/test_scaffold.py`, `tests/ha/test_runtime.py`) ; une PR de documentation seule ne change pas de version. Fusionner avec le head SHA attendu, après CI verte et accord du mainteneur. Ne pas fusionner une fonctionnalité présentée comme stable si ses critères sont incomplets ; une brique partielle explicitement documentée peut l'être. Ne pas contourner les protections de branche. Ne jamais fusionner ni pousser sur GitHub, qui est un miroir de Gitea.
- Préserver les IDs d'entités et l'historique lors des mises à jour. Distinguer tests simulés, qualification API réelle et recette HA DEV ; documenter les preuves et limites, sans déclarer des tests non exécutés comme réussis.
- L'état du projet se suit dans les jalons et les tickets Gitea (preuves en commentaire), pas dans un document. Actualiser docs/HANDOVER.md quand la procédure de reprise évolue. Ne jamais écrire d'adresses LAN, coordonnées personnelles ou secrets dans le dépôt.
