# Catalogue des entités Home Assistant
Statut : catalogue cible, non implémenté. Chaque ligne représente un type d'entité, instancié selon les ressources et paramètres sélectionnés. Les classes et unités HA doivent être validées sur la version minimale retenue (#16 #28 #93). Aucun identifiant ne dépend d'un nom affiché.

## Conventions
Unique ID : namespace fournisseur + identifiant officiel + grandeur + contexte seulement si nécessaire ; encodage non ambigu, stable et testé. Device par ressource/station/UDI, regroupement logique par lieu. Les appareils virtuels ne doivent pas être présentés comme du matériel physique. has_entity_name et traductions selon HA cible. Entités diagnostiques classées diagnostic ; paramètres secondaires désactivés par défaut si pertinents. Les suffixes ci-dessous sont indicatifs.
M = state_class measurement si statistique pertinente ; T = total/total_increasing selon contrat du compteur ; — = aucune state_class. Les seuils de fraîcheur sont configurables par module.
## Resources — v0.2
| Suffixe | Type | Unité/classe proposée | Source |
|---|---|---|---|
| commune | sensor | texte | API Géo |
| distribution_unit | sensor | texte | UDI |
| water_origin | sensor | enum/texte | relation documentée |
| aquifer | sensor | texte | BDLISA/ADES |
| relationship_confidence | sensor | enum | provenance |
| relationship_verified_at | sensor | timestamp | registre |
| resource_discovery_problem | binary_sensor | problem | diagnostic |
## Monitoring — v0.1/v0.4/v0.6
| Suffixe | Type | Unité | Classe / statistique |
|---|---|---|---|
| groundwater_depth | sensor | m | distance/M à valider pour valeurs négatives |
| groundwater_elevation | sensor | m | distance/M ; référentiel en métadonnée |
| river_height | sensor | m | aucune classe / M ; hauteur relative au zéro d’échelle, valeurs négatives valides (livré #50) |
| river_flow | sensor | m³/s | volume_flow_rate/M ; inconnu si la station ne publie pas de débit (livré #50) |
| river_height_change_24h, river_flow_change_24h | sensor | m, m³/s | M ; écart au point le plus proche de 24 h avant (± 30 min), indisponible sans ce point ; attributs `reference_measured_at`, `covered_hours` (livré #50) |
| river_height_change_7d | sensor | m | M ; écart au point le plus proche de 7 jours avant (± 30 min), une requête dédiée par nouvelle hauteur ; mêmes attributs que la variation sur 24 h (#247) |
| river_flow_level | sensor | — | enum, 7 états (`very_low` à `very_high`) ; dernier débit moyen journalier comparé à la même saison sur 30 ans, lu toutes les 6 h ; inconnu avec `reason` si la référence compte moins de 15 années ou si le débit a plus de 4 jours (#242) |
| river_zero_altitude | sensor | m | diagnostic ; altitude du zéro de l’échelle (`altitude_ref_alti_station`), indisponible si non publiée ; attribut `altitude_system_code` (#247) |
| river_last_observation | sensor | — | timestamp, diagnostic ; code station, site et rivière en attributs (livré #50) |
| rainfall_24h | sensor | mm | precipitation/M ; pluviomètre HA, jusqu’à la dernière heure pleine (#65) |
| rainfall_day | sensor | mm | precipitation/M ; Météo-France, dernier jour publié (#65) |
| rainfall_7d, rainfall_30d, rainfall_90d | sensor | mm | precipitation/M ; inconnu sous 90 % de couverture ; attributs `coverage_percent`, `partial_total_mm`, `reason`, `window_start`, `window_end`. Voir [RAINFALL.md](RAINFALL.md) (#65) |
| last_observation | sensor | — | timestamp si instant connu |
| observation_age | sensor | h | duration/— |
| stale_data | binary_sensor | — | problem |
| source_unavailable | binary_sensor | — | problem |
Stations de rivière : identifiants uniques `hydrometry:<code_station>:<clé>`, un appareil par station (lien Hydroportail), attribution Hub’Eau – Service central Vigicrues sur chaque entité. Hauteur et débit portent chacun leur date, leur statut et leur qualification en attributs ; leur fraîcheur est évaluée séparément et réévaluée toutes les 5 min même pendant une panne. `stale_data` et `source_unavailable` reprennent les clés de la piézométrie.

Les cumuls glissants ne sont pas des compteurs croissants ; ne jamais utiliser total_increasing pour une fenêtre glissante. Les variations et tendances (v0.7) sont instanciées par grandeur et fenêtre 24 h/7 j/30 j, unité de la grandeur, M si pertinent ; signe et convention documentés. Normales descriptives, percentile et IPS éventuel : entités séparées, méthode et période explicites ; aucun IPS avant validation #71.
## Quality — v0.3/v0.8
| Suffixe | Unité proposée | Type / statistique |
|---|---|---|
| official_conclusion | texte | sensor/— |
| microbiological_compliance | enum | sensor/— |
| physicochemical_compliance | enum | sensor/— |
| latest_sample | date ou timestamp | sensor/— selon précision source |
| hardness | °f | sensor/M après validation |
| alkalinity | unité source normalisée | sensor/M |
| calcium, magnesium, sodium, potassium | mg/L | sensor/M |
| ph | sans unité | sensor/M |
| conductivity | µS/cm | sensor/M |
| turbidity | unité source | sensor/M |
| free_chlorine, total_chlorine | mg/L | sensor/M |
| nitrate, nitrite | mg/L | sensor/M |
| pesticide_total, pesticide_by_code | µg/L | sensor/M |
| pfas_sum, pfas_by_code | µg/L | sensor/M |
| lead, arsenic, mercury, copper, nickel | unité canonique validée par code | sensor/M |
| e_coli, enterococci, coliforms | unité et volume source | sensor/M si pertinent |
| water_temperature | °C | temperature/M |
| dissolved_oxygen | mg/L | sensor/M |
| phosphate | mg/L | sensor/M |
| biological_index_by_code | unité source | sensor/— ou M selon méthode |
Chaque paramètre sélectionné utilise le code officiel, pas seulement le libellé. Les sommes PFAS/pesticides ne sont pas interchangeables avec leurs composants. Pour un résultat censuré, l'entité numérique est inconnue si aucun chiffre exact ; attributs censor_operator, censor_threshold, unit et date disponibles, et texte de résultat distinct si nécessaire. Pour une date seule, utiliser date plutôt qu'inventer minuit. Les statistiques ne comptent pas deux fois les mêmes prélèvements. Pour chaque paramètre : last_sample_date, age, qualification, source et seuils si publiés ; attributs compacts, pas de réponse JSON entière. Un diagnostic de fraîcheur par module et détail par paramètre ; aucune obligation de créer un capteur par attribut.
## Vigilance — v0.5
| Suffixe | Type | États |
|---|---|---|
| restriction_level | sensor | enum source normalisée + inconnu |
| usage_permission_by_code | sensor | allowed/prohibited/conditional/unknown |
| applicable_decree | sensor | identifiant/texte court |
| restriction_valid_until | sensor | date/timestamp selon source |
| flood_vigilance | sensor | enum officiel + inconnu |
| bulletin_published_at | sensor | timestamp si disponible |
| official_alert_problem | binary_sensor | problem pour anomalie de collecte uniquement |
Conserver exceptions et liens officiels. Aucun interrupteur, action automatique ou binary_sensor d'autorisation simplifiant les conditions.

Restrictions VigiEau livrées (#55), un appareil de service par profil d'un lieu, attribution « VigiEau — Ministère de la Transition écologique, Licence Ouverte 2.0 » :

| Entité | Identifiant unique | États | Notes |
|---|---|---|---|
| permission (sensor enum) | `<subentry_id>:<type>:<clé de thématique>` | allowed, prohibited, conditional ; inconnu sinon | motif, validité et dates de l'arrêté, liens PDF, zone, `as_of`, `source_revision`, usages (`items`, textes entiers, au plus 30 usages et 8 Kio, non enregistrés par le Recorder) |
| niveau de zone (sensor enum) | `<subentry_id>:zone_level:<type>` | none, vigilance, alerte, alerte_renforcee, crise ; inconnu sinon | ne qualifie aucun usage |
| source_unavailable (binary_sensor problem, diagnostic) | `<subentry_id>:collection:source_unavailable` | — | dernière collecte en échec |
| stale_data (binary_sensor problem, diagnostic) | `<subentry_id>:collection:stale_data` | — | 24 h sans collecte réussie |
| dernière collecte (sensor timestamp, diagnostic) | `<subentry_id>:collection:last_success` | — | — |

Noms affichés (#246) : le type d'eau s'écrit en mots courants, « Arroser · eau du robinet » ou « Niveau de restriction · eau souterraine » (clés de traduction `restriction_permission_<type>` et `restriction_zone_level_<type>`, une par type AEP, SUP, SOU). Le code VigiEau reste dans l'attribut `water_type` et dans l'identifiant unique. Une entité déjà créée garde son `entity_id` (par exemple `…_arroser_aep`) ; seule une nouvelle entité reçoit un `entity_id` tiré du nouveau nom.

Source VigiEau `/api/zones/v2`, cadence 6 h, fraîcheur réévaluée toutes les 5 min. Règles d'état : [RESTRICTIONS.md](RESTRICTIONS.md). Tests : `tests/test_restrictions_state.py`, `tests/ha/test_restrictions_entities.py`. Les lignes `restriction_level`, `usage_permission_by_code`, `applicable_decree` et `restriction_valid_until` ci-dessus sont couvertes par ces entités et leurs attributs ; la vigilance crue relève de #59. Depuis #58, les tronçons suivis par un lieu sont enregistrés dans sa subentry `vigilance` ([CONFIG_FLOW.md](CONFIG_FLOW.md#vigilance-crues--flood-vigilance)) sans aucune entité .

Vigilance crues livrée (#59), un appareil de service « <lieu> · Vigicrues » par lieu, attribution « Vigicrues — Service central Vigicrues, Licence Ouverte 2.0 ». Les lignes `flood_vigilance`, `bulletin_published_at` et `official_alert_problem` ci-dessus sont couvertes ainsi :

| Entité | Identifiant unique | États | Notes |
|---|---|---|---|
| niveau du tronçon (sensor enum) | `<subentry_id>:section:<code>` | green, yellow, orange, red ; inconnu sinon | motif, nom du tronçon, bulletin, `published_at`, `retrieved_at`, lien officiel ; jamais le code |
| niveau maximal (sensor enum) | `<subentry_id>:highest_level` | green, yellow, orange, red ; inconnu sinon | vert seulement si tous les tronçons sont officiellement verts |
| source_unavailable (binary_sensor problem, diagnostic) | `<subentry_id>:collection:source_unavailable` | — | dernière collecte en échec |
| stale_data (binary_sensor problem, diagnostic) | `<subentry_id>:collection:stale_data` | — | collecte de plus de 3 h ou bulletin de plus de 24 h |
| dernière collecte (sensor timestamp, diagnostic) | `<subentry_id>:collection:last_success` | — | — |

Source Vigicrues `InfoVigiCru.geojson`, bulletin national lu au plus toutes les 15 min pour tous les lieux, fraîcheur réévaluée toutes les 5 min. Règles d'état : [VIGILANCE.md](VIGILANCE.md). Tests : `tests/test_vigilance_state.py`, `tests/ha/test_vigilance_entities.py`.
## Consumption — v0.9
| Suffixe | Unité | Classe/statistique |
|---|---|---|
| drinking_water_price | EUR/m³ | sensor/— |
| sanitation_price | EUR/m³ | sensor/— |
| total_water_price | EUR/m³ | sensor/— |
| network_efficiency | % | sensor/— |
| network_losses | unité source | sensor/— |
| annual_withdrawal | m³ | sensor/— |
| tariff_year | année | sensor/— |
| domestic_consumption | m³ | water/T si sémantique compteur validée |
| consumption_window | m³ | water/M ou aucune selon usage |
| estimated_bill | EUR | monetary/—, hypothèses explicites |
## Règles d'exposition
Diagnostics d’état de la collecte (`source_unavailable`, `stale_data`, `last_success`) : **désactivés par défaut** depuis 0.6.1 (#246, lot B), pour la nappe, la rivière, les restrictions et la vigilance. Home Assistant n’applique ce réglage qu’à la création : une entité déjà enregistrée garde son état. On les réactive dans Paramètres › Entités. La date de mesure, l’altitude du zéro et la ressource en eau restent actives. Décocher un type d’eau ou un thème en reconfigurant le profil (sous-entrée « Restrictions », menu « Reconfigurer ») retire ses entités du registre ; l’historique part avec la purge normale du Recorder.
Ne pas créer d'entités pour modules non configurés. Ne pas supprimer l'historique lors d'un renommage. Pour une station remplacée, une nouvelle identité est requise. L'état HA unknown/unavailable suit les conventions de la version cible ; ne pas exposer NaN, infinity, zéro fictif. La disponibilité des diagnostics ne doit pas dépendre du succès de la mesure qu'ils diagnostiquent. Les attributs restent petits pour limiter Recorder. Toute nouvelle entité doit documenter sa source, cadence, unité, identité, politique stale, traductions et tests.
