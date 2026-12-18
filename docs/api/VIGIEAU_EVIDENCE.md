# Preuves — API VigiEau / Evidence — VigiEau API

Statut : `adapter_tested` pour le sous-ensemble décrit ci-dessous (#53). Les sondes ont été faites en lecture seule depuis un poste autorisé, le 17 décembre 2026 entre 00 h 35 et 00 h 39 UTC. Elles n'ont porté que sur des codes INSEE de communes publiques et sur le centre public d'Auch donné par l'API Géo. Aucune adresse ni coordonnée personnelle n'a été utilisée. L'adaptateur n'est branché sur aucun ConfigFlow ni aucune entité : il n'y a pas de recette HA DEV.

Status: `adapter_tested` for the subset below (#53). The read-only probes ran on 17 December 2026 between 00:35 and 00:39 UTC. They used only public INSEE commune codes and the public API Géo centre of Auch. The adapter is not wired to any config flow or entity, so there is no HA DEV acceptance.

## Documentation officielle / Official documentation

- [Fiche data.gouv.fr de l'API](https://www.data.gouv.fr/dataservices/api-vigieau), consultée le 17 décembre 2026. Producteur : Ministère de la Transition écologique. URL de base déclarée : `https://api.vigieau.beta.gouv.fr`. La fiche ne déclare ni licence, ni limite de débit, ni authentification.
- Spécification OpenAPI 3.0.0 « API VigiEau » version 0.1, servie par Swagger UI (`/swagger/swagger-ui-init.js` sur les deux hôtes, HTTP 200). [README du dépôt MTES-MCT/vigieau-api](https://github.com/MTES-MCT/vigieau-api) : exemples sur `https://api.vigieau.gouv.fr/api/zones`.
- Les deux hôtes répondent à l'identique. HydroFrance retient `api.vigieau.gouv.fr` (HTTPS, HSTS), cité par le dépôt officiel.
- Licence des données : le jeu [Donnée Sécheresse — VigiEau](https://www.data.gouv.fr/datasets/donnee-secheresse-vigieau) est publié sous `lov2` (Licence Ouverte 2.0) par le Ministère de la Transition écologique, avec une fréquence `daily` (métadonnées de l'API data.gouv.fr lues le 17 décembre 2026). L'API elle-même n'a pas de licence publiée. Attribution retenue : « VigiEau — Ministère de la Transition écologique, Licence Ouverte 2.0 ».
- Quotas : aucun n'est publié. Chaque réponse porte `X-RateLimit-Limit: 300`, `X-RateLimit-Remaining` et `X-RateLimit-Reset: 1`. La fenêtre n'est pas documentée. Le transport partagé gère déjà 429 et Retry-After.

The data.gouv.fr dataset is under Licence Ouverte 2.0 (Ministry of Ecological Transition, daily). No API licence, quota or authentication is published; responses carry `X-RateLimit-Limit: 300` with an undocumented window.

## Opérations vérifiées / Verified operations

Base : `https://api.vigieau.gouv.fr/api`. Toutes les réponses sont en `application/json; charset=utf-8`.

| Requête | Résultat | Fixture |
|---|---|---|
| `/zones?commune=37261&profil=particulier&zoneType=AEP` (Tours, v1) | HTTP 200, `[]` | — |
| `/zones?commune=99999` (commune inexistante, v1) | HTTP 200, `[]` : **identique à une commune sans restriction** | — |
| `/zones?commune=32013&profil=particulier&zoneType=SUP` (Auch, v1) | HTTP 409 | — |
| `/zones/v2?commune=37261` (Tours) | HTTP 200, `zones` vide ; `confirmed_none` pour AEP, SUP et SOU, avec `asOf` et `sourceRevision` | `zones_v2_tours_confirmed_none.json` |
| `/zones/v2?commune=82121` (Montauban, département 82 sous arrêté) | HTTP 200, `confirmed_none` pour les trois types : la commune n'est pas dans une zone en vigueur | — |
| `/zones/v2?commune=35238&profil=particulier` (Rennes) | HTTP 200, une zone par type, `alerte_renforcee` ; 12, 11 et 9 usages pour le profil | `zones_v2_rennes_particulier.json` (extrait) |
| `/zones/v2?commune=35238` sans profil | HTTP 200, 26, 24 et 24 usages : tous les profils | — |
| `/zones/v2?lat=43.6602&lon=0.5673&profil=particulier` (centre public d'Auch) | HTTP 200 : AEP et SUP `crise`, SOU `unavailable` | `zones_v2_auch_centre_point.json` (extrait) |
| `/zones/v2` sans profil, au centre puis à la mairie d'Auch (API Géo) | HTTP 200, réponses identiques (12 604 octets) | — |
| `/zones/v2?commune=32013&profil=particulier` (Auch) | HTTP 409 `ZONE_LOCATION_AMBIGUOUS`, `zoneTypes: ["SUP"]` | `zones_v2_auch_commune_409.json` |
| `/zones/v2?commune=97411&profil=particulier` (Saint-Denis, La Réunion) | HTTP 200, trois zones ; `dateFinValidite` nul | `zones_v2_saint_denis_reunion.json` (extrait) |
| `/zones/v2?commune=99999` et `commune=abc` | HTTP 200, `zones` vide, les trois types `unavailable`, `asOf` nul | `zones_v2_unknown_commune.json` |
| `/zones/v2?lon=0&lat=0` (en mer) | HTTP 200, `unavailable`, `sourceRevision` nul | — |
| `/zones/v2?lon=2.35&lat=91` | HTTP 400 « lat must be a latitude string or number » | — |
| `/zones/v2` sans paramètre | HTTP 400 « Les paramètres lon/lat ou commune sont requis. » | — |
| `/zones/v2?commune=35238&profil=foo` | HTTP 200, zones présentes mais **`usages` vides** | — |
| `/zones/v2?commune=35238&zoneType=XXX` | HTTP 200, `zones` vide mais disponibilité `available` | — |
| `/zones/publication` | HTTP 200 : révision 764, `sourceRevision` 169568, 813 zones, URL GeoJSON et PMTiles avec empreinte | — |
| `/arretes_restrictions` sans date | HTTP 200, `[]` | — |
| `/arretes_restrictions?date=2026-12-17` | HTTP 200, 67 arrêtés `publie`, tous niveaux, dont 971, 972 et 974 | — |
| `/departements` et `/departements?date=2026-12-17` | HTTP 404 « Date non disponible. » | — |
| `/zones/v2?commune=35238&profil=particulier` (Rennes), 09 h 35 UTC | HTTP 200, réponse complète : 12, 11 et 9 usages (SUP, SOU, AEP), dont arrosage, piscines et lavage | `zones_v2_rennes_particulier_full.json` |
| `/zones/v2?lat=43.6602&lon=0.5673&profil=particulier` (centre public d'Auch), 09 h 35 UTC | HTTP 200, réponse complète : AEP 12 et SUP 16 usages en `crise`, SOU `unavailable` | `zones_v2_auch_centre_point_full.json` |
| `/zones/v2?commune=97411&profil=particulier` (Saint-Denis), 09 h 35 UTC | HTTP 200, réponse complète : 10, 11 et 11 usages ; textes « Autorisation… » et « Pas de limitation sauf arrêté municipal spécifique » | `zones_v2_saint_denis_reunion_full.json` |

Les trois réponses complètes (`*_full.json`, 17 décembre 2026 à 09 h 35 UTC, même protocole en lecture seule) servent aux permissions par usage de #56 ([RESTRICTIONS.md](../RESTRICTIONS.md)) ; elles n'ont pas été modifiées. Une première sonde de relevé des textes, à 09 h 17 UTC, a aussi lu Rennes sans profil. Les extraits ne gardent que quelques usages par zone ; `_usages_total` conserve le nombre réel. Aucune valeur n'a été modifiée. Les cas construits dans `tests/test_vigieau.py` sont marqués « synthetic ».

Three complete, unmodified responses (`*_full.json`, 17 December 2026 09:35 UTC) back the per-use permissions of #56. The fixtures are unmodified excerpts (uses cut, with `_usages_total` keeping the real count). Cases built in the test module are marked synthetic.

## Sémantique / Semantics

- **Localisation** : `commune` (code INSEE) ou `lat`/`lon` (WGS-84). Une commune couverte par plusieurs zones d'un même type renvoie 409. Le point résout cette ambiguïté, mais il transmet une position plus précise : depuis #54, le parcours ne l'utilise qu'après un 409, au choix de l'utilisateur ([CONFIG_FLOW.md](../CONFIG_FLOW.md#restrictions-deau--water-restrictions)). Aucune requête par adresse n'a été faite.
- **Profils** : `particulier`, `entreprise`, `collectivite`, `exploitation`. Le profil filtre les usages selon les drapeaux `concerneParticulier`, `concerneEntreprise`, `concerneCollectivite` et `concerneExploitation`. Un profil inconnu n'est pas rejeté : il vide les usages.
- **Origine de l'eau** : `type` vaut `AEP` (eau potable), `SUP` (eaux superficielles) ou `SOU` (eaux souterraines). L'API ne dit pas quelle ressource alimente un point : un puits privé relève de SOU, le réseau public d'AEP. Ce choix revient à l'utilisateur (#54).
- **Niveaux** : `vigilance`, `alerte`, `alerte_renforcee`, `crise`. Une zone de niveau élevé peut contenir un usage « Pas de limitation sauf arrêté spécifique » : le niveau de zone ne qualifie pas chaque usage.
- **Usages** : `thematique` (Arroser, Nettoyer, Remplir ou vidanger, Irriguer, Prélever…), `nom` et `description`. **Les conditions, horaires et exceptions n'existent qu'en texte libre** (« Interdit, sauf de 20 h à 8 h… »). Aucun champ structuré ne porte d'horaire. #56 garde le texte et ne le réduit pas à un booléen : voir [RESTRICTIONS.md](../RESTRICTIONS.md).
- **Arrêtés** : `arrete.dateDebutValidite` et `dateFinValidite` à minuit UTC (`…T00:00:00.000Z`), lus comme des dates calendaires. `dateFinValidite` peut être nul (arrêté sans fin). Les champs `cheminFichier` et `cheminFichierArreteCadre` donnent l'URL des PDF officiels. Relevé du 18/12/2026 à 11:12 UTC (`/api/zones/departement/{dep}`, lecture seule) : 10 départements répondent (01, 29, 31, 32, 35, 59, 63, 75, 971, 974 ; 13, 2A, 37, 44 et 67 en 404), 225 zones et 450 liens, tous en `https` sur `regleau.s3.gra.perf.cloud.ovh.net`, sans port, requête ni fragment. Depuis #203, seul un lien `https` sur cet hôte est exposé ; tout autre lien devient absent (`approved_link`, `DOCUMENT_HOSTS`).
- **Disponibilité** (`availability`, propre à la v2) : `confirmed_none`, `available` ou `unavailable` **par type d'eau**, avec `asOf` (ISO 8601 UTC) et `sourceRevision`. `officialUrl` est toujours nul dans les réponses observées.
- **Couverture** : métropole et outre-mer (arrêtés 971, 972 et 974 en vigueur, réponse réelle à Saint-Denis). En mer et pour une commune inconnue, la réponse est `unavailable`.

## Décision pour l'adaptateur / Adapter decision

- `api/vigieau.py` n'utilise que `GET /api/zones/v2`. La v1 ne distingue pas une commune inconnue d'une commune sans restriction.
- Une requête par lieu, sans `zoneType` ; les types demandés sont évalués localement. Le profil et les types sont validés avant tout appel, car l'API accepte silencieusement des valeurs inconnues.
- Résultat par type : `restricted`, `no_restriction_confirmed` ou `unknown`, avec une raison. Seul un `confirmed_none` sans zone donne `no_restriction_confirmed`, à trois conditions : un `asOf` daté au plus dix minutes après la lecture, une `sourceRevision` présente et aucune zone inclassable dans la réponse. Les cas `unavailable`, statut inconnu, disponibilité absente, `available` sans zone, plusieurs zones, zone invalide, niveau inconnu et 409 donnent `unknown`. Les autres codes HTTP, les réponses invalides et les erreurs de transport lèvent une exception. **Aucun de ces cas ne vaut autorisation.**
- Une date d'arrêté illisible reste absente. `open_ended` n'est vrai que si la source envoie explicitement une fin nulle. `uses_complete` est faux si la liste d'usages manque ou contient des entrées illisibles. Les identifiants booléens sont refusés.
- Le transport partagé accepte HTTP 206, qui sert à la pagination Hub'Eau. VigiEau n'a jamais renvoyé ce code, et un corps tronqué échoue au décodage JSON.
- Les dates d'arrêté sont restituées sans jugement de validité. La gestion des arrêtés futurs ou expirés, le polling de 6 h et les entités relèvent de #55 ; les permissions par usage relèvent de #56.

Decision: only `/zones/v2` is used; profile and water types are validated client-side; each water type resolves to `restricted`, `no_restriction_confirmed` (only a `confirmed_none` without zone, with an `asOf` no later than ten minutes after the read, a source revision and no unclassifiable zone) or `unknown`. Unreadable dates stay absent and are distinguished from an explicit open end; incomplete use lists are flagged. A 409 is unknown; other HTTP and transport errors raise. Nothing unknown becomes an authorisation.

## Thématiques / Themes

La [spécification OpenAPI](https://api.vigieau.gouv.fr/swagger/swagger-ui-init.js), relue le 17 décembre 2026 à 10 h 09 UTC, n'expose aucune liste de thématiques. Ses opérations : `/api/zones`, `/api/zones/v2`, `/api/zones/publication`, `/api/zones/{id}`, `/api/zones/departement/{depCode}`, `/api/departements`, `/api/arretes_restrictions` et `/api/health/*`. Une commune sans restriction ne renvoie aucun usage.

Relevé du 17 décembre 2026, de 10 h 14 à 10 h 15 UTC, en lecture seule et sans aucun lieu : `/api/arretes_restrictions?date=2026-12-17` (HTTP 200, 68 arrêtés, 40 départements), puis `/api/zones/departement/{code}` pour chacun, à une seconde d'intervalle. Les 40 réponses sont en HTTP 200 : 814 zones et 17 713 usages, **tous** avec une thématique. Il y en a 14 : Abreuver, Activités économiques, Alimenter des fontaines et autres usages de loisirs, Arroser, ICPE, Installations de production d'électricité, Irriguer, Nettoyer, Ouvrages hydrauliques, Prélever, Rejeter, Remplir ou vidanger, Sécurité incendie, Travaux et activités en cours d'eau. Chacune concerne les quatre profils et les trois types d'eau ; un filtre par profil n'apporterait donc rien. La fixture `themes_catalogue_20261217.json` ne garde que ces comptes agrégés, sans zone, commune ni coordonnée.

Les noms d'usages diffèrent entièrement d'un département à l'autre (Auch, Rennes, Saint-Denis) : le parcours #54 ne propose que des thématiques. Il y ajoute celles de l'arrêté en vigueur au lieu, pour qu'une thématique nouvelle reste sélectionnable.

The OpenAPI spec (read 17 December 2026, 10:09 UTC) has no theme list. A read-only survey of every department under order (10:14–10:15 UTC, 40 departments, 814 zones, 17,713 uses, all themed) found 14 themes, each concerning all four profiles and all three water types. The fixture keeps aggregated counts only. Use names vary between orders, so #54 offers themes only.
