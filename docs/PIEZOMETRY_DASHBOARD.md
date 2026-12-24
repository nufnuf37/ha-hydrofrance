# Installer HydroFrance en privé et afficher un piézomètre

## Installation sur Home Assistant de développement

1. Récupérer la branche `main` du dépôt privé avec un compte qui y a accès.
2. Copier le répertoire `custom_components/hydrofrance` sous `custom_components` dans le dossier de configuration de Home Assistant. Pour une instance Docker dédiée, le fichier [dev/compose.yaml](../dev/compose.yaml) monte déjà ce répertoire depuis le clone. Le [guide de test](HA_TEST_ENVIRONMENT.md) détaille le démarrage de cette instance.
3. Redémarrer Home Assistant, puis ouvrir **Paramètres → Appareils et services → Ajouter une intégration → HydroFrance**.
4. Choisir la saisie directe par identifiant BSS. Pour un essai à partir d’une station publique, saisir un identifiant public, par exemple `BSS001HMAP` (Bourgueil), et confirmer la station si elle est proposée. Hub’Eau doit publier une mesure récente. Si cette station est déjà configurée, ouvrir son appareil existant.

La recette a utilisé Home Assistant 2026.10.4. La version minimale compatible reste à établir. Pour mettre à jour une installation privée, sauvegarder la configuration et remplacer les fichiers du composant en conservant l’entrée et le volume de configuration.

## Cartes natives

Créer un tableau de bord de test dans Home Assistant et ajouter chaque bloc comme carte manuelle. Vérifier les identifiants dans la page de l’appareil HydroFrance. Les exemples reprennent les identifiants produits par une instance configurée en français pour une station pseudonymisée `BSS999TEST`. Remplacer les identifiants s’ils diffèrent.

### État de la station

```yaml
type: entities
title: Piézomètre de test
show_header_toggle: false
entities:
  - sensor.piezometre_bss999test_profondeur_de_la_nappe
  - sensor.piezometre_bss999test_altitude_de_la_nappe_ngf
  - sensor.piezometre_bss999test_derniere_mesure
  - binary_sensor.piezometre_bss999test_source_indisponible
  - binary_sensor.piezometre_bss999test_donnees_obsoletes
```

### Statistiques horaires

Recorder doit inclure les deux capteurs de mesure. Les courbes apparaissent une fois que Home Assistant a compilé des statistiques. La fenêtre de sept jours affiche les statistiques déjà disponibles dans Recorder depuis l’installation. Une baisse de la profondeur indique une remontée de la nappe. L’altitude NGF utilise un référentiel vertical et possède son propre graphique.

```yaml
type: statistics-graph
title: Profondeur de la nappe
chart_type: line
period: hour
days_to_show: 7
stat_types:
  - mean
entities:
  - sensor.piezometre_bss999test_profondeur_de_la_nappe
```

```yaml
type: statistics-graph
title: Altitude de la nappe (NGF)
chart_type: line
period: hour
days_to_show: 7
stat_types:
  - mean
entities:
  - sensor.piezometre_bss999test_altitude_de_la_nappe_ngf
```

Voir la documentation Home Assistant des [cartes Entités](https://www.home-assistant.io/dashboards/entities/) et [Graphique de statistiques](https://www.home-assistant.io/dashboards/statistics-graph/).

## Historique importé ADES / Imported ADES history

Après un [import à la demande](HISTORICAL_IMPORT.md), créer une carte manuelle par grandeur. Les deux exemples utilisent l’identifiant public BSS001HMAP. Pour une autre station, remplacer `bss001hmap` par son identifiant BSS en minuscules. Les cartes lisent les séries externes horaires et affichent leur provenance dans le titre. Adapter `days_to_show` pour faire entrer les dates importées dans la fenêtre glissante du graphique. Une période sans mesure admissible reste vide.

After an [explicit import](HISTORICAL_IMPORT.md), add one manual card per quantity. The examples use the public BSS001HMAP station. For another station, replace `bss001hmap` with its lowercase BSS identifier. Adjust `days_to_show` so the rolling chart window includes the imported dates. Periods without eligible measurements remain empty.

```yaml
type: statistics-graph
title: Profondeur de la nappe · ADES
chart_type: line
period: hour
days_to_show: 30
stat_types:
  - mean
entities:
  - "hydrofrance:bss001hmap_groundwater_depth"
```

```yaml
type: statistics-graph
title: Altitude NGF · ADES
chart_type: line
period: hour
days_to_show: 30
stat_types:
  - mean
entities:
  - "hydrofrance:bss001hmap_groundwater_elevation"
```

Une baisse de la profondeur et une hausse de l’altitude NGF indiquent toutes deux une remontée de la nappe. Pour consulter les états collectés par Home Assistant, utiliser les cartes natives de la section précédente. [Carte Graphique de statistiques](https://www.home-assistant.io/dashboards/statistics-graph/).

A decrease in depth and an increase in NGF elevation both indicate rising groundwater. Use the cards in the preceding section for readings collected by Home Assistant. [Statistics graph card](https://www.home-assistant.io/dashboards/statistics-graph/).

## Vérifications et limites

- Sur une instance temporaire isolée exécutée sur le serveur DEV, la panne Hub’Eau a été simulée après une première collecte. Les deux mesures sont passées à « indisponible », le diagnostic de source s’est activé et la date de dernière mesure est restée visible. Au rétablissement simulé, les nouvelles valeurs ont repris sous les mêmes identifiants. Recorder a restitué pour chaque capteur la valeur initiale, l’état indisponible et la nouvelle valeur. Les valeurs de cette recette étaient synthétiques.
- Sur l’instance DEV habituelle, la lecture de Recorder a retrouvé dix moyennes horaires numériques pour chacun des deux capteurs de la station de référence dans la période contrôlée. Les cinq identifiants des cartes ont été vérifiés sur cette instance. La recette vérifie les données du graphique et le contrat YAML. Le rendu visuel des cartes reste à contrôler.
