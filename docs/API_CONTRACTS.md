# Contrats des sources externes
Statut : plan de qualification et preuves ciblées. Les résultats d’API Géo couvrent la recherche par nom, code postal et coordonnées. Les réponses HTTPS BDLISA sont qualifiées sur deux points publics. Voir #19 #30 #38 #47 #53 #57 #61 #74 #75 #79. Ce document définit les preuves à collecter avant le développement des adaptateurs, non des garanties sur les endpoints.

## Registre de qualification
| Source | Opération candidate | Champs ou propriétés à vérifier | Ticket |
|---|---|---|---|
| API Géo | communes par coordonnées | code INSEE, couverture, ambiguïtés, paramètres lat/lon, communes déléguées | #19 #25 |
| BDLISA | service log hydrogéologique / référentiel | identifiants, niveaux d'entités, projection, couverture, nature aquifère, disponibilité du service | #19 #25 |
| Hub'Eau Piézométrie | stations, chroniques_tr, chroniques | code_bss/bss_id, coordonnées, dates, profondeur d'investigation, profondeur_nappe, niveau_nappe_eau, qualification si présente, heure/fuseau, pagination et tri | #19 #26 #27 #67 |
| Hub'Eau Eau potable | communes_udi, resultats_dis | code commune/réseau, identifiant prélèvement, paramètres, résultats texte/nombre, unités, seuils, conclusions officielles, dates et filtres. `resultats_dis` : [contrat du 17/12/2026](api/DRINKING_WATER_EVIDENCE.md#contrat-json-hubeau-resultats_dis--17-décembre-2026) ; zéro numérique non significatif pour les censures et les qualitatifs, fin de pagination sur `next: null` | #30 #38 #178 |
| SISE-Eaux | fichiers nationaux PLV et référentiels associés | liens amont, contribution, dates, couverture et conditions de diffusion | #30 #32 |
| BNPE | ouvrages, points de prélèvement, chroniques | identifiants et rapprochements explicites, usages, volumes, millésimes | #33 #79 |
| Hub'Eau Hydrométrie | référentiels sites/stations et observations | identifiants, grandeurs H/Q, unités, qualification, horodatage et cadence | #47 |
| VigiEau | restrictions localisées | profil, origine, usage, zones, conditions, arrêté, dates, données personnelles nécessaires | #53 |
| Vigicrues | flux vigilance et référentiel tronçons | identifiant, niveau officiel, heure de publication, bulletin, couverture | #57 |
| Météo-France | observations pluviométriques facultatives | accès, authentification, quotas, cumul et période, unités, couverture | #61 |
| Hub'Eau Qualité nappes | stations et analyses | identifiants, paramètres, résultats censurés, unité, qualification, date | #74 |
| Hub'Eau / Naïades | physico-chimie et biologie | référentiels, paramètres, température, indices, unités et dates | #75 |
| SISPEA | fichiers open data actuels | service, communes, tarifs, rendement, millésime et périmètre | #79 |

Les noms de champs et opérations ci-dessus sont des candidats de qualification ; ils ne doivent pas être codés sur la seule foi de cette liste. Documentation officielle : [DATA_SOURCES](DATA_SOURCES.md). Ne pas réutiliser une ancienne version d'API sans vérifier son support.

## Preuves du MVP — 4 décembre 2026

- [API Géo par coordonnées](api/GEO_EVIDENCE.md) : résultats valides à Tours et Lille, cas vide en mer.
- [BDLISA WPS](api/BDLISA_EVIDENCE.md) : capacités HTTPS, hiérarchie XML à Tours et réponse vide en mer. Le classement du formulaire reste suivi dans #25 et #26.
- [Hub’Eau Piézométrie](api/PIEZOMETRY_EVIDENCE.md) : référentiel, chroniques temps réel, chroniques ADES et limites de qualification.

## Preuves hydrométrie — 16 décembre 2026

- [Hub’Eau Hydrométrie v2](api/HYDROMETRY_EVIDENCE.md) : référentiel des stations par emprise et par code, `observations_tr` H/Q, station sans débit, réponses vides, bornes de dates incluses, limite de taille et unités officielles (mm, l/s). Statut `live_verified` ; l’adaptateur reste à tester (#47, #49).

## Preuves restrictions et vigilance — 17 décembre 2026

- [API VigiEau](api/VIGIEAU_EVIDENCE.md) : `/api/zones/v2` par commune et par point public, profils, types d’eau AEP/SUP/SOU, disponibilité `confirmed_none` / `available` / `unavailable`, ambiguïté 409, commune inconnue, outre-mer, conditions en texte libre. La v1 confond commune inconnue et absence de restriction. Statut `adapter_tested` (#53).
- [Vigicrues](api/VIGICRUES_EVIDENCE.md) : bulletin `InfoVigiCru.geojson` (niveaux 1 à 4 de la nomenclature Sandre 837, date d’émission UTC), référentiel et détail des tronçons, tronçons absents du bulletin, erreurs servies en HTTP 200, prévisions H/Q en heure légale distinctes des observations. Statut `adapter_tested` (#57).

## Protocole de validation par source
1. Identifier documentation officielle, version, base URL HTTPS, licence, attribution, limites d'accès et date de consultation.
2. Exécuter requête nominale sur station ou commune publique de test, sans adresse privée. Consigner URL expurgée, statut, date, encodage, taille, en-têtes utiles et réponse anonymisée.
3. Vérifier filtres, pagination (liens suivants, nombre maximal, ordre), tri et doublons. Ne pas suivre un lien de pagination vers un hôte arbitraire.
4. Capturer cas vide, champ absent, null, valeur censurée, erreur connue ; simuler 429 et timeout sans provoquer de surcharge.
5. Déterminer sémantique de chaque champ, unité, fuseau, précision temporelle, corrections, fraîcheur et fréquence de publication. Comparer à une source officielle indépendante si possible.
6. Rédiger mapping vers DATA_MODEL et règles de disponibilité ; ajouter fixtures et tests de contrat hors ligne.
7. Marquer statut : unverified / documentation_reviewed / live_verified / adapter_tested ; noter versions et preuves. Si contrat indisponible, bloquer seulement le module concerné.

## MVP : séquence de validation
- Découverte géographique par coordonnées publiques et rayon 20 km (si API ne fournit pas rayon, emprise et Haversine).
- Contrôler pagination de stations, identifier formats BSS et vérifier le champ de dernière mesure.
- Pour chaque candidat retenu, récupérer une observation récente via chroniques_tr et vérifier au moins une fenêtre de sept jours si accessible ; ne pas se fier seulement à date_fin_mesure du référentiel.
- Vérifier tri décroissant, date/heure réelle et cohérence des unités de profondeur/altitude. L'exemple de requête code_bss + size=1 + sort=desc est une hypothèse à tester.
- Qualifier une station d'essai et documenter aquifère, distance, fraîcheur, référence verticale, limites ; ne pas figer une station personnelle.
- Documenter alternatives si chroniques_tr ou BDLISA indisponible ; pas de repli silencieux vers un autre aquifère ou une série historique.

## Politique de collecte
Session HTTP HA partagée, délai proposé 30 s à ajuster, limite de taille/pagination explicite, backoff borné et Retry-After ; pas de boucle agressive. Cadences proposées dans CONFIG_FLOW, sous réserve des limites. Pas d'API appelée pour module désactivé. Les erreurs d'authentification, limites, absence de données et erreurs de schéma restent distinctes.

Identification (#239) : chaque requête porte l'en-tête `User-Agent: HydroFrance/<version> (+https://github.com/nufnuf37/ha-hydrofrance)`. La version est lue dans `manifest.json`. La chaîne ne contient ni adresse, ni nom d'hôte, ni e-mail, et ne dépend pas de l'installation. Elle remplace, pour ces requêtes seulement, le User-Agent générique de la session HA partagée (`api/user_agent.py`, `JsonClient`).
## Fiche de preuve (à créer par source)
- Fournisseur / opération / statut de qualification
- Documentation et date de consultation ; licence et attribution
- URL expurgée et paramètres ; méthode ; authentification
- Réponse nominale et cas dégradés, chemins de fixtures
- Schéma vérifié, unités, dates, pagination, erreurs, quotas
- Mapping métier, tests, limitations, décision go/no-go


## API Géo — recherche de communes

Qualification du 3 décembre 2026 depuis DEV avec des données publiques. [Documentation officielle](https://geo.api.gouv.fr/decoupage-administratif/communes).

- `GET https://geo.api.gouv.fr/communes?nom=Tours&fields=nom,code,centre,codeDepartement&limit=2` a renvoyé Tours (`37261`, département `37`) et Saint-Julien-de-Toursac. Extrait pour Tours : `{"type":"Point","coordinates":[0.6949,47.3943]}`. Ordre : longitude, latitude.
- Avec `codePostal=37190` et une limite de trois, la réponse a listé Azay-le-Rideau (`37014`), Cheillé (`37067`) et Druye (`37099`). Le code postal public de test `00000` a renvoyé une liste vide.
- Une recherche propose jusqu’à 20 communes avec centre valide. Le choix reste explicite, y compris si un seul résultat est proposé. Une requête, délai de dix secondes. Les cas HTTP 429 et timeout reposent sur le transport partagé.


## Hub’Eau — recherche exacte par identifiant BSS

Qualification du 3 décembre 2026 depuis DEV. `GET https://hubeau.eaufrance.fr/api/v1/niveaux_nappes/stations?bss_id=BSS001HMAP&size=2&format=json` a renvoyé un résultat. Extrait public : `{"bss_id":"BSS001HMAP","code_bss":"04862X0003/FAEP","nom_commune":"Bourgueil","codes_bdlisa":["123AE05"]}`. Le même filtre avec `BSS000ZZZZ` a renvoyé `count: 0` et `data: []`. Le parcours refuse un résultat ambigu ou un identifiant différent. La télémétrie reste vérifiée via `chroniques_tr` avant création.
