# Cumuls de pluie / Rainfall totals

Depuis 0.8.0 (#61 à #65). Deux sources au choix, une entrée par source, jamais fusionnées ni comparées automatiquement.

## Pluviomètre de Home Assistant

Le capteur doit dire ce qu'il mesure :

| Classe d'état | Unité | Lecture |
|---|---|---|
| `total` ou `total_increasing` | mm, cm, in | compteur : on additionne les hausses, remises à zéro comprises |
| `measurement` | mm/h, mm/j, in/h, in/j | intensité : la moyenne d'une heure en mm/h est la pluie de cette heure en mm |
| `measurement` | mm, cm, in | **refusé** : cumul du jour, fenêtre glissante ou basculement d'auget, rien ne le dit |

- Les cumuls (24 h, 7, 30 et 90 jours) viennent des statistiques horaires du Recorder. Remises à zéro, unités et redémarrages sont donc traités par Home Assistant, et l'historique du capteur sert dès l'ajout.
- Choix d'architecture : pas d'abonnement aux changements d'état ni de stockage propre, comme l'envisageait #62. Les statistiques donnent le même résultat sans état à conserver. Contrepartie : la fenêtre s'arrête à la dernière heure pleine.
- Le capteur est suivi par son identifiant de registre : le renommer ne casse rien. S'il est supprimé, les cumuls deviennent indisponibles.
- Une variation horaire négative est une correction : l'heure est comptée comme non documentée.

## Station Météo-France (facultatif)

| | Sans clé | Avec clé |
|---|---|---|
| Inscription | aucune | compte gratuit Météo-France |
| Chemin | données ouvertes, via data.gouv.fr | Météo-France directement |
| Dernier jour | en général 2 à 3 jours plus tôt | peut arriver plus tôt (à mesurer) |
| Valeurs | paramètre `RR` de la base climatologique | le même |
| État | vérifié sur les données réelles | à vérifier avec une vraie clé |

**À quoi sert la clé ?** À obtenir les derniers jours plus tôt et à ne pas dépendre de data.gouv.fr. Pour des cumuls sur 7, 30 ou 90 jours, l'accès sans clé suffit.

Obtenir une clé :
1. Créer un compte sur [portail-api.meteofrance.fr](https://portail-api.meteofrance.fr/).
2. S'abonner à l'API « Données Climatologiques ».
3. Générer une clé de type « API Key » (pas un jeton OAuth2, qui expire au bout d'une heure).

La clé n'est demandée qu'une fois pour toutes les stations. Menu « Reconfigurer » de l'entrée : ajouter une clé, la changer, ou laisser le champ vide pour revenir à l'accès sans clé. L'entrée, ses entités et leur historique restent. Les stations qui partageaient la clé suivent.

- La liste propose les 15 stations les plus proches du centre public de la commune, **dans son département seulement**.
- Pluie quotidienne : paramètre `RR`, de 6 h UTC à 6 h UTC le lendemain.
- Lecture toutes les 6 heures sur 95 jours, pour prendre en compte les corrections. Au-delà de 7 jours sans nouvelle valeur, les cumuls sont inconnus.

## États et attributs

- `coverage_percent` : part de la période documentée. Sous 90 %, l'état est inconnu et `partial_total_mm` donne la somme connue.
- `reason` : `no_data`, `insufficient_coverage` ou `outdated`.
- `window_start`, `window_end` : la période. Pour Météo-France, `window_end` est le dernier jour compris.
- Classe d'état `measurement` : un cumul glissant monte et descend, ce n'est pas un compteur.

Une station proche ne mesure pas la pluie tombée chez vous, surtout en cas d'orage.

## Cartes natives / Native cards

Les identifiants dépendent du nom de votre capteur : les relever dans l'appareil « Pluie · … ». Ici, le pluviomètre s'appelle « Pluviomètre du jardin ».

Entity IDs depend on your sensor's name: find them on the "Pluie · …" device page. Here the rain sensor is called "Pluviomètre du jardin".

### Cumuls et part documentée / Totals and coverage

```yaml
type: entities
title: Pluie au jardin
show_header_toggle: false
entities:
  - entity: sensor.pluie_pluviometre_du_jardin_pluie_sur_24_heures
    name: 24 heures
  - entity: sensor.pluie_pluviometre_du_jardin_pluie_sur_7_jours
    name: 7 jours
  - entity: sensor.pluie_pluviometre_du_jardin_pluie_sur_30_jours
    name: 30 jours
  - entity: sensor.pluie_pluviometre_du_jardin_pluie_sur_90_jours
    name: 90 jours
  - type: attribute
    entity: sensor.pluie_pluviometre_du_jardin_pluie_sur_90_jours
    attribute: coverage_percent
    name: Part documentée sur 90 jours
    suffix: " %"
```

Avec un historique trop court, « 90 jours » reste inconnu et la dernière ligne montre pourquoi. / With too little history, "90 jours" stays unknown and the last row shows why.

### Pluie par jour / Rain per day

```yaml
type: statistics-graph
title: Pluie par jour
chart_type: bar
period: day
days_to_show: 30
stat_types:
  - change
entities:
  - sensor.pluviometre_du_jardin
```

Cette carte lit **votre capteur**, pas un cumul HydroFrance : additionner des cumuls glissants compterait la même pluie plusieurs fois. Elle demande un compteur (`total` ou `total_increasing`) ; un capteur d'intensité n'a pas de statistique `change`. / This card reads **your own sensor**, not a HydroFrance total: adding rolling totals would count the same rain several times. It needs a counter; an intensity sensor has no `change` statistic.

Pour comparer votre pluviomètre et une station Météo-France, placer les deux entrées côte à côte. Les périodes diffèrent : dernière heure pleine d'un côté, dernier jour publié de l'autre (`window_end`). / To compare your gauge with a Météo-France station, show both entries side by side. Their periods differ: last full hour versus last published day (`window_end`).

Voir / See : [carte Entités](https://www.home-assistant.io/dashboards/entities/), [graphique de statistiques](https://www.home-assistant.io/dashboards/statistics-graph/).

## Recette / Acceptance

HA DEV, 29 décembre 2026, Home Assistant 2026.10.4, HydroFrance 0.8.0, avec un pluviomètre **simulé** et 40 jours d'historique injecté :

- capteur ambigu, indisponible ou déjà ajouté : refusé ;
- cumuls sur 24 h, 7 et 30 jours égaux au calcul séparé ; 90 jours inconnu, avec la couverture et la somme partielle ;
- 2,0 mm en direct retrouvés à la fin de l'heure, malgré une remise à zéro, une coupure du capteur et un redémarrage ;
- capteur renommé : cumuls conservés.

Non vérifiés : un pluviomètre réel, un capteur d'intensité réel et le rendu des deux cartes ci-dessus.

Tested on HA DEV on 29 December 2026 with a **simulated** gauge: refusals, totals, live rain through a reset, an outage and a restart, and renaming. Not tested: a real gauge, a real intensity sensor, and the rendering of the two cards above.

**English.** Rainfall totals come either from a local rain sensor (Recorder hourly statistics: 24 h, 7, 30 and 90 days) or from a Météo-France station (daily values; open data without a key, or directly with your own free API key, which may bring the latest days earlier). The two are never merged. A total needs 90% of its window; otherwise it is unknown, with the coverage and the partial sum. Sensors whose meaning is ambiguous are refused.
