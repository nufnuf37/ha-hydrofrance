# Distribution privée et compatibilité Home Assistant

Contrôle du 3 décembre 2026 pour le #93, sur le commit `dceab1faec0d3bc32712c591ab2bf7ebcfc39422`. Le dépôt HydroFrance est privé et le manifeste indique `0.0.1`.

## Installation privée

La [procédure de développement](PIEZOMETRY_DASHBOARD.md) décrit le parcours déjà utilisé sur HA DEV. Depuis un clone authentifié, identifier le SHA validé puis transférer uniquement `custom_components/hydrofrance/` vers le dossier de configuration de l’instance de développement. Une archive locale produite par `git archive --format=zip -o hydrofrance.zip SHA_VALIDÉ custom_components/hydrofrance` contient les fichiers suivis de ce répertoire sans inclure le volume Home Assistant, les fichiers de configuration locaux ni les caches de travail. Remplacer `SHA_VALIDÉ` par le SHA du commit validé. Contrôler le contenu de l’archive avec `python -m zipfile -l hydrofrance.zip` avant extraction. Pour une mise à jour, les sauvegardes et contrôles du [guide DEV](HA_TEST_ENVIRONMENT.md) s’appliquent.

| Environnement | Preuve et portée |
|---|---|
| Home Assistant Core 2026.10.4, Python 3.14 | [Tests natifs de main](https://github.com/nufnuf37/ha-hydrofrance/actions/runs/47128508624) avec API simulées et [recette de déploiement DEV](https://github.com/nufnuf37/ha-hydrofrance/actions/runs/47128508769) sur le conteneur existant. |
| Python 3.14 (sans HA) | Les contrôles hors ligne ne chargent pas Home Assistant. |
| Autres versions Home Assistant / modes d’installation | Compatibilité à établir, y compris la version minimale et une mise à niveau DEV planifiée. |

## HACS et catalogue

- HACS prend en charge les dépôts accessibles publiquement. Le menu des dépôts personnalisés sert à ajouter un dépôt public hors catalogue quand sa structure est prise en charge. HydroFrance reste distribuable par copie privée avec accès au dépôt. [Dépôts privés](https://hacs.xyz/docs/faq/private_repositories/) · [Dépôts personnalisés](https://hacs.xyz/docs/faq/custom_repositories/).
- Le manifeste HydroFrance déclare déjà les champs minimaux recensés par HACS et le domaine correspond au dossier. Le fichier `hacs.json` contient le nom. Le champ facultatif `homeassistant` reste absent tant que la version minimale est inconnue. Le fichier de marque `brand/icon.png` est absent du composant. Les icônes de capteurs de `icons.json` servent au rendu des entités. [Manifeste Home Assistant](https://contributors.home-assistant.io/core/integrations/manifest/) · [Exigences HACS](https://hacs.xyz/docs/publish/integration/) · [Configuration HACS](https://hacs.xyz/docs/publish/start/).
- L’inclusion dans le catalogue fait l’objet d’une demande distincte. HACS vérifie la visibilité publique, les contrôles HACS et Hassfest, puis l’existence d’une release GitHub. Ces contrôles de catalogue et l’ajout via HACS n’ont pas été réalisés sur ce dépôt privé. [Exigences du catalogue](https://hacs.xyz/docs/publish/include/).
