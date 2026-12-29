# Preuves — Hub’Eau Hydrométrie v2 / Evidence — Hub’Eau Hydrometry v2

Statut : `live_verified` pour le sous-ensemble décrit ci-dessous ; adaptateur à tester (#47, #49). Lecture seule depuis un poste autorisé le 16 décembre 2026, vers 12 h 45 UTC, autour du point public de référence de Tours. Aucune coordonnée personnelle.

Status: `live_verified` for the subset below; adapter still to be tested (#47, #49). Read-only probes on 16 December 2026 around 12:45 UTC, public reference point Tours.

## Documentation officielle / Official documentation

- [Page de l’API](https://hubeau.eaufrance.fr/page/api-hydrometrie), consultée le 16 décembre 2026, et [Swagger](https://hubeau.eaufrance.fr/api/v2/hydrometrie/api-docs), `api_version` 2.0.1 dans chaque réponse. La v2 date du 15 octobre 2024 d’après le changelog.
- Citation de la page : « mm pour les hauteurs d’eau (diviser par 1000 pour convertir en mètres) ; l/s pour les débits (diviser par 1000 pour convertir en m3/s) ». Les dates sont en UTC au format ISO 8601.
- Citation : « L’API est mise à jour à partir de la plateforme PHyC toutes les 5 minutes et maintient un historique d’un mois. » Les observations sont produites « toutes les 5 à 60 minutes » selon la station.
- Licence : les [conditions générales Hub’Eau](https://hubeau.eaufrance.fr/page/conditions-generales) (§ 5.1.3, consultées le 16 décembre 2026) placent la réutilisation des jeux de données sous la [Licence Ouverte Etalab](https://www.etalab.gouv.fr/licence-ouverte-open-licence), y compris commerciale, avec obligation de citer l’auteur. Les éditeurs nommés sont l’OFB, le Service central Vigicrues (SCV, ex-SCHAPI) et le BRGM. Attribution retenue : « Hub’Eau – Service central Vigicrues (PHyC), Licence Ouverte ».
- Le § 5.2.2 demande de filtrer les requêtes (station, dates, champs) et de privilégier la compression ; pour un jeu complet, il renvoie aux exports en masse de l’[Hydroportail](https://hydro.eaufrance.fr).
- Aucun quota publié ; le code 429 n’est pas documenté. Le transport partagé conserve sa gestion de Retry-After.

The page states heights in mm and discharges in l/s, UTC ISO 8601 dates, a 5-minute refresh and a one-month history. Data are reusable under the Etalab Open Licence with attribution (Hub’Eau terms § 5.1.3). No quota was found.

## Opérations vérifiées / Verified operations

Base : `https://hubeau.eaufrance.fr/api/v2/hydrometrie`.

| Requête | Résultat | Fixture |
|---|---|---|
| `/referentiel/stations?bbox=0.4166,47.213,0.9514,47.575&size=100` | HTTP 200, `count` 25, `next` nul, 39 champs par ligne | `stations_tours_bbox.json` (5 lignes) |
| `/referentiel/sites?bbox=…` (même emprise) | HTTP 200, `count` 41, `grandeur_hydro` « Q » au niveau du site | — |
| `/referentiel/stations?code_station=K490003010` | HTTP 200, une ligne : Loire à Tours – Pont Mirabeau, commune 37261, type `STD` | — |
| `/referentiel/stations?libelle_cours_eau=la Loire&en_service=true` | HTTP 206, `count` 76 sur tout le cours d’eau | — |
| `/observations_tr?code_entite=K490003010&size=6&sort=desc` | HTTP 206, H et Q entrelacés au même `date_obs` | `observations_tr_loire_desc.json` |
| `/observations_tr?code_entite=K493000201&size=4&sort=desc` | HTTP 206, hauteur seule ; avec `grandeur_hydro=Q`, HTTP 200 et `count` 0 | `observations_tr_choisille_h_only.json` |
| `/observations_tr?code_entite=K493000202` (station débitmétrique en service) | HTTP 200, `count` 0 | `observations_tr_empty.json` |
| `/observations_tr?code_entite=K490003101` (station fermée) et `Z999999999` | HTTP 200, `count` 0 : réponse identique pour une station fermée et un code inexistant | — |
| `/observations_tr?…&grandeur_hydro=H&sort=asc&size=3` | HTTP 206, plus ancien point le 16 novembre 2026 : pas irrégulier, « Expertisée », « Bonne », « Pré-validée » | `observations_tr_prevalidated_asc.json` |
| `/observations_tr?…&date_debut_obs=2026-12-15T11:00:00Z&date_fin_obs=2026-12-15T12:00:00Z` | HTTP 200, 13 points au pas de 5 min : **les deux bornes sont incluses** | — |
| `/observations_tr?…&size=30000` | HTTP 400 `ValidatePageSize` « size must be less than or equal to 20000 » | `error_size_limit.json` |
| `/observations_tr?…&grandeur_hydro=X` | HTTP 400, valeurs possibles « H or Q or H,Q » | — |
| `/observations_tr?…&timestep=60` | HTTP 200, 690 lignes horaires ; l’ordre demandé n’est pas respecté | — |
| `/observations_tr?code_entite=…&grandeur_hydro=H,Q&date_debut_obs=<now−26h>&sort=desc&size=1000` (script `api_validation.py`, 13 h 05 UTC) | HTTP 200 sans page suivante : 305 ko (Loire), 315 ko (Cher), 158 ko (Choisille, H seule) | — |
| `/obs_elab?code_entite=K490003010&grandeur_hydro_elab=QmnJ` | HTTP 206, 11 307 débits moyens journaliers depuis 1996, « Donnée validée » | — |

Toutes les réponses JSON utilisent l’enveloppe `count`, `first`, `prev`, `next`, `api_version`, `data`. HTTP 206 signale une page suivante.

## Sémantique / Semantics

- **Station et site** : une station (`code_station`, 10 caractères) appartient à un site (`code_site`, 8 caractères). `observations_tr` filtré sur un code de site renvoie aussi des débits de site avec `code_station` nul. HydroFrance interroge par code de station et rejette toute ligne d’une autre station.
- **Grandeurs** : `grandeur_hydro` vaut `H` (hauteur, mm) ou `Q` (débit, l/s). Normalisation proposée : H en m (÷ 1000), Q en m³/s (÷ 1000). Exemple Loire à Tours le 16/12 à 12 h UTC : H 1144 mm = 1,144 m ; Q 196 000 l/s = 196 m³/s.
- **Méthode** : H « Mesurée » (0), Q « Calculée » (8) par courbe de tarage ; points expertisés « Expertisée ».
- **Qualité** : `code_qualification_obs` 16 « Non qualifiée » sur les données récentes, « Bonne » après expertise ; `code_statut` 4 « Brute », puis « Pré-validée ». Les valeurs récentes sont donc susceptibles d’être révisées dans la fenêtre d’un mois.
- **Cadence** : 5 min sur les stations observées ; dernières données de la Loire à 12 h 00 et du Cher à 12 h 45 lors de la même requête. Le retard varie selon la station.
- **Absence** : une station sans débit ne renvoie aucune ligne Q (aucune valeur nulle ni zéro). Une réponse vide ne distingue pas station fermée, station sans télémétrie et code inconnu ; le référentiel (`en_service`, `date_fermeture_station`) est la seule indication.
- **Hauteurs négatives** : la hauteur est relative au zéro de l’échelle (`code_systeme_alti_serie` 31 observé). Une valeur négative est valide et ne doit pas être rejetée. Exemple réel du 24/12/2026 (#247) : la Loire à Ville-Exemple (Z990000001) à −1 223 mm le 23/12 à 23 h 55 UTC. Le référentiel des stations publie l’altitude du zéro (`altitude_ref_alti_station` 34,509, `code_systeme_alti_site` 3) ; le ruisseau à Ville-Exemple (Z990000101) ne la publie pas (null). La table des codes de `code_systeme_alti_site` n’a pas été trouvée dans la documentation Hub’Eau ni Sandre : HydroFrance expose le code brut. Fixtures `stations_example.json` et `observations_tr_example_7d_window.json`.
- **Pagination** : par curseur opaque (`cursor=` dans `next`), lecture séquentielle. HydroFrance ne suit pas le lien `next` : il construit ses requêtes bornées par dates et taille.

## Décision pour l’adaptateur / Adapter decision

- Dernière observation : une requête par station, `grandeur_hydro=H,Q`, `sort=desc`, fenêtre `date_debut_obs` de 26 h, `size` borné (≤ 1000). Elle sert aussi à la variation sur 24 h, sans second appel. Environ 600 lignes à 5 min, sous la limite de 2 Mo du transport.
- Cadence par défaut proposée : 30 min (bornes 15–1 440 min) ; la source se met à jour toutes les 5 min, la collecte principale coûte un appel par station, plus une petite requête pour la variation sur 7 jours à chaque nouvelle hauteur (#247).
- Les points d’une même grandeur gardent leur propre horodatage : H et Q ne sont pas supposés simultanés.
- Variation sur 7 jours (#247) : une seconde requête bornée, `grandeur_hydro=H`, `date_debut_obs` et `date_fin_obs` à ± 30 min de l’instant visé, `size` ≤ 150. Vérifié le 24/12/2026 : 13 lignes à 5 min. Une fenêtre tronquée (`next` ou `count` supérieur) ne donne aucune référence. La fenêtre temps réel d’environ un mois couvre ces 7 jours.
- `obs_elab` et l’historique au-delà d’un mois relèvent de la phase 7 et ne sont pas utilisés par la collecte temps réel.

Decision: one bounded request per station (`grandeur_hydro=H,Q`, 26-hour window, descending) feeds both the latest values and the 24-hour change. H and Q keep separate timestamps. Default polling 30 minutes.

## Débits journaliers `obs_elab` (#242) — 29 décembre 2026

Lecture seule vers 11 h UTC, `api_version` 2.1.0, station publique K683002001.

- `grandeur_hydro_elab=QmnJ` sans dates : HTTP 200 en 2,2 s, 12 666 débits moyens journaliers du 2 septembre 1985 au 28 décembre 2026, en l/s. Le débit de la veille est donc publié le lendemain.
- `fields` réduit les colonnes ; `size=20000` est accepté. Avec statut et qualification, la réponse pèse 1,28 Mo. L’adaptateur ne demande que la station, la date et le débit.
- Statuts observés : 16 « Donnée validée » (11 600), 12 (963), 8 « Donnée corrigée » (92), 4 (9). Deux lignes n’ont pas de statut. Une même date peut donc être révisée ensuite, d’où la relecture mensuelle.
- Adaptateur : `daily_flows`, une requête bornée par dates et par 12 000 lignes ; une page suivante est une erreur, une valeur absente reste absente, un jour publié deux fois avec des valeurs différentes est écarté.
- Non qualifié : statistiques officielles de l’Hydroportail (module, QMNA5) et seuils d’arrêtés sécheresse par station. Non utilisés.

## Limites / Limits

- Une seule campagne, depuis un poste ; pas de mesure de quota ni de comportement en cas de 429 ou de timeout.
- Pas d’exemple réel de station d’outre-mer. Libellés de `code_systeme_alti_site` non qualifiés.
- Le comportement des révisions (passage de « Brute » à « Pré-validée ») est observé sur un point, pas qualifié.
