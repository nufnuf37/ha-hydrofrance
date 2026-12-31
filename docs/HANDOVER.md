# Reprise du développement HydroFrance

Pour tout agent IA ou développeur qui reprend le projet. Ce document décrit la procédure, pas l’état : l’état courant est dans les [jalons](https://gitea.nufnuf.net/jeremy/ha-hydrofrance/milestones) et les [tickets](https://gitea.nufnuf.net/jeremy/ha-hydrofrance/issues) Gitea.

## Démarrage
1. Lire [AGENTS.md](../AGENTS.md), puis les documents qu’il indique pour la tâche.
2. Vérifier l’état réel sur Gitea, `jeremy/ha-hydrofrance`, branche `main` : PR ouvertes (head SHA, diff, CI), tickets du jalon en cours, derniers runs. Ne pas se fier à un instantané écrit.
3. Le ticket porte le périmètre et les critères d’acceptation. Une PR référence son ticket.

## Dépôts
- **Gitea** (réseau du mainteneur, inaccessible de l’extérieur) : source, CI, tickets de travail, jalons. Sans accès, partir du miroir GitHub.
- **GitHub** `nufnuf37/ha-hydrofrance` : miroir public poussé par Gitea, sans CI. Ses tickets servent aux utilisateurs. Ne jamais y fusionner ni pousser : la synchronisation suivante l’écrase. Une PR GitHub se reprend sur Gitea (voir [CONTRIBUTING.md](../CONTRIBUTING.md)).

## Méthode
- Contenu d’une PR, version, conditions de fusion : voir [AGENTS.md](../AGENTS.md#reprise-et-continuité).
- L’agent fait lui-même les recherches, modifications et tests accessibles. En cas de CI rouge : lire les journaux, corriger, relancer, vérifier.
- Fusion, tag, release, installation en production : accord explicite du mainteneur à chaque fois.
- Une version se crée avec le workflow manuel `Release`, en simulation d’abord : voir [PRIVATE_DISTRIBUTION.md](PRIVATE_DISTRIBUTION.md#créer-une-version). Ne pas créer de tag à la main. La release GitHub, que le miroir ne copie pas, se crée ensuite avec le workflow manuel `GitHub release`.
- Ne fermer un ticket que sur critères remplis, preuve jointe. Ne jamais inventer un résultat.

## Validation
- Hors ligne : `python -m unittest discover -s tests -v` ; `python -m compileall -q custom_components`.
- HA natif : Python 3.14, environnement virtuel dédié, `python -m pip install -r requirements-test-ha.txt` ; `python -m pip check` ; `python -m pytest -v tests/ha`. Détails : [HA_TEST_ENVIRONMENT.md](HA_TEST_ENVIRONMENT.md).
- CI Gitea Actions (`.gitea/workflows` : scaffold, ha-tests, validate/hassfest), runner dédié `ha-dev` ; jamais `ubuntu-latest`. Scaffold et tests HA natifs couvrent les PR vers `main` et les push sur `main` et `dev/**`. Sur un commit de fusion, chercher les runs `push` du SHA complet. Une réponse API vide, une erreur ou un timeout sont des résultats de qualification, même si le workflow est vert.

## Recette HA DEV
Nécessaire quand une entité ou un flux change.
1. Avant : relever les entrées, les identifiants d’entités, les appareils et les premiers points Recorder des entrées existantes.
2. N’utiliser que des communes, stations et identifiants publics ou pseudonymisés ([PRIVACY.md](PRIVACY.md)), jamais le domicile ni des coordonnées personnelles. Annuler les formulaires d’essai.
3. Redémarrer uniquement le conteneur DEV, comparer les relevés, télécharger le diagnostic et vérifier qu’il ne contient ni coordonnée ni identifiant privé.
4. Remettre DEV dans son état d’avant (mêmes entrées et options, mêmes identifiants, mêmes premiers points Recorder) et consigner la preuve sur le ticket : version, commit, identifiants vérifiés, limites.

Distinguer tests simulés, qualification API réelle et recette DEV. Procédures par module : [DEV_ACCEPTANCE.md](DEV_ACCEPTANCE.md).

## Contrats de sécurité et de données
Voir AGENTS.md. L'intégration utilise la session HA partagée, async I/O, HTTPS vérifié, limites de réponse, cache borné, Retry-After. Aucune valeur fictive à zéro, aucun accès SQL Recorder direct. Distinguer profondeur de la nappe, altitude NGF, profondeur du forage, date de mesure, date de collecte et fraîcheur. Une proximité géographique n'établit pas l'origine de l'eau distribuée. Ne jamais remplacer automatiquement une station et fusionner ses séries. Les capteurs distants ne suffisent pas à établir une décision de santé ou de sécurité.

## Historique
[PROJECT_STATUS.md](PROJECT_STATUS.md) est une archive figée au 18 décembre 2026 (phases 1 à 5, preuves et runs de l’époque).
