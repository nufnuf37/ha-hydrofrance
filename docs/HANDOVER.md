# Reprise du développement HydroFrance

Dernière mise à jour : 3 décembre 2026. Pour tout agent IA ou développeur reprenant le projet.

## Démarrage
1. Lire AGENTS.md puis docs/PROJECT_STATUS.md, docs/ROADMAP.md, docs/BACKLOG.md, docs/ARCHITECTURE.md, docs/DATA_MODEL.md, docs/CONFIG_FLOW.md et docs/API_CONTRACTS.md. Lire les ADR et documents de module pertinents.
2. Vérifier le dépôt réel nufnuf37/ha-hydrofrance, branche main, visibilité privée. Vérifier les PR ouvertes, leur head SHA, diff, tests et issues associées. Ne pas supposer que cet instantané est à jour.
3. Reprendre le chantier prioritaire : PR #106, branche dev/station-discovery-fix. Dernière CI connue verte pour 5fbf0de3ea33a1d01fe81aa412fdf5ababb69efc. Revoir notamment préqualification bornée, timeout, résultats partiels, limites API, cohérence des labels et conservation des identités. Vérifier sur HA DEV une recherche avec résultats et une sans mesure récente, puis redémarrer en conservant l'entrée existante et vérifier les IDs et l'historique Recorder. Une réponse HTTP de la page d'accueil confirme uniquement la joignabilité. Si changement de head, revérifier la CI. Ne pas déclarer la recette terminée avant preuve.
4. Continuer par petites PR sur les modes de localisation et les métadonnées, puis options et tendances. Ne pas recommencer les fondations déjà fusionnées.

## Méthode de collaboration
L'utilisateur souhaite que l'agent effectue lui-même les recherches, modifications GitHub et tests accessibles, plutôt que de transmettre du code à intégrer manuellement. Il a autorisé les fusions progressives des PR suffisamment relues et validées ; utiliser squash merge avec head SHA attendu lorsque possible, sans contourner les protections. Les modifications significatives doivent être testées et documentées. En cas de CI rouge, examiner les logs, corriger, relancer et vérifier. Ne jamais inventer un résultat ni promettre une action en arrière-plan.
La visibilité privée, l'absence de release externe et la séparation de la production restent impératives. Ne pas fusionner une fonctionnalité présentée comme stable si ses critères sont incomplets ; une brique partielle explicitement documentée peut être fusionnée si ses tests et sa revue sont satisfaisants. Ne fermer les issues que sur critères remplis.

## Validation
- Hors ligne : python -m unittest discover -s tests -v ; python -m compileall -q custom_components.
- HA natif : Python 3.14, environnement virtuel dédié, python -m pip install -r requirements-test-ha.txt ; python -m pip check ; python -m pytest -v tests/ha.
- CI : .github/workflows/scaffold.yml et ha-tests.yml ; laboratoire API séparé. Les réponses API vides, erreurs et timeouts sont des résultats de qualification, même si le workflow est vert.
- Données réelles : consulter docs/api/PIEZOMETRY_EVIDENCE.md et les runs dans PROJECT_STATUS.md. Utiliser uniquement des coordonnées de référence publiques et des identifiants publics, jamais les coordonnées du domicile dans les fixtures/logs.
- Recette HA DEV : conserver BSS003FVEA et les cinq entités ; vérifier mise à jour, redémarrage, IDs stables, Recorder, états en cas de panne, récupération, nouvelle configuration sans stations inactives. Demander des logs expurgés si nécessaire. L'agent distant ne peut pas accéder au LAN utilisateur. Pas de token HA nécessaire pour ces tests.

## Contrats de sécurité et de données
Voir AGENTS.md. L'intégration utilise la session HA partagée, async I/O, HTTPS vérifié, limites de réponse, cache borné, Retry-After. Aucune valeur fictive à zéro, aucun accès SQL Recorder direct. Distinguer profondeur de la nappe, altitude NGF, profondeur du forage, date de mesure, date de collecte et fraîcheur. Une proximité géographique n'établit pas l'origine de l'eau distribuée. Ne jamais remplacer automatiquement une station et fusionner ses séries. Les capteurs distants ne suffisent pas à établir une décision de santé ou de sécurité.

## Mise à jour des documents
Actualiser PROJECT_STATUS.md à chaque jalon, fusion importante, qualification API ou recette réelle, avec SHA/run/PR, limites et prochaine action. Actualiser HANDOVER.md lorsque la procédure de reprise change. Garder les détails techniques dans les documents spécialisés et les décisions dans les ADR. Ne pas y copier d'informations privées, secrets, adresses LAN ou coordonnées personnelles. Les issues et PR restent le journal du travail.
