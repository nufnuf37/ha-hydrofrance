# Géocodage inverse de commune — 4 décembre 2026

L’[API Découpage administratif](https://geo.api.gouv.fr/decoupage-administratif/communes) documente la recherche par latitude et longitude. Relecture HTTPS en JSON sur trois points publics. La requête est `GET https://geo.api.gouv.fr/communes?lat=<latitude>&lon=<longitude>&fields=code,nom,centre&format=json`.

| Point de référence | Latitude | Longitude | HTTP | Résultat |
|---|---:|---:|---:|---|
| Tours | 47.394 | 0.684 | 200 | Tours, `37261` ; centre `[0.6949, 47.3943]` |
| Point en mer | 46 | -4 | 200 | `[]` |
| Lille | 50.636 | 3.063 | 200 | Lille, `59350` ; centre `[3.0468, 50.6311]` |

Le code INSEE est une chaîne. Le résultat est une liste, avec un objet par correspondance. `centre.coordinates` est une paire longitude, latitude. Le centre retourné est un point de référence de la commune et peut différer du point envoyé. Le cas vide est une réponse valide. Les frontières administratives, les réponses multiples et l’utilisation avec BDLISA restent à qualifier. Ces requêtes de qualification n’utilisent aucune coordonnée du domicile et n’ajoutent aucun appel au parcours Home Assistant.

**English.** Three read-only public probes returned two single-commune matches and one empty result. The returned commune centre uses longitude, latitude. Boundary and multiple-match coverage still need verification.
