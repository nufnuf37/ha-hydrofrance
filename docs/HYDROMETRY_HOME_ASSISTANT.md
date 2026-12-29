# Stations de rivière dans Home Assistant / River stations in Home Assistant

HydroFrance suit la hauteur d’eau et le débit d’une station hydrométrique publique à partir de [Hub’Eau Hydrométrie](https://hubeau.eaufrance.fr/page/api-hydrometrie). Les données sont produites par le réseau Vigicrues et diffusées sous Licence Ouverte Etalab. Les contrats de l’API sont décrits dans les [preuves Hub’Eau Hydrométrie](api/HYDROMETRY_EVIDENCE.md).

## Ajouter une station

1. Ouvrir **Paramètres → Appareils et services → Ajouter une intégration → HydroFrance**, puis **Suivre une station de rivière (hauteur et débit)**.
2. Choisir l’un des quatre modes de recherche :
   - autour du domicile Home Assistant ;
   - autour de coordonnées saisies ;
   - autour d’une commune ou d’un code postal ;
   - par code de station (10 caractères, par exemple `K490003010`).
3. Pour les trois recherches géographiques, régler le rayon (1 à 100 km, 20 par défaut). Le nom de la rivière est facultatif et filtre les stations, sans tenir compte des accents ni de la casse. Par exemple, `Cher` écarte les stations de la Loire.
4. Choisir explicitement la station. Après une recherche géographique, la liste ne propose que les stations en service qui ont publié une hauteur ou un débit depuis moins de 6 heures. Chaque ligne affiche le nom, la distance, le code, les dernières valeurs et l’âge de la mesure. Avec la recherche par code, une station fermée ou inconnue est refusée, et la ligne n’affiche que le nom et le code. Dans les deux cas, la fraîcheur de la station choisie est contrôlée avant la création de l’entrée.

Chaque station a sa propre entrée et son propre appareil. Une station déjà configurée ne peut pas être ajoutée une seconde fois. HydroFrance ne remplace jamais une station par une autre et ne fusionne jamais leurs séries.

## Entités

Les identifiants d’entité ci-dessous sont ceux d’une instance configurée en français pour la station de la Loire à Tours (Pont Mirabeau). Les identifiants uniques prennent la forme `hydrometry:<code_station>:<clé>`. Ils sont conservés lors des redémarrages et des changements d’options.

| Clé | Entité (exemple) | Contenu |
|---|---|---|
| `river_height` | `sensor.la_loire_a_tours_pont_mirabeau_hauteur_deau` | Hauteur d’eau en m, relative au zéro de l’échelle. Une valeur négative est valide. |
| `river_flow` | `sensor.la_loire_a_tours_pont_mirabeau_debit` | Débit en m³/s. Il reste inconnu si la station ne publie pas de débit. |
| `river_height_change_24h` | `sensor.la_loire_a_tours_pont_mirabeau_variation_de_hauteur_sur_24_h` | Écart en m avec la mesure la plus proche de 24 h plus tôt, à 30 min près. |
| `river_flow_change_24h` | `sensor.la_loire_a_tours_pont_mirabeau_variation_de_debit_sur_24_h` | Écart en m³/s, calculé selon la même règle. |
| `river_height_change_7d` | `sensor.la_loire_a_tours_pont_mirabeau_variation_de_hauteur_sur_7_jours` | Écart en m avec la mesure la plus proche de 7 jours plus tôt, à 30 min près (#247). |
| `river_flow_level` | `sensor.la_loire_a_tours_pont_mirabeau_niveau_du_debit_pour_la_saison` | Niveau du débit pour la saison, de « très bas » à « très haut » (#242). Voir ci-dessous. |
| `river_zero_altitude` | `sensor.la_loire_a_tours_pont_mirabeau_altitude_du_zero_de_lechelle` | Altitude en m du zéro de l’échelle, d’où partent les hauteurs (diagnostic). Indisponible si la station ne la publie pas. |
| `river_last_observation` | `sensor.la_loire_a_tours_pont_mirabeau_derniere_mesure_de_la_riviere` | Date de la dernière mesure (diagnostic), avec le code de la station, le code du site et la rivière. |
| `source_unavailable` | `binary_sensor.la_loire_a_tours_pont_mirabeau_source_indisponible` | Problème : la dernière collecte a échoué. |
| `stale_data` | `binary_sensor.la_loire_a_tours_pont_mirabeau_donnees_obsoletes` | Problème : la dernière mesure dépasse le seuil de fraîcheur. |

Attributs :
- Hauteur et débit portent `measured_at`, `qualification`, `status` (par exemple « Brute ») et `method` (« Mesurée » pour la hauteur, « Calculée » pour un débit issu de la courbe de tarage).
- La hauteur porte aussi `height_reference` = `gauge_zero` (« Zéro de l’échelle »), et, si la station les publie, `zero_altitude_m` et `altitude_system_code`, le code brut Hub’Eau du système altimétrique (son libellé Sandre n’est pas qualifié).
- Les variations portent `measured_at`, `reference_measured_at` et `covered_hours`, la période réellement couverte. Leur état est arrondi au millimètre ou au litre par seconde, la résolution de la source.
- Toutes les entités portent l’attribution Hub’Eau – Service central Vigicrues (PHyC), Licence Ouverte Etalab.
- L’appareil renvoie vers la fiche de la station sur l’Hydroportail.

Comportement :
- Hauteur et débit gardent chacun leur horodatage et leur fraîcheur. Une grandeur trop ancienne devient indisponible sans masquer l’autre.
- La fraîcheur est réévaluée toutes les 5 minutes, même pendant une panne longue de la source.
- Une variation est indisponible s’il n’existe pas de mesure à environ 24 h (ou 7 jours), sans estimation.
- La mesure de 7 jours plus tôt est lue par une petite requête à chaque nouvelle hauteur, l’altitude du zéro une fois au démarrage (nouvel essai toutes les 6 h en cas d’échec ; 30 min pour la mesure de 7 jours plus tôt). Un échec de ces lectures ne rend indisponibles que la variation sur 7 jours ou l’altitude.

Une hauteur négative n’est pas une erreur : l’échelle est posée au-dessus du fond, et son zéro peut être au-dessus de l’eau en étiage ou en eaux moyennes. Exemple du 24 décembre 2026 : la Loire à Ville-Exemple (Z990000001) à −1,223 m, zéro de l’échelle à 34,509 m, en hausse de 0,17 m sur 7 jours. Pour suivre une crue, regarder les variations plutôt que le signe.
- Hauteur, débit, variations sur 24 h et variation sur 7 jours ont la classe d’état `measurement` : Recorder compile des statistiques horaires (moyenne, minimum, maximum).

Le diagnostic téléchargeable de l’entrée contient le code de la station, le code du site, la rivière, les options, l’état de collecte et, pour chaque grandeur, sa disponibilité, sa date et sa fraîcheur. Il ne contient aucune coordonnée.

## Niveau du débit pour la saison / Seasonal discharge level

Un débit de 12 m³/s ne dit pas si la rivière est basse ou haute pour la saison. Depuis 0.7.0 (#242), l’entité `river_flow_level` situe le dernier **débit moyen journalier** publié (`QmnJ`) parmi ceux de la même station, 15 jours avant et après la même date, sur les 30 années précédentes.

| État | Fréquence de non-dépassement |
|---|---|
| Très bas | moins de 10 % |
| Bas | 10 à 20 % |
| Modérément bas | 20 à 40 % |
| Proche de la normale | 40 à 60 % |
| Modérément haut | 60 à 80 % |
| Haut | 80 à 90 % |
| Très haut | plus de 90 % |

- Méthode retenue : la comparaison par percentiles saisonniers, une valeur journalière à des valeurs journalières. Le débit instantané n’est pas utilisé, car il n’est pas comparable à une moyenne sur un jour. L’état décrit donc en général la veille.
- Une année compte si au moins 20 des 31 jours sont publiés. Il faut au moins 15 années. Sinon l’état est inconnu, avec l’attribut `reason` : `no_daily_discharge`, `short_history` ou `outdated` (dernier débit de plus de 4 jours).
- Attributs : `method`, `day`, `daily_mean_flow_m3s`, `percentile`, `reference_years`, `reference_first_year`, `reference_last_year`.
- Toutes les valeurs publiées sont gardées, y compris celles qualifiées « douteuses » : les écarter ferait surtout disparaître des crues.
- **Ce n’est pas** un indice officiel, un seuil d’arrêté sécheresse ni une vigilance crues. « Très haut » peut n’être qu’un débit d’hiver soutenu. Pour les crues, consulter [Vigicrues](https://www.vigicrues.gouv.fr/).

**English.** The seasonal level ranks the latest published daily mean discharge among the daily means of the same station, 15 days either side of the same date, over the previous 30 years. At least 15 reference years are required; otherwise the state is unknown with a reason. It is descriptive: not an official index, drought threshold or flood warning.

## Options

Dans **Configurer** de l’entrée :
- **Intervalle de collecte** : 15 à 1 440 min, 30 par défaut. La source publie en général toutes les 5 min, avec un retard qui varie selon la station.
- **Seuil de fraîcheur** : 1 à 72 h, 6 par défaut.

Les changements s’appliquent sans recharger l’entrée. Une valeur égale à la valeur par défaut n’est pas enregistrée dans les options. Plusieurs stations partagent un collecteur commun, mais chacune garde sa cadence. Les stations de rivière et les piézomètres utilisent des collecteurs distincts.

## Cartes natives

Ajouter chaque bloc comme carte manuelle, puis remplacer les identifiants par ceux de la page de l’appareil.

```yaml
type: entities
title: La Loire à Tours
show_header_toggle: false
entities:
  - sensor.la_loire_a_tours_pont_mirabeau_hauteur_deau
  - sensor.la_loire_a_tours_pont_mirabeau_debit
  - sensor.la_loire_a_tours_pont_mirabeau_variation_de_hauteur_sur_24_h
  - sensor.la_loire_a_tours_pont_mirabeau_variation_de_debit_sur_24_h
  - sensor.la_loire_a_tours_pont_mirabeau_derniere_mesure_de_la_riviere
  - binary_sensor.la_loire_a_tours_pont_mirabeau_source_indisponible
  - binary_sensor.la_loire_a_tours_pont_mirabeau_donnees_obsoletes
```

Les états enregistrés par Recorder depuis la création de l’entrée :

```yaml
type: history-graph
title: Hauteur et débit (48 h)
hours_to_show: 48
entities:
  - sensor.la_loire_a_tours_pont_mirabeau_hauteur_deau
  - sensor.la_loire_a_tours_pont_mirabeau_debit
```

Les moyennes horaires, disponibles après la première heure complète :

```yaml
type: statistics-graph
title: Débit de la Loire (moyenne horaire)
chart_type: line
period: hour
days_to_show: 7
stat_types:
  - mean
  - min
  - max
entities:
  - sensor.la_loire_a_tours_pont_mirabeau_debit
```

L’historique commence à la création de l’entrée. Le remplissage initial à partir des exports de l’Hydroportail est suivi dans le ticket #181.

## Limites d’interprétation

- **Aucune prévision de crue.** HydroFrance n’affiche que des observations publiées. Il ne calcule ni seuil, ni alerte, ni tendance future. La vigilance crues officielle est publiée par [Vigicrues](https://www.vigicrues.gouv.fr/), à consulter pour toute décision.
- **Une station proche ne décrit pas le risque au domicile.** La hauteur à une échelle dépend de la section de mesure. Le risque à un endroit donné dépend de la topographie, des affluents, du ruissellement et des ouvrages. Une station en amont ou sur un autre cours d’eau peut évoluer différemment.
- **Données brutes révisables.** Les mesures récentes sont « Brute » et « Non qualifiée ». Elles peuvent être corrigées ou validées dans le mois qui suit, alors que Home Assistant garde la valeur lue au moment de la collecte. Hub’Eau ne publie en temps réel qu’environ un mois d’historique.
- **Débit absent ou calculé.** Certaines stations ne publient que la hauteur. Le débit est calculé par courbe de tarage et peut être révisé.
- **Retards et pannes.** L’âge de la dernière mesure, la fraîcheur et la disponibilité de la source sont exposés séparément. Une réponse vide ne distingue pas une station sans télémétrie d’une station fermée.

## Recette / Acceptance

Trois niveaux de preuve sont distingués :
- **Tests simulés** : tests natifs Home Assistant en CI (`tests/ha/test_hydrometry.py`, `tests/ha/test_hydrometry_flow.py`) et tests Python (`tests/test_hydrometry.py`). Ils couvrent le débit absent, les valeurs négatives, la fraîcheur par grandeur, la panne longue puis la reprise, deux stations à cadences différentes, le déchargement et le rechargement à identifiants constants, la coexistence avec les piézomètres, le filtre rivière, le budget de temps de la découverte et les doublons.
- **Lecture API réelle** : voir les [preuves Hub’Eau](api/HYDROMETRY_EVIDENCE.md). Le 16 décembre 2026 à 15 h UTC, une lecture directe de `observations_tr` pour K490003010 a renvoyé H 1 149 mm et Q 197 000 l/s, puis H 1 000 mm et Q 159 000 l/s 24 h plus tôt.
- **Recette HA DEV** du 16 décembre 2026, sur Home Assistant 2026.10.4 avec le code de `main` `0602102` :
  - **Ajout par code** : la station K490003010 a été proposée sous le nom « La Loire à Tours - Pont Mirabeau » et l’entrée a été créée avec 7 entités.
  - **Valeurs** : hauteur 1,149 m, débit 197 m³/s, variations +0,149 m et +38 m³/s sur 24,0 h couvertes. Elles sont identiques à la lecture directe.
  - **Attributs et appareil** : qualification « Non qualifiée », statut « Brute », méthodes « Mesurée » et « Calculée », attribution présente, lien Hydroportail de l’appareil vérifié.
  - **Recherche filtrée** : autour du centre public de Tours (API Géo), dans un rayon de 20 km, le filtre `Cher` n’a proposé que « Le Cher à Tours - Pont Saint-Sauveur » (K671091001, 2,7 km). Le formulaire a été annulé sans créer d’entrée.
  - **Diagnostic** : téléchargé, sans aucune coordonnée.
  - **Options** : 60 min / 12 h ont été relues dans le diagnostic, puis le retour à 30 min / 6 h a été vérifié. Les identifiants n’ont pas changé.
  - **Statistiques horaires** : relues le 16 décembre à 22 h 35 UTC par l’API WebSocket de Home Assistant (`recorder/statistics_during_period`), en lecture seule. Une statistique horaire existe pour la période de 15 h à 16 h UTC sur la hauteur (1,149 m), le débit (197 m³/s) et les deux variations (+0,149 m, +38 m³/s), avec moyenne, minimum et maximum égaux à ces valeurs. La date de dernière mesure n’en a pas, ce qui est normal pour un horodatage.
  - **Cartes natives** : le 16 décembre, le mainteneur a collé les trois cartes de ce guide (`entities`, `history-graph`, `statistics-graph`) dans un tableau de bord DEV. Il a confirmé qu’elles s’affichent correctement, avec les valeurs et unités attendues.
  - **Redémarrage du conteneur DEV** : les 28 identifiants d’entités HydroFrance (rivière, deux piézomètres dont BSS999TEST ([pseudonyme](PRIVACY.md#stations-pseudonymisées--pseudonymised-stations)), deux entrées UDI dont Paris) et les premiers points Recorder des 17 capteurs existants ont été retrouvés à l’identique. Les capteurs de rivière ont repris des valeurs numériques.
- **Non vérifié en réel** :
  - panne réelle de Hub’Eau : seule la panne simulée en CI est couverte ;
  - hauteur négative réelle ;
  - révision d’une valeur brute.

**English.** Add a river station from **HydroFrance → Monitor a river station (height and discharge)**. Search around home, around coordinates or around a town, optionally filtered by river name, or enter a 10-character station code. Geographic searches only offer in-service stations with a height or discharge under 6 hours old. A code search rejects closed or unknown stations. In both cases, pick the station explicitly; its freshness is checked again before the entry is created.

Each station creates seven entities:
- height (m) and discharge (m³/s), each with its own measurement time, qualification, status and method;
- 24-hour changes against the reading closest to 24 hours earlier (±30 min), with the covered period;
- height, discharge and 24-hour changes use the `measurement` state class, so Recorder compiles hourly statistics;
- a last-measurement timestamp;
- source-unavailable and stale-data problem sensors.

All entities carry the Hub’Eau – Vigicrues attribution, and the device links to the Hydroportail station page. Options set the polling interval (15–1,440 min, default 30) and the freshness threshold (1–72 h, default 6) without a reload. Diagnostics contain no coordinates.

The data are observations only:
- HydroFrance makes no flood forecast. Official flood warnings are published by [Vigicrues](https://www.vigicrues.gouv.fr/).
- A nearby station does not describe the flood risk at a given home.
- Recent values are raw and may be revised within a month.
- Some stations publish no discharge.

The 16 December 2026 acceptance on HA DEV 2026.10.4 is recorded above, including the first hourly statistics (15:00–16:00 UTC) read through the Home Assistant WebSocket API. The maintainer confirmed that the three dashboard cards of this guide display correctly on a DEV dashboard, with the expected values and units. Simulated CI tests, the real API reading and the DEV acceptance are three separate levels of evidence.
