# Distribution privée et compatibilité Home Assistant

Depuis décembre 2026, le dépôt est public sur [GitHub](https://github.com/nufnuf37/ha-hydrofrance) et s’installe par HACS (voir le [README](../README.md)). Ce document décrit l’installation par copie d’une version taguée, utilisée par le mainteneur. La première version installée en production est `v0.5.0` (voir le [journal des changements](../CHANGELOG.md)).

## Installation privée d’une version

1. Depuis un clone authentifié, récupérer le tag et vérifier son commit : `git fetch origin tag v0.5.0`, puis `git rev-parse v0.5.0^{commit}`, à comparer au commit dont la CI est verte.
2. Produire l’archive : `git archive --format=zip -o hydrofrance-v0.5.0.zip v0.5.0 custom_components/hydrofrance blueprints/automation/hydrofrance`. Elle ne contient que les fichiers suivis : ni volume Home Assistant, ni configuration locale, ni cache. Contrôler son contenu avec `python -m zipfile -l hydrofrance-v0.5.0.zip`.
3. Première installation : extraire l’archive dans le dossier de configuration de Home Assistant (`custom_components/hydrofrance/` et `blueprints/automation/hydrofrance/`).
4. Si ce dossier de configuration est versionné, y suivre ces deux répertoires (et seulement eux sous `custom_components/`) ; noter le tag et le SHA d’origine dans le message de commit.
5. Redémarrer Home Assistant (un composant n’est chargé qu’au démarrage), puis ajouter l’intégration dans Paramètres → Appareils et services. Les blueprints apparaissent dans Paramètres → Automatisations → Blueprints.

### Mise à jour et retour arrière

- Faire une sauvegarde Home Assistant avant la mise à jour.
- **Remplacer intégralement** les deux répertoires par ceux de la nouvelle archive, extraite d’abord dans un dossier temporaire : une extraction par-dessus l’ancienne version laisserait les fichiers supprimés ou renommés.
- Redémarrer Home Assistant. **Ne pas supprimer ni réajouter l’intégration** : les entrées existantes et leurs entités sont reprises.
- Les identifiants d’entités et l’historique sont conservés tant que le journal des changements de la version n’annonce pas de migration ; une version qui en annonce une décrit sa procédure.
- Retour arrière : remettre les deux répertoires de la version précédente (ou restaurer la sauvegarde si une migration de configuration a eu lieu), puis redémarrer.
- Les sauvegardes et contrôles du [guide DEV](HA_TEST_ENVIRONMENT.md) s’appliquent.

| Environnement | Preuve et portée |
|---|---|
| Home Assistant Core 2026.10.3 et 2026.10.4, Python 3.14 | Tests natifs de la CI Gitea Actions (instance du mainteneur) sur les deux versions (API simulées) et recette de déploiement sur HA DEV. |
| Python 3.14 (sans HA) | Les contrôles hors ligne ne chargent pas Home Assistant. |
| Autres versions Home Assistant / modes d’installation | Non établis. |

## HACS et catalogue

- HACS prend en charge les dépôts accessibles publiquement. Le menu des dépôts personnalisés sert à ajouter un dépôt public hors catalogue quand sa structure est prise en charge. HydroFrance reste distribuable par copie privée avec accès au dépôt. [Dépôts privés](https://hacs.xyz/docs/faq/private_repositories/) · [Dépôts personnalisés](https://hacs.xyz/docs/faq/custom_repositories/).
- Le manifeste HydroFrance déclare déjà les champs minimaux recensés par HACS et le domaine correspond au dossier. Le fichier `hacs.json` contient le nom et `homeassistant` à 2026.10.3, la plus ancienne version testée en CI. Le fichier de marque `brand/icon.png` est absent du composant. Les icônes de capteurs de `icons.json` servent au rendu des entités. [Manifeste Home Assistant](https://contributors.home-assistant.io/core/integrations/manifest/) · [Exigences HACS](https://hacs.xyz/docs/publish/integration/) · [Configuration HACS](https://hacs.xyz/docs/publish/start/).
- L’inclusion dans le catalogue fait l’objet d’une demande distincte. HACS vérifie la visibilité publique, les contrôles HACS et Hassfest, puis l’existence d’une release GitHub. Ces contrôles de catalogue et l’ajout via HACS n’ont pas été réalisés sur ce dépôt privé. [Exigences du catalogue](https://hacs.xyz/docs/publish/include/).
