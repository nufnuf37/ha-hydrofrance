# Preuves — Vigicrues / Evidence — Vigicrues

Statut : `adapter_tested` pour le sous-ensemble décrit ci-dessous (#57). Les sondes ont été faites en lecture seule depuis un poste autorisé, le 17 décembre 2026 entre 00 h 41 et 00 h 46 UTC. Elles ne portent que sur des tronçons et des stations publics (la Loire à Tours, K490003010). L'adaptateur n'est branché sur aucun ConfigFlow ni aucune entité : il n'y a pas de recette HA DEV.

Status: `adapter_tested` for the subset below (#57). The read-only probes ran on 17 December 2026 between 00:41 and 00:46 UTC, on public sections and stations only. The adapter is not wired to any config flow or entity, so there is no HA DEV acceptance.

## Documentation officielle / Official documentation

- [Documentation de l'API Services v1.1](https://www.vigicrues.gouv.fr/services/v1.1), consultée le 17 décembre 2026. Elle décrit les routes `TerEntVigiCru.json`, `TronEntVigiCru.json`, `StaEntVigiCru.json`, `prevision.json`, `observations.json`, `observations.xml` et `InfoVigiCru.geojson`. Plusieurs rubriques restent marquées « TODO » ou « à définir » (stations non associées à un tronçon, liste des stations de prévision).
- Niveaux : [dictionnaire Sandre VIC 1](https://www.sandre.eaufrance.fr/ftp/documents/fr/ddd/vic/1/sandre_dictionnaire_VIC_1.pdf), § VI.25 : « 4 niveaux de vigilance crues classés du niveau de risque le plus faible au plus élevé (de 1 à 4) », pour les 24 heures suivant l'émission, selon la [nomenclature Sandre n° 837](https://api.sandre.eaufrance.fr/referentiels/v1/nsa/837.json), lue le 17 décembre 2026 : 1 Vert « Pas de vigilance particulière », 2 Jaune « Attention requise », 3 Orange « Grande vigilance », 4 Rouge « Vigilance absolue ». **Aucun code ne désigne une zone non couverte.**
- Publication : la page d'accueil annonce une « production de l'information au moins deux fois par jour, à 10h et 16h », en heure légale. Elle affichait le 17 décembre « bulletin d'information national publié le 16.12.2026 à 15h55 ».
- Licence : « Sauf mention contraire, tous les contenus de ce site sont sous licence etalab-2.0 » (pied de page du site et de la documentation). Le jeu [Vigilance crues — VIC](https://www.data.gouv.fr/datasets/vigilance-crues-vic) est publié sous Licence Ouverte 2.0. Attribution retenue : « Vigicrues — Service central Vigicrues, Licence Ouverte 2.0 ».
- Aucune authentification, aucun quota ni aucun en-tête de limite de débit. `InfoVigiCru.geojson` est servi avec `Cache-Control: max-age=120`.

Levels follow Sandre nomenclature 837 (1 green to 4 red); no code means "not covered". Bulletins are produced at least at 10:00 and 16:00 local time. Content is under the Etalab 2.0 open licence. No quota or authentication.

## Opérations vérifiées / Verified operations

Base : `https://www.vigicrues.gouv.fr/services`. Les chemins `v1.1/…` et `1/…` de la documentation répondent HTTP 302 (et `http://` répond 301) vers le chemin sans version, servi directement en HTTPS. Seul `prevision.json` n'existe que sous `v1.1/` (HTTP 404 sans version).

| Requête | Résultat | Fixture |
|---|---|---|
| `/InfoVigiCru.geojson` | HTTP 200 `application/json`, 1 088 849 octets ; `RefInfoVigiCru` « 16122026_16 », `DtHrInfoVigiCru` `2026-12-16T14:55:45+00:00` (15 h 55 heure légale, conforme au site) ; 348 tronçons, tous `NivInfViCr` 1 | `info_vigicru_excerpt.json` (3 tronçons, géométries retirées) |
| `/TronEntVigiCru.json` | HTTP 200, `count` 363 ; 15 tronçons absents du GeoJSON (Guyane GU1 à GU4, Isère AN16 et AN17, Sarre, Ill et Zorn SA2 à SA6 et SA11, Epte NO2, Eure NO50, Doubs RS31) | `troncons_list_excerpt.json` (AD1, GU1, LC195) |
| `/TronEntVigiCru.json?CdEntVigiCru=LC195&TypEntVigiCru=8` | HTTP 200 : Loire tourangelle, territoire 30, 4 stations dont K490003010 ; plusieurs champs valent « A renseigner obligatoirement » | `troncon_lc195.json` |
| `/TronEntVigiCru.json?CdEntVigiCru=ZZ9&TypEntVigiCru=8` | **HTTP 200** avec `[{"error_msg": "Problème dans l'exécution de la requête : tronçon", "code": 400}]` | `troncon_unknown.json` |
| `/StaEntVigiCru.json?CdEntVigiCru=Z999999999&TypEntVigiCru=7` | HTTP 200 avec `error_msg` « Code de station inconnu. » | — |
| `/TerEntVigiCru.json` | HTTP 200, 20 territoires (dont 973 Guyane et 999 National) | — |
| `/StaEntVigiCru.json` | HTTP 200, `count` 2 401, 1,7 Mo | — |
| `/StaEntVigiCru.json?CdEntVigiCru=K490003010&TypEntVigiCru=7` | HTTP 200 ; `StationPrevision` « t » et liens vers les flux d'observations et de prévisions | — |
| `/v1.1/prevision.json?CdEntVigiCru=K490003010&TypEntVigiCru=7&FormatDate=iso` | HTTP 200 : production `2026-12-16T10:13:37+01:00`, 38 échéances horaires jusqu'au 18/12 15 h (+01:00), tendances `ResMinPrev`, `ResMoyPrev`, `ResMaxPrev` en m | `prevision_k490003010_H.json` (extrait) |
| Même requête avec `GrdSimul=Q` | HTTP 200, débits en m³/s (204,86 au premier pas) | `prevision_k490003010_Q.json` (extrait) |
| Même requête sans `FormatDate=iso` | Dates en millisecondes JavaScript (1797412417000) | — |
| `/v1.1/prevision.json` pour K493000201 (station existante sans prévision) et Z999999999 | HTTP 200, `Prevs` vide, « Code de station inconnu », `code` 204 : **réponses identiques** | `prevision_no_forecast.json` |
| `/observations.json?CdStationHydro=K490003010&FormatDate=iso` | HTTP 302 vers `/observations.json/index.php?…`, puis HTTP 200 : 5 497 hauteurs en m du 8 novembre au 17 décembre 2026, pas de 5 et 60 min ; 1,14 m le 16/12 à 12 h UTC, égal aux 1 144 mm de Hub'Eau | — |

Les extraits ne retirent que des lignes (tronçons, échéances) et des géométries, signalés par `_features_total` et `_prevs_total`. Aucune valeur n'a été modifiée. Le 17 décembre, tous les tronçons étaient verts : les cas jaune, orange et rouge sont construits dans `tests/test_vigicrues.py` et marqués « synthetic ».

Excerpts only remove rows and geometries. On 17 December every section was green; yellow, orange and red cases are synthetic test cases.

## Sémantique / Semantics

- **Entités** : territoire (`TypEntVigiCru` 5), station (7), tronçon (8). Le GeoJSON utilise d'autres noms (`CdEntCru`, `TypEntCru`, `LbEntCru`, `NivInfViCr`) que les flux JSON (`CdEntVigiCru`…).
- **Couverture** : un tronçon du référentiel peut manquer du bulletin (15 cas le 17 décembre, dont la Guyane). Une zone sans tronçon n'a pas de niveau. HydroFrance considère ces cas comme inconnus, jamais comme verts.
- **Dates** : `DtHrInfoVigiCru` en UTC (`+00:00`) ; prévisions en heure légale avec décalage (`+01:00`) ; observations en UTC. Sans `FormatDate=iso`, les dates sont des millisecondes.
- **Observations et prévisions** : les observations Vigicrues proviennent de la même base PHyC que Hub'Eau Hydrométrie, en m et m³/s au lieu de mm et l/s. Les prévisions (tendances basse, centrale et haute, « 9, 5 et 1 chances sur 10 d'être dépassée ») n'existent que chez Vigicrues et pour les stations de prévision seulement.
- **Erreurs** : les codes inconnus reviennent en HTTP 200 avec un corps d'erreur ; seul le contenu permet de les reconnaître.

## Décision pour l'adaptateur / Adapter decision

- `api/vigicrues.py` lit le bulletin (`InfoVigiCru.geojson`, environ 1,1 Mo, sous la limite de 2 Mo du transport), le référentiel et le détail des tronçons (`TronEntVigiCru.json`, chemin sans version) et les prévisions (`v1.1/prevision.json`, `FormatDate=iso`). Il ne garde pas les géométries.
- Niveau d'un tronçon : `official` (1 à 4) seulement si trois conditions sont réunies. Le bulletin doit être daté (ISO 8601 strict, avec décalage) et ne pas dépasser l'heure de lecture de plus de dix minutes (tolérance d'horloge). Le niveau doit être un entier de la nomenclature 837. Enfin, il ne doit y avoir aucun doublon contradictoire, la casse des codes étant ignorée. Les niveaux ne sont lisibles que par `for_section()`. Sinon, le résultat est inconnu, avec la raison `not_covered`, `invalid_level`, `bulletin_undated` ou `bulletin_in_future`. **Jamais vert par défaut.**
- Un corps d'erreur en HTTP 200 lève `ApiResponseError`. Une prévision vide renvoie `None` seulement avec le code 204 et sans autre station ; l'API ne distingue pas « pas de prévision » de « station inconnue ». Les échéances écartées sont comptées dans `dropped` : sans date avec décalage, sans valeur centrale, avec une borne illisible ou mal ordonnées.
- Les observations restent fournies par Hub'Eau (phase 4) ; l'adaptateur ne lit pas `observations.json`, qui passe par une redirection non suivie par le transport. Un bulletin ancien reste `official` dans l'adaptateur : sa fraîcheur (au moins deux bulletins par jour), le polling et les entités relèvent de #59 ; la découverte des tronçons relève de #58.

Decision: a section level is official only for a dated, non-future bulletin with a valid code 1–4; otherwise unknown with a reason, never green. Error bodies served with HTTP 200 raise. Forecasts are a distinct type; observations stay with Hub'Eau.

## Tracés des tronçons (WFS du Sandre) / Section traces (Sandre WFS) — #58

Sondes en lecture seule du 17 décembre 2026, de 19 h 02 à 19 h 04 UTC, autour des seuls centres publics de commune renvoyés par API Géo (Tours 37261, Mende, Millau, Clermont-Ferrand, Aurillac, Digne-les-Bains, Monts-de-Randon). Aucune adresse ni position personnelle.

- Service : `https://services.sandre.eaufrance.fr/geo/vic`, WFS 2.0.0, couche `sa:TronEntVigiCru` (« Tronçons de vigilance crues - France entière »). Il est référencé comme ressource du jeu data.gouv [Vigilance crues — VIC](https://www.data.gouv.fr/datasets/vigilance-crues-vic), sous Licence Ouverte 2.0. Le GetCapabilities (HTTP 200) annonce le CRS par défaut `urn:ogc:def:crs:EPSG::4326` et les formats `application/json; subtype=geojson`, GML, CSV et shapefile.
- `OUTPUTFORMAT=application/json` est **refusé** : HTTP 400 et `ows:ExceptionReport` en XML (« 'application/json' is not a permitted output format »). Le format retenu est `application/json; subtype=geojson`.
- `BBOX` avec l'URN EPSG:4326 : ordre **latitude, longitude**. Les coordonnées renvoyées sont en **longitude, latitude**. Le filtre est appliqué par le serveur.
- Autour du centre public de Tours (boîte de 10 km) : HTTP 200, 65 703 octets, `numberMatched` 4 : LC195 « Loire tourangelle » (MultiLineString, 3 parties, 358 sommets), LC295 « Cher tourangeau » (LineString), LC185 et LC285. Propriétés utilisées : `CdEntVigiCru`, `LbEntVigiCru`, `TypEntVigiCru` (« 8 »). Le tracé est complet, pas découpé à la boîte. Fixture : `tests/fixtures/sandre_vic/troncons_tours_bbox.json`, réponse non modifiée.
- Autour du centre public d'Aurillac : `numberMatched` 0, `features` vide, comme Monts-de-Randon et Digne-les-Bains. C'est le cas réel « hors couverture » : fixture `troncons_aurillac_bbox.json`. Mende (1 tronçon, 89 Ko), Millau (2, 166 Ko) et Clermont-Ferrand (1, 47 Ko) restent sous la limite de 2 Mo du transport.
- `RESULTTYPE=hits` : 337 tronçons, pour la couche « France entière » comme pour `_FXX` (métropole). Le même jour, le référentiel Vigicrues en compte 363 et le bulletin 348. Un tronçon du référentiel peut donc n'avoir aucun tracé au Sandre.

Le même jour, de 18 h 59 à 19 h 07 UTC au moins, **toutes** les routes `https://www.vigicrues.gouv.fr/services/…` (avec ou sans `v1.1/`) répondaient HTTP 302 vers la page d'accueil. Celle-ci affichait « Vigicrues dégradé » et « Attention message de maintenance ». À 23 h 31 et 23 h 39 UTC, `TronEntVigiCru.json`, `1/InfoVigiCru.geojson` et `vigicrues.geojson` répondaient encore HTTP 302 vers l'accueil, qui répondait HTTP 200 : à 23 h 39 UTC, la fin de la maintenance n'était pas constatée. Le transport ne suit pas les redirections : ce cas lève `ApiResponseError`, jamais une donnée.

Décision (#58) : `api/sandre_vic.py` lit les tracés d'une boîte et ne les garde que le temps de calculer une distance. `vigilance_sections.py` propose les tronçons dont le tracé passe à 10 km ou moins du centre public de la commune, triés par distance au tracé et jamais à une station. Seuls les tronçons présents dans le référentiel Vigicrues sont proposés. Rien n'est choisi d'office, et un code peut être saisi à la main. Une page incomplète (`numberMatched` différent du nombre d'objets), un code en double, un tracé illisible ou une réponse XML ne sont jamais proposés.

Read-only probes on public commune centres only. The Sandre WFS serves section traces filtered by a server-side bounding box (GeoJSON output only with `subtype=geojson`; latitude-first box, longitude-first coordinates). It lists 337 sections, against 363 in the Vigicrues reference list and 348 in the bulletin. On 17 December 2026, between 18:59 and 19:07 UTC, every Vigicrues service route redirected to the home page (maintenance); three tested routes still did at 23:31 and 23:39 UTC. Candidates are ranked by distance to the official trace, never to a station, filtered by the Vigicrues reference list, and never selected automatically.

## Fin de la maintenance / End of maintenance — #59

Sondes en lecture seule du 18 décembre 2026, de 19 h 52 à 19 h 53 UTC. Un dernier relevé du 17 décembre à 23 h 50 UTC répondait encore HTTP 302 sur les trois routes.

- `TronEntVigiCru.json` : HTTP 200, `count` 363, `DateHeureCreationFichier` `2026-12-18T19:52:45+00:00`. Les noms des tronçons proches de Tours sont confirmés tels que le Sandre les donnait : LC185 « Loire blaisoise », LC285 « Cher dans le Val de Cher », LC295 « Cher tourangeau ». Les tests ne les marquent plus « synthetic ».
- `InfoVigiCru.geojson` : HTTP 200, 1 088 849 octets, `Cache-Control: max-age=120` ; `RefInfoVigiCru` « 18122026_16 », `DtHrInfoVigiCru` `2026-12-18T14:55:36+00:00` (15 h 55 heure légale) ; 348 tronçons, tous `NivInfViCr` 1. Mêmes champs que le 17 décembre : le contrat lu par l'adaptateur n'a pas changé.
- `1/InfoVigiCru.geojson` répond HTTP 302 vers le chemin sans version, puis HTTP 200 ; `vigicrues.geojson` répond HTTP 404 (route non documentée, non utilisée).
- Tous les tronçons étaient encore verts : les cas jaune, orange et rouge des tests de #59 restent « synthetic ».

Read-only probes on 18 December 2026, 19:52–19:53 UTC: the service routes answer HTTP 200 again. The bulletin contract is unchanged (reference 18122026_16, 348 sections, all green) and the reference-list names of LC185, LC285 and LC295 match the Sandre names, so they are no longer synthetic.
