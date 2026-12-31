# Distribution privée et compatibilité Home Assistant

Depuis décembre 2026, le dépôt est public sur [GitHub](https://github.com/nufnuf37/ha-hydrofrance) et s’installe par HACS (voir le [README](../README.md)). Ce document décrit l’installation par copie d’une version taguée, utilisée par le mainteneur. La première version installée en production est `v0.5.0` (voir le [journal des changements](../CHANGELOG.md)).

## Créer une version

Le workflow manuel `Release` (`.gitea/workflows/release.yml`) contrôle un commit de `main`, construit le paquet, puis crée le tag annoté. Il ne crée pas de release (voir la section suivante) et n’installe rien. Chaque lancement qui crée un tag demande l’accord explicite du mainteneur.

1. Fusionner la PR qui porte la version (`manifest.json`, `CHANGELOG.md`, tests) et attendre la fin de la CI de `main`.
2. Gitea → Actions → Release → lancer sur `main`, avec la version sans « v ». La case « Simulation » est cochée par défaut : tout est contrôlé, aucun tag n’est créé.
3. Lire le journal, puis télécharger l’artefact `hydrofrance-package` : le zip et son empreinte SHA-256, gardés 30 jours.
4. Relancer avec la case décochée pour créer le tag `vX.Y.Z`.

Le lancement est refusé si une de ces conditions manque : branche `main` ; version au format `X.Y.Z`, identique dans `manifest.json` et dans la première section datée du CHANGELOG ; tag inexistant ; workflows `scaffold`, `ha-tests` et `validate` verts sur ce commit exact ; paquet complet, limité aux fichiers attendus, sans adresse de réseau privé, adresse e-mail ni clé privée repérée.

- Si un run de CI a été annulé par une fusion plus récente, le relancer sur ce commit, ou publier depuis le dernier commit de `main`.
- La recherche de données privées repère des formes connues. Elle ne remplace pas la relecture.
- Le tag est ensuite copié sur le miroir GitHub, donc public. **Ne jamais le déplacer ni le réutiliser** : en cas d’erreur, publier une version corrective. Pour revenir à la version précédente sur une installation, voir « Mise à jour et retour arrière ».

## Publier la release sur GitHub

Le miroir copie les commits et les tags, pas les releases. Or HACS propose aux utilisateurs la dernière release : sans elle, ils restent sur la version précédente. Le workflow manuel `GitHub release` (`.gitea/workflows/github-release.yml`) crée la release d’un tag existant. Chaque publication demande l’accord explicite du mainteneur.

1. Créer le tag (section précédente) et attendre sa copie par le miroir.
2. Gitea → Actions → GitHub release → lancer sur `main`, avec la version sans « v ». En simulation (par défaut), les contrôles sont faits et les notes affichées, sans rien publier ni utiliser le jeton GitHub.
3. Relire les notes, puis relancer avec la case décochée.

- Le lancement est refusé si une de ces conditions manque : tag présent sur `main` et identique sur GitHub ; version identique dans `manifest.json` et le CHANGELOG du tag ; CI verte sur le commit du tag ; release inexistante et plus récente que la dernière publiée.
- Les notes viennent du CHANGELOG du tag. Elles reprennent aussi les versions jamais publiées depuis la dernière release. Les numéros de tickets Gitea entre parenthèses sont retirés : sur GitHub, ils désigneraient d’autres tickets.
- Jeton : secret Gitea Actions `MIRROR_RELEASE_TOKEN` du dépôt. C’est un jeton GitHub à granularité fine, limité au dépôt `ha-hydrofrance`, avec le seul droit *Contents: Read and write* et une date d’expiration. Ce droit permet aussi de pousser du code : ne pas le réutiliser ailleurs, et le révoquer au moindre doute.
- Pour corriger des notes publiées, modifier la release sur GitHub. Ne pas supprimer ni déplacer le tag.

## Installation privée d’une version

1. Depuis un clone authentifié, récupérer le tag et vérifier son commit : `git fetch origin tag v0.5.0`, puis `git rev-parse v0.5.0^{commit}`, à comparer au commit dont la CI est verte.
2. Produire l’archive : `TZ=UTC git archive --format=zip -0 -o hydrofrance-v0.5.0.zip v0.5.0 custom_components/hydrofrance blueprints/automation/hydrofrance`. Avec `TZ=UTC` et `-0` (sans compression), le même commit redonne la même empreinte SHA-256 que le workflow, pour les versions qu’il a créées. Elle ne contient que les fichiers suivis : ni volume Home Assistant, ni configuration locale, ni cache. Contrôler son contenu avec `python -m zipfile -l hydrofrance-v0.5.0.zip`.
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
