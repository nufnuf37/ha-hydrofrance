# Parcours de configuration
Statut : spécification UX ; implémentation #23 #24 #36 #44 #51. [Documentation développeur HA](https://developers.home-assistant.io/docs/config_entries_config_flow_handler/).

## Piézométrie — choix du point de recherche

Le formulaire propose le domicile configuré dans Home Assistant et la saisie manuelle de coordonnées. Confirmer le rayon lance la découverte Hub’Eau. La recherche n’enregistre pas les coordonnées dans l’entrée. Le choix du piézomètre reste explicite. Le mode commune transmet le nom ou le code postal à API Géo. Choisir explicitement une commune parmi les résultats puis confirmer le rayon. Le centre officiel sert de point de départ à la recherche Hub’Eau. Le formulaire ne conserve ni le texte de recherche ni les coordonnées dans l’entrée.

Dans le mode commune, l’option BDLISA est désactivée par défaut. Si elle est cochée, seul le centre public fourni par API Géo est envoyé au service Eaufrance. Parmi les stations à mesure récente, les codes locaux partagés sont indiqués et ces stations apparaissent d’abord, puis le classement utilise la distance. Si BDLISA est indisponible ou vide, le choix Hub’Eau reste disponible par distance. Les parcours domicile, coordonnées et identifiant BSS n’utilisent pas BDLISA. Une concordance de codes ne prouve pas l’aquifère capté ni l’origine de l’eau potable.

Le mode identifiant accepte les identifiants nationaux de forme `BSS001HMAP`. Il recherche la station exacte et ne requiert ni coordonnées ni rayon. La confirmation déclenche le contrôle de télémétrie habituel. Le code historique est récupéré auprès de Hub’Eau pour le repli de collecte.

## Parcours initial
1. Ajouter HydroFrance dans Paramètres > Appareils et services. Choisir langue via HA, pas un réglage spécifique.
2. Choisir domicile HA, coordonnées personnalisées ou commune (si les modules sélectionnés le permettent). Nom du lieu facultatif. Informer des services externes recevant les coordonnées. Valider latitude [-90,90], longitude [-180,180], commune et couverture.
3. Choisir modules disponibles dans la version installée : aucun module non implémenté présenté comme fonctionnel.
4. Découverte asynchrone avec progression et annulation. Aucun téléchargement massif durant la validation initiale. En cas d'échec, réessayer ou choisir manuellement si possible.
5. Pour chaque module, présenter candidats : nom, identifiant, distance, aquifère/river/UDI, dernière observation, confiance, source. Aucun choix automatique définitif. Tri explicable ; afficher candidats non qualifiés séparément.
6. Sélection d'une ou plusieurs stations ; réseaux multiples nécessitent confirmation. Pour VigiEau, profil, origine et usages ; pour pluie/consommation, entité HA compatible.
7. Options avancées facultatives ; résumé des modules, stations et flux de données ; confirmation.
8. Création config entry après validation. Première collecte ; échec transitoire géré par mécanismes HA de retry, sans créer de doublon.

## Paramètres proposés
| Option | Défaut | Bornes proposées à valider |
|---|---|---|
| Rayon stations | 20 km | 1–100 km ; extension explicite |
| Piézométrie polling | 180 min | 60–1440 min |
| Piézométrie fraîcheur | 48 h | 6–168 h |
| Hydrométrie polling | 30 min | 15–1440 min |
| VigiEau polling | 360 min | 60–1440 min |
| Vigicrues polling | 15 min | 15–1440 min |
| Qualité potable polling | 1440 min | 360–10080 min |
| Pluie distante | 60 min | selon source |
| Historique | désactivé | 30 j, 90 j, 1 an, 5 ans selon couverture |
Les limites fournisseur priment ; afficher intervalle effectif si adaptation. Fraîcheur par module/grandeur ; pas de seuil 48 h imposé aux analyses sanitaires.

## OptionsFlow / reconfiguration

Dans les options de chaque piézomètre, choisir un intervalle de collecte de 60 à 1 440 minutes et un seuil de fraîcheur de 6 à 168 heures. Les défauts restent 180 minutes et 48 heures. Le seuil s’applique immédiatement aux capteurs. La collecte tient compte du nouvel intervalle lors de la prochaine vérification, toutes les cinq minutes, ainsi que des délais de reprise imposés par Hub’Eau. Le changement d’options ne recharge pas l’entrée. La validation initiale d’une nouvelle station garde son seuil de 48 heures.
Le menu de la station sépare les paramètres de collecte et l’[import historique à la demande](HISTORICAL_IMPORT.md). L’import est proposé quand la station est chargée et que Recorder est actif. Les dates, la progression et l’annulation de l’import ne modifient pas les paramètres de collecte.

Ajouter ou retirer modules et stations, modifier fréquences, seuils, paramètres d'analyse et entités locales. Changer les coordonnées déclenche une nouvelle découverte uniquement après confirmation ; ne pas remplacer silencieusement les séries existantes. Renommer conserve les IDs. Retirer un module arrête les tâches ; pas de purge silencieuse d'historique. Réauthentification distincte pour source météo avec clé si applicable.
## Erreurs et traductions
Clés FR/EN pour invalid_coordinates, unsupported_area, cannot_connect, rate_limited, no_candidates, stale_candidates, invalid_station, multiple_udi, duplicate_entry, invalid_entity, invalid_auth. Ne pas afficher données personnelles ni corps d'erreur fournisseur. Un module indisponible ne bloque pas la configuration des autres si choix explicite possible.
## Décisions ouvertes
Config entry par lieu avec subentries par station/module si support et UX validés ; sinon architecture alternative documentée en ADR. Doublons par identité de configuration, pas par libellé. Partage de collecte entre lieux surveillant la même station à étudier sans collision du registre d'entités.

### Compatibilité des entrées piézométriques existantes

Le MVP utilise une entrée Home Assistant par station. Pour changer de station, ajouter la nouvelle station par l’assistant de configuration. L’entrée précédente garde son identité et ses séries Recorder. Les modifications d’intervalle et de fraîcheur restent des options de la même entrée. Les entrées version 1 issues du premier MVP peuvent contenir `aquifer_codes` avec `bss_id` et `code_bss`. Le test natif conserve ce format, les paramètres par défaut et les cinq identifiants après rechargement. Ce scénario vérifie la lecture d’une entrée existante. Il ne couvre pas un rollback de base Recorder.

## Stations de rivière / River stations

Le menu « Suivre une station de rivière » crée une entrée par station hydrométrique Hub’Eau (#48, #51). Recherche autour du domicile, de coordonnées ou du centre public d’une commune, ou saisie directe d’un code de station de 10 caractères. Un nom de rivière facultatif filtre les résultats sans tenir compte de la casse ni des accents. Le nom de la station n’est utilisé que si le référentiel ne donne pas la rivière.

Seules les stations en service sont proposées, après une sonde légère : les quatre dernières lignes sur 26 h, une requête par station, au plus 24 stations et 90 s. Une station doit avoir une hauteur ou un débit de moins de 6 h. Une station sans débit reste valide. Le choix est vérifié de nouveau avant la création. L’entrée enregistre le code de station, le code de site, le nom et la rivière publics, jamais les coordonnées de recherche. Son identifiant unique est `hydrometry:<code_station>`.

Les options règlent la cadence (15–1 440 min, 30 par défaut ; Hub’Eau publie toutes les 5 min) et le seuil de fraîcheur (1–72 h, 6 par défaut). Une station proche ne renseigne pas le risque d’inondation au domicile ; la vigilance officielle relève de Vigicrues (#57).

L’entrée crée les capteurs décrits dans le [catalogue des entités](ENTITY_CATALOG.md) : hauteur, débit, variations sur 24 h, date de mesure et diagnostics (#49, #50). Les options s’appliquent sans rechargement.

One entry per Hub’Eau river station, found around home, coordinates or a town centre, or by station code, with an optional accent-insensitive river filter. Only in-service stations with a height or discharge under 6 hours old are offered; the choice is rechecked before creation. Search coordinates are never stored. Options: polling 15–1,440 min (default 30), freshness 1–72 h (default 6), applied without reload. Entities: height, discharge, 24-hour changes, measurement time and diagnostics.
