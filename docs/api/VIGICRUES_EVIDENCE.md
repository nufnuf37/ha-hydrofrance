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
