# Distribution privée et compatibilité Home Assistant

Le dépôt HydroFrance est privé et se distribue par copie d’une version taguée. La première version installée en production est `v0.5.0` (voir le [journal des changements](../CHANGELOG.md)).

## Installation privée d’une version

1. Depuis un clone authentifié, produire l’archive de la version : `git archive --format=zip -o hydrofrance-v0.5.0.zip v0.5.0 custom_components/hydrofrance blueprints/automation/hydrofrance`. L’archive ne contient que les fichiers suivis : ni volume Home Assistant, ni configuration locale, ni cache.
2. Contrôler son contenu avec `python -m zipfile -l hydrofrance-v0.5.0.zip`.
3. L’extraire dans le dossier de configuration de Home Assistant : `custom_components/hydrofrance/` et `blueprints/automation/hydrofrance/`. Si ce dossier de configuration est lui-même versionné, y suivre `custom_components/hydrofrance/` (et seulement lui) permet de tracer la version installée ; noter le tag et le SHA d’origine dans le message de commit.
4. Redémarrer Home Assistant (un nouveau composant n’est chargé qu’au démarrage), puis ajouter l’intégration HydroFrance dans Paramètres → Appareils et services. Les blueprints apparaissent dans Paramètres → Automatisations → Blueprints.
5. Pour une mise à jour : même procédure avec le nouveau tag. Les identifiants d’entités et l’historique sont conservés. Les sauvegardes et contrôles du [guide DEV](HA_TEST_ENVIRONMENT.md) s’appliquent.

| Environnement | Preuve et portée |
|---|---|
| Home Assistant Core 2026.10.3 et 2026.10.4, Python 3.14 | Tests natifs de la CI Gitea Actions (API simulées) et recette de déploiement sur HA DEV. |
| Python 3.14 (sans HA) | Les contrôles hors ligne ne chargent pas Home Assistant. |
| Autres versions Home Assistant / modes d’installation | Non établis. |

## HACS et catalogue

- HACS prend en charge les dépôts accessibles publiquement. Le menu des dépôts personnalisés sert à ajouter un dépôt public hors catalogue quand sa structure est prise en charge. HydroFrance reste distribuable par copie privée avec accès au dépôt. [Dépôts privés](https://hacs.xyz/docs/faq/private_repositories/) · [Dépôts personnalisés](https://hacs.xyz/docs/faq/custom_repositories/).
- Le manifeste HydroFrance déclare déjà les champs minimaux recensés par HACS et le domaine correspond au dossier. Le fichier `hacs.json` contient le nom et `homeassistant` à 2026.10.3, la plus ancienne version testée en CI. Le fichier de marque `brand/icon.png` est absent du composant. Les icônes de capteurs de `icons.json` servent au rendu des entités. [Manifeste Home Assistant](https://contributors.home-assistant.io/core/integrations/manifest/) · [Exigences HACS](https://hacs.xyz/docs/publish/integration/) · [Configuration HACS](https://hacs.xyz/docs/publish/start/).
- L’inclusion dans le catalogue fait l’objet d’une demande distincte. HACS vérifie la visibilité publique, les contrôles HACS et Hassfest, puis l’existence d’une release GitHub. Ces contrôles de catalogue et l’ajout via HACS n’ont pas été réalisés sur ce dépôt privé. [Exigences du catalogue](https://hacs.xyz/docs/publish/include/).
