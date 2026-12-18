# Environnements de test Home Assistant

## CI automatisée
La matrice `ha-tests.yml` utilise Python 3.14 et deux dépendances épinglées. Les [tests du 4 décembre 2026](https://github.com/nufnuf37/ha-hydrofrance/actions/runs/47364298772) ont validé HA 2026.10.3 et 2026.10.4, avec 27 tests sur chaque profil. Le seuil de compatibilité déclaré pour ce cycle est HA 2026.10.3. Les versions antérieures n’ont pas été qualifiées. `pip check` et les vérifications du manifeste, du ConfigFlow, des entités et de Recorder tournent séparément pour les deux profils. Les rapports JUnit durent 14 jours. La CI utilise des instances de test isolées. Pour le profil principal en local, utiliser le fichier `requirements-test-ha.txt`.

Chaque profil vérifie aussi les types de tout `custom_components/hydrofrance` avec la version de mypy de `requirements-dev.txt` (seul outil installé : le plugin de test HA impose sa propre version de coverage), car Home Assistant n'est installé que dans ce job (#202). La couverture des tests HA porte sur tout le composant (`.github/coverage-ha.toml`, distinct de la configuration scaffold de `pyproject.toml`) : rapport dans le journal et `ha-coverage.xml` dans l'artefact du profil, seuil 75 % (77 % mesurés le 18 décembre 2026 sur les deux profils). Les clients API y sont peu couverts car simulés ; leurs tests unitaires sont dans Scaffold.

## Contrôles Scaffold (Python 3.14)

Scaffold exécute Ruff, mypy, les tests unittest, la mesure de couverture et la compilation sur les PR vers `main` et les push vers `main` ou `dev/**`. Depuis un environnement Python de développement dédié, lancer les mêmes contrôles.

```sh
python -m pip install -r requirements-dev.txt
python -m ruff check custom_components tests scripts dev
python -m mypy
python -m coverage run -m unittest discover -s tests -v
python -m coverage report
python -m compileall -q custom_components
```

Le seuil est de 90 % de couverture de lignes sur les cinq modules métier de `pyproject.toml`. Le [run de référence](https://github.com/nufnuf37/ha-hydrofrance/actions/runs/47365687560) a mesuré 95 %. Les tests natifs HA valident séparément les adaptateurs et le cycle de vie.

## Exécution locale (Linux/WSL, Python 3.14)
Depuis la racine du dépôt :
```sh
python3.14 -m venv .venv-ha
source .venv-ha/bin/activate
python -m pip install -r requirements-test-ha.txt
python -m pip check
python -m pytest -v tests/ha
```

## Sandbox graphique facultative (Docker Compose)
Depuis un clone du dépôt, choisir un tag HA existant et compatible avec la version de CI constatée. Ne pas utiliser stable/latest pour une recette reproductible.
```sh
export HA_VERSION=<tag-verifie>
docker compose -f dev/compose.yaml up -d
```
Ouvrir http://localhost:8124, créer un compte de test distinct. Volume dédié ha_dev_config, code HydroFrance monté en lecture seule, port exposé uniquement sur loopback, aucun réseau host, périphérique, secret ni volume de production. Pour un serveur distant utiliser un tunnel SSH autorisé vers le port 8124. Redémarrer le conteneur après changement de code. Arrêt : docker compose -f dev/compose.yaml down (préserve le volume). Ne pas utiliser down -v sauf volonté explicite de supprimer les données de test. Le [guide piézométrie](PIEZOMETRY_DASHBOARD.md) décrit le parcours de configuration et les cartes natives. Cette procédure démarre une instance locale indépendante.

## Déploiement automatique sur le runner DEV dédié

Le workflow **HA DEV sandbox** redéploie l’intégration sur un push touchant le composant ou le mécanisme de déploiement sur `main` ou `dev/**`. Il vérifie le conteneur DEV et son volume existants, conserve les fichiers Compose locaux et sérialise les déploiements. Les sauvegardes du code précédent sont conservées dans `actions-backups` sous le dossier DEV.

**Actions → HA DEV sandbox → Run workflow** permet aussi de sélectionner une branche DEV ou `main`. Laisser `ha_version` vide pour redémarrer avec l’image installée. Une version stable exacte plus récente peut être demandée à l’occasion d’une mise à niveau planifiée après sauvegarde de la configuration. Un retour à une version plus ancienne nécessite une sauvegarde de configuration compatible. La vérification automatique couvre la réponse HTTP et la correspondance des fichiers. Contrôler ensuite les entités et l’historique Recorder via l’API HA.

## Vérification de mise à niveau et de restauration Recorder

Le workflow **Recorder upgrade and rollback** écrit deux points sentinelles sous HA 2026.10.3, sauvegarde le fichier SQLite après arrêt de Recorder, puis le relit et ajoute un point sous 2026.10.4. Un nouveau processus 2026.10.3 lit une copie de la sauvegarde et vérifie les valeurs d’origine. Il utilise un dossier temporaire du runner et les API Recorder. Le registre d’une entrée v1 est contrôlé séparément dans les tests natifs. [Run de référence](https://github.com/nufnuf37/ha-hydrofrance/actions/runs/47372873747).

## Suite
Tester config entry setup/retry/unload, coordinators HydroFrance, erreurs aiohttp réelles simulées, entités, diagnostics, OptionsFlow, migrations et Recorder. Élargir la matrice après choix de versions supportées. Refs #17 #22 #23 #29 #93 #94. Documentation : https://pypi.org/project/pytest-homeassistant-custom-component/0.13.375/ .
