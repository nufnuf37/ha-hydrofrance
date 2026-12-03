# Instructions de développement HydroFrance

Lire docs/PRODUCT_VISION.md, docs/ARCHITECTURE.md, docs/DATA_SOURCES.md et docs/ROADMAP.md avant toute implémentation.

- Travailler par issue, petits changements vérifiables et tests associés. Code Python et identifiants en anglais ; tickets en français ; traductions FR/EN.
- Ne pas supposer qu’un endpoint ou champ existe : vérifier la documentation et capturer un exemple réel anonymisé.
- Utiliser les API publiques HA, async I/O, modèles typés, IDs stables ; aucun SQL Recorder direct.
- Ne pas convertir les valeurs absentes ou censurées en zéro ; distinguer date de mesure, date de collecte, fraîcheur et disponibilité.
- Protéger les données personnelles, ne pas introduire de secrets, télémétrie, coordonnées de domicile ou dépendance à une infrastructure personnelle.
- Aucune mise en production, publication publique, changement de visibilité ou release externe sans accord explicite.
- Documenter les hypothèses, limites, tests non exécutés et décisions d’architecture. Ruff, tests et contrôle de types selon la configuration validée du dépôt.

## Reprise et continuité

- Lire également docs/PROJECT_STATUS.md et docs/HANDOVER.md au début de chaque session ; vérifier l'état réel du dépôt, des issues, des PR et de la CI avant d'agir.
- Effectuer directement les recherches, modifications et tests accessibles. Travailler sur des branches et PR courtes ; l'utilisateur autorise les fusions progressives après revue et tests satisfaisants, de préférence par squash merge avec SHA attendu. Ne pas contourner les protections de branche. Cette autorisation n'inclut ni publication externe, ni release, ni déploiement sur la production.
- Préserver les IDs d'entités et l'historique lors des mises à jour. Distinguer tests simulés, qualification API réelle et recette HA DEV ; documenter les preuves et limites, sans déclarer des tests non exécutés comme réussis.
- Actualiser docs/PROJECT_STATUS.md à chaque jalon significatif et docs/HANDOVER.md quand la procédure de reprise évolue. Ne pas enregistrer d'adresses LAN, coordonnées personnelles ou secrets dans ces documents.
