# Une entrée Home Assistant par piézomètre

Statut : décision en vigueur pour la phase 1. Références #24 et #94.

## Décision

L’entrée de configuration piézométrique correspond à un identifiant national BSS. Cet identifiant reste stable quand le code historique, le nom affiché ou le référentiel change. Les identifiants uniques des entités dérivent de la station et de la grandeur. L’intervalle de collecte, le seuil de fraîcheur et l’activation facultative des tendances sont des options de l’entrée. Appliquer les changements sur cette entrée conserve son association avec les séries Recorder.

Pour suivre une autre station, passer par l’assistant de création. Chaque station possède ses propres entités et séries Recorder. L’utilisateur peut garder la station précédente ou retirer son entrée explicitement. Les options de la station chargée n’effectuent aucun remplacement automatique. Les coordonnées de recherche ne sont pas conservées dans l’entrée.

Le MVP fonctionne avec des entrées HA distinctes. Les sous-entrées par lieu ou par module pourront être réexaminées si une expérience multi-module en a besoin. Une telle évolution devra préserver les identifiants et tester l’upgrade et le rollback.

## Vérification

- Le [test du format v1](https://github.com/nufnuf37/ha-hydrofrance/pull/150) recharge une entrée au format de #104 et vérifie les cinq identifiants natifs et les paramètres par défaut.
- Les tests natifs vérifient l’isolation des deux stations, les options sans rechargement pour cadence et fraîcheur, ainsi que l’activation et la restauration des tendances.
- Le [guide de test](../HA_TEST_ENVIRONMENT.md) documente la sauvegarde et le rollback. Une recette après mise à niveau sur un volume de configuration isolé reste suivie dans #94.
