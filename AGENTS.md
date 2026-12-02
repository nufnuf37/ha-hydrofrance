# Instructions de développement HydroFrance

Lire docs/PRODUCT_VISION.md, docs/ARCHITECTURE.md, docs/DATA_SOURCES.md et docs/ROADMAP.md avant toute implémentation.

- Travailler par issue, petits changements vérifiables et tests associés. Code Python et identifiants en anglais ; tickets en français ; traductions FR/EN.
- Ne pas supposer qu’un endpoint ou champ existe : vérifier la documentation et capturer un exemple réel anonymisé.
- Utiliser les API publiques HA, async I/O, modèles typés, IDs stables ; aucun SQL Recorder direct.
- Ne pas convertir les valeurs absentes ou censurées en zéro ; distinguer date de mesure, date de collecte, fraîcheur et disponibilité.
- Protéger les données personnelles, ne pas introduire de secrets, télémétrie, coordonnées de domicile ou dépendance à une infrastructure personnelle.
- Aucune mise en production, publication publique, changement de visibilité ou release externe sans accord explicite.
- Documenter les hypothèses, limites, tests non exécutés et décisions d’architecture. Ruff, tests et contrôle de types selon la configuration validée du dépôt.
