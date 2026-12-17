# Géocodage inverse de commune — 4 décembre 2026

L’[API Découpage administratif](https://geo.api.gouv.fr/decoupage-administratif/communes) documente la recherche par latitude et longitude. Relecture HTTPS en JSON sur trois points publics. La requête est `GET https://geo.api.gouv.fr/communes?lat=<latitude>&lon=<longitude>&fields=code,nom,centre&format=json`.

| Point de référence | Latitude | Longitude | HTTP | Résultat |
|---|---:|---:|---:|---|
| Tours | 47.394 | 0.684 | 200 | Tours, `37261` ; centre `[0.6949, 47.3943]` |
| Point en mer | 46 | -4 | 200 | `[]` |
| Lille | 50.636 | 3.063 | 200 | Lille, `59350` ; centre `[3.0468, 50.6311]` |

Le code INSEE est une chaîne. Le résultat est une liste, avec un objet par correspondance. `centre.coordinates` est une paire longitude, latitude. Le centre retourné est un point de référence de la commune et peut différer du point envoyé. Le cas vide est une réponse valide. Les réponses multiples et la précision de la limite administrative restent à qualifier. Ces requêtes de qualification n’utilisent aucune coordonnée du domicile et n’ajoutent aucun appel au parcours Home Assistant.

**English.** Three read-only public probes returned two single-commune matches and one empty result. The returned commune centre uses longitude, latitude. Boundary and multiple-match coverage still need verification.

### Frontière franco-allemande

Le même appel a renvoyé Strasbourg (`67482`) au point public `lat=48.5709&lon=7.7925`, et une liste vide au point `lat=48.5737&lon=7.8123` côté Kehl. Les deux réponses sont HTTP 200. Le centre retourné pour Strasbourg était `[7.7621, 48.5691]`. Ce contrôle fixe deux points de part et d’autre de la frontière et ne mesure pas la précision de son tracé. Voir la [comparaison BDLISA](BDLISA_EVIDENCE.md#frontière-franco-allemande).

### Commune par code et centre public / Commune by code and public centre — 17 décembre 2026

Pour #54, deux opérations documentées sont lues en lecture seule, sur des points publics :

| Requête | Heure UTC | HTTP | Résultat |
|---|---|---:|---|
| `GET /communes/32013?fields=nom,code,centre,codeDepartement&format=json` | 10:17 | 200 | Auch, `32013`, département `32`, centre `[0.5673, 43.6602]` |
| `GET /communes/99999?fields=…` | 10:24 | 404 | `Not Found` (deux essais précédents sans réponse, délai dépassé) |
| `GET /communes?lat=43.6602&lon=0.5673&fields=…` | 10:24 | 200 | **Duran**, `32117`, et non Auch |

Le centre public renvoyé pour Auch se trouve dans la commune voisine de Duran. Le centre d'une commune n'est donc pas forcément à l'intérieur de celle-ci. Le parcours des restrictions l'indique quand il propose ce centre après un 409, et il vérifie que le domicile est bien dans la commune avant de l'utiliser. Un code inconnu (404) est lu comme une absence, et non comme une erreur de transport.

The public centre returned for Auch lies in the neighbouring commune of Duran: a commune centre may fall outside the commune. An unknown code returns 404.
