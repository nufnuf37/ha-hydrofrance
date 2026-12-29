# Parcours de configuration
Statut : spécification UX ; implémentation #23 #24 #36 #44 #51 #54 #58 #246. [Documentation développeur HA](https://developers.home-assistant.io/docs/config_entries_config_flow_handler/).

## Mon domicile (recommandé) / My home (recommended)

Premier choix du menu depuis #246 (lot D). Il équipe le domicile Home Assistant en un seul parcours et crée **les mêmes entrées et sous-entrées** que les choix détaillés, qui restent au menu. Il n’y a ni nouveau type d’entrée ni migration.

1. **Modules** : nappe proche, station de rivière proche, eau du robinet, restrictions d’eau (VigiEau) et vigilance crues (Vigicrues). Tous sont cochés par défaut. Un module décoché n’est pas interrogé.
2. **Recherche** : une étape d’attente (`async_show_progress`) lance en parallèle les recherches des modules cochés. Chacune garde le budget de temps de son parcours détaillé : 90 s pour les nappes et les rivières, 30 s pour la commune, 60 s pour les deux éditions DIS, 30 s pour le référentiel Vigicrues puis 30 s pour la recherche Sandre. Rayon : 20 km. Un module en échec, même sur une erreur inattendue, n’arrête pas les autres.
   - La commune du domicile vient d’API Géo. Si la position tombe sur plusieurs communes, rien n’est deviné : les modules liés à la commune renvoient vers le menu détaillé (`my_home_several_towns`).
   - Eau du robinet : réseaux de la commune dans l’édition DIS de l’année, puis dans l’édition précédente si la première est vide ou illisible.
   - Restrictions : VigiEau est interrogé avec le code INSEE seul, pour le profil `particulier` et l’eau du robinet (AEP).
3. **Récapitulatif** (`my_home_summary`) : un seul formulaire, avec une liste par module.
   - Nappe et rivière : les 5 stations les plus proches qui ont une mesure récente et ne sont pas encore configurées ; la première est présélectionnée. Si une station trouvée pour ce module est déjà suivie, les autres restent proposées mais « Ne pas ajouter » est présélectionné : relancer le parcours n’ajoute rien de lui-même.
   - Eau du robinet : un réseau n’est coché que s’il est le seul de la commune, car la position ne dit pas quel réseau dessert le domicile.
   - Restrictions : « Ajouter » crée le profil `particulier`, eau du robinet, avec les thématiques par défaut du lot B.
   - Vigilance crues : les tronçons proches sont proposés, **aucun n’est coché** (décision du 25 décembre 2026) : le plus proche n’est pas forcément celui qui peut inonder le domicile. De 1 à 10 tronçons.
   - Un module sans proposition affiche pourquoi : déjà configuré (`my_home_already_configured`), lieu déjà créé sans ce module, à ajouter depuis son entrée (`my_home_place_exists`), recherche impossible (`my_home_search_failed`) ou rien trouvé (`my_home_nothing_found`).
4. **Commune ambiguë (409)** : si les restrictions sont gardées, la question du parcours détaillé est posée (centre public de la commune ou domicile), puis l’étape des thématiques. Le reste du récapitulatif est conservé.
5. **Création** : le parcours crée lui-même le lieu avec ses sous-entrées, ou sinon la première autre entrée. Il réserve son `unique_id` avant de passer les autres entrées à l’étape `import`. Cette étape n’accepte que les données exactes d’une nappe, d’une rivière ou de réseaux d’eau potable, recalcule l’identifiant et le titre, et abandonne si l’entrée existe déjà. Si un import échoue, les autres entrées restent, et l’écran final indique combien n’ont pas pu être créées (`my_home_partial`). Si rien n’est nouveau, le parcours s’arrête sans rien créer (`my_home_nothing_new`).

Confidentialité : la position du domicile part vers Hub’Eau (nappes et rivières) et API Géo (commune). VigiEau, le fichier DIS et le Sandre ne reçoivent que la commune ou son centre public, sauf si l’utilisateur choisit le domicile après un 409. Rien de la position n’est enregistré ni journalisé (tests natifs `test_my_home_flow.py`). Voir [PRIVACY.md](PRIVACY.md).

The first menu choice since #246 sets up the Home Assistant home in one flow and creates exactly the entries and subentries of the detailed choices, which stay in the menu. Ticked modules are searched in parallel behind a progress step, each with the time budget of its detailed flow. One summary lists the results. The nearest groundwater and river stations not yet configured are preselected, unless a station of the same module is already followed. A drinking water network is preselected only when it is the only one of the town, and no flood-vigilance section ever is. Anything already set up is skipped. A town ambiguous for VigiEau asks the usual point question. The flow creates the place (or the first other entry) itself and hands the rest to the strict `import` step. The home location goes only to Hub’Eau and API Géo, and is never stored or logged.

## Piézométrie — choix du point de recherche

Le formulaire propose le domicile configuré dans Home Assistant et la saisie manuelle de coordonnées. Confirmer le rayon lance la découverte Hub’Eau. La recherche n’enregistre pas les coordonnées dans l’entrée. Le choix du piézomètre reste explicite. Le mode commune transmet le nom ou le code postal à API Géo. Choisir explicitement une commune parmi les résultats puis confirmer le rayon. Le centre officiel sert de point de départ à la recherche Hub’Eau. Le formulaire ne conserve ni le texte de recherche ni les coordonnées dans l’entrée.

Dans le mode commune, l’option BDLISA est désactivée par défaut. Si elle est cochée, seul le centre public fourni par API Géo est envoyé au service Eaufrance. Parmi les stations à mesure récente, les codes locaux partagés sont indiqués et ces stations apparaissent d’abord, puis le classement utilise la distance. Si BDLISA est indisponible ou vide, le choix Hub’Eau reste disponible par distance. Les parcours domicile, coordonnées et identifiant BSS n’utilisent pas BDLISA. Une concordance de codes ne prouve pas l’aquifère capté ni l’origine de l’eau potable.

Le choix « Suivre la nappe de mon captage » (#240) part d’une nappe confirmée dans une entrée de réseaux d’eau potable (`aquifer_status = user_confirmed`). HydroFrance demande à Hub’Eau les piézomètres qui portent exactement ce code BDLISA à moins de 50 km du centre public de la commune, puis vérifie leur télémétrie. Les stations mesurées depuis moins de 24 heures viennent d’abord, puis les plus proches ; aucune n’est présélectionnée. Sans station récente, l’étape `aquifer_none` le dit et propose une autre nappe ou la recherche par distance, qui n’est jamais lancée d’elle-même. Sans nappe confirmée, le parcours s’arrête et explique comment en confirmer une.

Le mode identifiant accepte les identifiants nationaux de forme `BSS001HMAP`. Il recherche la station exacte et ne requiert ni coordonnées ni rayon. La confirmation déclenche le contrôle de télémétrie habituel. Le code historique est récupéré auprès de Hub’Eau pour le repli de collecte.

## Pluie (#62, #63)

« Cumuls de pluie » propose un pluviomètre de Home Assistant (`rainfall_sensor`) ou une station Météo-France, sans clé (`rainfall_open`) ou avec (`rainfall_station`), puis commune et station. L’écran explique l’intérêt de la clé. Elle est demandée une fois ; une clé refusée ramène à sa saisie. Avant la création, dix jours de pluie sont lus sur la station choisie. Une clé expirée ouvre la réauthentification de Home Assistant, où l’on peut aussi continuer sans clé. « Reconfigurer » ajoute, change ou retire la clé sans toucher aux entités. Détails : [RAINFALL.md](RAINFALL.md).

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
Config entry par lieu avec subentries : retenue pour les restrictions d’eau ([ADR-0007](adr/0007-location-subentries.md), #54) ; les modules par station gardent une entrée par station. Doublons par identité de configuration, pas par libellé. Partage de collecte entre lieux surveillant la même station à étudier sans collision du registre d'entités.

### Compatibilité des entrées piézométriques existantes

Le MVP utilise une entrée Home Assistant par station. Pour changer de station, ajouter la nouvelle station par l’assistant de configuration. L’entrée précédente garde son identité et ses séries Recorder. Les modifications d’intervalle et de fraîcheur restent des options de la même entrée. Les entrées version 1 issues du premier MVP peuvent contenir `aquifer_codes` avec `bss_id` et `code_bss`. Le test natif conserve ce format, les paramètres par défaut et les cinq identifiants après rechargement. Ce scénario vérifie la lecture d’une entrée existante. Il ne couvre pas un rollback de base Recorder.

## Stations de rivière / River stations

Le menu « Suivre une station de rivière » crée une entrée par station hydrométrique Hub’Eau (#48, #51). Recherche autour du domicile, de coordonnées ou du centre public d’une commune, ou saisie directe d’un code de station de 10 caractères. Un nom de rivière facultatif filtre les résultats sans tenir compte de la casse ni des accents. Le nom de la station n’est utilisé que si le référentiel ne donne pas la rivière.

Seules les stations en service sont proposées, après une sonde légère : les quatre dernières lignes sur 26 h, une requête par station, au plus 24 stations et 90 s. Une station doit avoir une hauteur ou un débit de moins de 6 h. Une station sans débit reste valide. Le choix est vérifié de nouveau avant la création. L’entrée enregistre le code de station, le code de site, le nom et la rivière publics, jamais les coordonnées de recherche. Son identifiant unique est `hydrometry:<code_station>`.

Les options règlent la cadence (15–1 440 min, 30 par défaut ; Hub’Eau publie toutes les 5 min) et le seuil de fraîcheur (1–72 h, 6 par défaut). Une station proche ne renseigne pas le risque d’inondation au domicile ; la vigilance officielle relève de Vigicrues (#57).

L’entrée crée les capteurs décrits dans le [catalogue des entités](ENTITY_CATALOG.md) : hauteur, débit, variations sur 24 h, date de mesure et diagnostics (#49, #50). Les options s’appliquent sans rechargement.

One entry per Hub’Eau river station, found around home, coordinates or a town centre, or by station code, with an optional accent-insensitive river filter. Only in-service stations with a height or discharge under 6 hours old are offered; the choice is rechecked before creation. Search coordinates are never stored. Options: polling 15–1,440 min (default 30), freshness 1–72 h (default 6), applied without reload. Entities: height, discharge, 24-hour changes, measurement time and diagnostics.

## Restrictions d’eau / Water restrictions

Le menu « Suivre les restrictions d’eau d’un lieu » crée une entrée **lieu** (#54, [ADR-0007](adr/0007-location-subentries.md)). Chaque profil est collecté toutes les 6 h et crée ses entités (#55, voir [Collecte et entités](#collecte-et-entités--collection-and-entities)).

1. **Commune** : recherche par nom ou code postal (envoyés à API Géo), ou commune du domicile Home Assistant (position envoyée une fois à API Géo, non enregistrée). L’entrée enregistre le code INSEE, le nom et le département, jamais de coordonnées. Identité : `location:<INSEE>` ; une commune déjà suivie est refusée.
2. **Profil** (`particulier`, `entreprise`, `collectivite`, `exploitation`) et **origine de l’eau** (réseau public AEP, puits ou forage SOU, eau de surface SUP ; plusieurs possibles). L’origine est déclarée par l’utilisateur : VigiEau ne dit pas quelle ressource alimente un lieu, et la proximité n’en dit rien non plus. Profil et types sont validés avant tout appel, car l’API accepte l’inconnu en silence. Par défaut : profil `particulier` et eau du robinet (AEP).
3. **Vérification VigiEau** par code INSEE. Échec réseau : `vigieau_unavailable`. Tous les types demandés `unavailable` (commune inconnue de VigiEau, SOU absent…) : `restrictions_unsupported_area`, sans création. Réponse **409** (commune couverte par plusieurs zones) : choisir le point envoyé à VigiEau dès la validation de l’étape puis à chaque collecte : le centre public de la commune (API Géo, par défaut, moins précis, peut tomber hors de la commune) ou le domicile (vérifié une fois auprès d’API Géo comme situé dans la commune, relu à chaque collecte ; la position n’est pas enregistrée, seule son empreinte `home_fingerprint`, un SHA-256 tronqué, l’est pour repérer un déménagement).
4. **Thématiques** : au moins une. Un nouveau profil coche par défaut « Arroser », « Nettoyer » et « Remplir ou vidanger », les trois usages les plus fréquents pour un particulier dans le relevé du 17 décembre 2026 (#246) ; une reconfiguration pré-coche les thématiques enregistrées. Le formulaire indique, par type d’eau, l’absence confirmée, la zone restreinte ou l’état inconnu. La liste réunit les 14 thématiques relevées sur toutes les zones sous arrêté le 17 décembre 2026 ([preuve](api/VIGIEAU_EVIDENCE.md#thématiques--themes)), celles de l’arrêté en vigueur au lieu (citées dans la description) et celles déjà choisies, une seule fois par clé (deux graphies d’une même thématique ne coexistent pas ; un libellé illisible est écarté). Pas de sous-usage : leurs noms changent d’un arrêté à l’autre et aucun identifiant stable n’est prouvé.

Chaque profil est une **subentry** `restrictions` (`unique_id` = profil). Données : profil, types, thématiques, `point_source` (`commune`, `commune_centre` ou `home`) et, pour `commune_centre` seulement, le centre public. « Ajouter un profil d’usage de l’eau » crée un autre profil ; un profil déjà présent est refusé. La reconfiguration d’un profil refait la vérification et garde le profil, son identité ; une thématique déjà choisie reste proposée même si elle a disparu des arrêtés. La commune d’un lieu ne se reconfigure pas. Les entrées lieu n’ont pas d’options. Le diagnostic ne liste que des valeurs connues (profils, types, thématiques du catalogue, mode de localisation) et compte les autres thématiques, sans code INSEE ni coordonnée.

Une thématique absente d’un arrêté ultérieur donne un état inconnu (`use_not_listed` ou `theme_missing`), jamais une autorisation ([RESTRICTIONS.md](RESTRICTIONS.md)).

### Collecte et entités / Collection and entities

Depuis #55, chaque profil a son coordinateur. La requête VigiEau part au plus toutes les **6 h** (fixe, sans option ; bornes 60–1 440 min réservées à une option future), avec un délai de 5 min après un échec et un Retry-After partagé par tous les profils. La fraîcheur est réévaluée toutes les 5 min, même pendant une panne. Un profil en échec ne bloque ni son lieu ni les autres profils. Ajouter, reconfigurer ou supprimer un profil recharge le lieu. Seul le profil modifié ou supprimé perd sa réponse en cache ; un profil inchangé la relit, sans nouvelle requête avant 6 h. Ce cache dure toute la session Home Assistant et disparaît à l’arrêt ou à la suppression du dernier lieu.

Le point envoyé suit `point_source` : le code INSEE, le centre public enregistré, ou le domicile relu à chaque collecte. Si la position du domicile ne correspond plus à l’empreinte enregistrée (déménagement, y compris Home Assistant arrêté, ou profil sans empreinte), **aucune requête n'est envoyée** : les entités du profil passent à inconnu (`home_changed`) et une réparation persistante demande de reconfigurer le profil, ce qui revérifie la commune ; revenir à la position vérifiée lève aussi le blocage. Une réponse où VigiEau dit lui-même ne pas savoir (`unavailable`, disponibilité absente ou statut inconnu) après une réponse exploitable compte comme une collecte en échec : la restriction connue reste jusqu’à 24 h, l’autorisation devient inconnue. Une erreur inattendue compte aussi comme un échec. Si la commune devient ambiguë (409), les états sont inconnus et une réparation demande de choisir un point ; elle disparaît quand VigiEau répond sans ambiguïté.

Entités, sur un appareil de service par profil (« <lieu> · <profil> », lien vigieau.gouv.fr) :
- une permission par (type d’eau, thématique), `<subentry_id>:<type>:<clé de thématique>` : `allowed`, `prohibited`, `conditional`, ou inconnu avec son motif ;
- un niveau de zone par type, `<subentry_id>:zone_level:<type>` : `none` (absence confirmée), `vigilance`, `alerte`, `alerte_renforcee`, `crise` ou inconnu. Il ne qualifie aucun usage ;
- des diagnostics : collecte en échec, données périmées (24 h sans succès), dernière collecte réussie.

Retirer une thématique ou un type d’eau retire l’entité du registre ; supprimer un profil retire ses entités et son appareil. L’historique du Recorder n’est jamais purgé par l’intégration : il suit la purge habituelle. Le diagnostic ajoute, par profil, l’état de la collecte et, par type, le statut, le motif, le niveau et la validité de l’arrêté ; jamais le code INSEE, une coordonnée, le nom de zone ni le corps d’une réponse.

Each profile is collected every 6 hours (fixed), with a 5-minute retry after a failure and a shared Retry-After; freshness is re-evaluated every 5 minutes. Profiles fail independently; a reload keeps the cached answer of unchanged profiles. If the home position no longer matches its stored digest (never the position itself), nothing is sent: states become unknown and a persistent repair asks to reconfigure the profile. A commune that becomes ambiguous (409) raises a repair too. An answer where VigiEau cannot tell, after a usable one, counts as a failed collection. Entities: one permission per water type and theme, one zone level per water type, and collection diagnostics. Removing a theme or a profile removes its entities from the registry; Recorder history is never purged by the integration.

The "water restrictions" menu creates a **place** entry (`location:<INSEE>`; INSEE code, name and department only, never coordinates), found by town search or from the Home Assistant home town (home position sent once to API Géo, not stored). Each VigiEau profile is a `restrictions` subentry with declared water types (AEP, SOU, SUP), at least one theme, and the location mode. A new profile pre-selects tap water (AEP) and the themes Arroser, Nettoyer and Remplir ou vidanger; a reconfiguration pre-selects the stored choice (#246). A 409 from VigiEau asks for a point: the public town centre (default, less precise) or the home position (checked once to lie in the town, read at each collection; only a truncated SHA-256 digest is stored). Themes come from the dated live survey, the order in force and the current selection; no sub-use. A missing theme is unknown, never allowed. Collection and entities: see above (#55).

## Vigilance crues / Flood vigilance

Depuis #58, le lieu (`location:<INSEE>`) peut suivre des tronçons de vigilance crues Vigicrues. Après le choix de la commune, un menu propose la première subentry : « Restrictions d’eau (VigiEau) » ou « Tronçons de vigilance crues (Vigicrues) ». L’autre s’ajoute ensuite depuis le lieu (« Ajouter la vigilance crues »). Le menu principal garde ses options.

1. **Recherche** : le référentiel Vigicrues (`TronEntVigiCru.json`) est lu, puis le centre public de la commune (API Géo, jamais enregistré) est envoyé au WFS du Sandre, qui renvoie les tracés officiels des tronçons dans une boîte de 10 km ([preuves](api/VIGICRUES_EVIDENCE.md#tracés-des-tronçons-wfs-du-sandre--section-traces-sandre-wfs--58)).
2. **Candidats** : les tronçons du référentiel dont le tracé passe à 10 km ou moins du centre, triés par distance au tracé, jamais à une station. Rien n’est coché. La description rappelle que la proximité ne dit pas quel tronçon concerne le lieu.
3. **Saisie manuelle** : des codes (par exemple `LC195`), séparés par des virgules ou des espaces, vérifiés dans le référentiel. Elle permet d’ajouter un tronçon sans tracé au Sandre (337 tracés contre 363 tronçons au référentiel le 17 décembre 2026).
4. **Validation** : de 1 à 10 tronçons. Erreurs : `no_section`, `invalid_section_code`, `unknown_section`, `too_many_sections`.

Cas dégradés : sans candidat (`no_section_nearby`, par exemple Aurillac) ou si la recherche échoue (`section_search_unavailable` : Sandre ou API Géo), seule la saisie manuelle reste. Si Vigicrues ne répond pas (`vigicrues_unavailable`, comme pendant la maintenance du 17 décembre 2026), **rien n’est enregistré** : un tronçon n’est jamais stocké sans confirmation du référentiel. Au retour du service, les candidats sont d’abord affichés.

La subentry `vigilance` est unique par lieu (`unique_id` « vigilance », titre « Vigilance crues »). Données : `sections`, une liste de `{code, name, origin}` (`origin` : `proposed` ou `manual`). Ni distance, ni coordonnée, ni code INSEE. La reconfiguration garde la subentry et son identité ; les tronçons suivis restent cochés, même hors du rayon ; un tronçon sorti du référentiel est refusé s’il reste coché. Aucune entité ni collecte avant #59 ; le diagnostic donne seulement le nombre de tronçons.

Since #58 a place can follow Vigicrues flood-vigilance sections in a single `vigilance` subentry, chosen first after the town or added later. Candidates are the reference-list sections whose official trace (Sandre WFS) passes within 10 km of the public town centre, nearest first, never preselected; codes can also be typed and are checked against the Vigicrues reference list. With no candidate or a failed search, manual entry remains; with Vigicrues down nothing is saved. Stored: code, name and origin of 1 to 10 sections, nothing else. No entity before #59.
