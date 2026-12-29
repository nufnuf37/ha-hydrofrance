# Evidence — Hub’Eau, 3 décembre 2026
Run: https://github.com/nufnuf37/ha-hydrofrance/actions/runs/46997909780 . Public reference point Tours. API Géo returned Tours 37261, HTTP 200. Stations bbox=0.416632,47.213005,0.951368,47.574995 returned 17 rows, HTTP 200, next absent. Station fields code_bss, bss_id, geometry, x/y, codes_bdlisa (nullable list), date_fin_mesure. Coordinate reference and pagination beyond one page still to qualify.
chroniques_tr returned HTTP 206 with three rows per request; both code_bss and bss_id selected BSS001FHPZ in observed first row. Other observed IDs BSS001FJZJ and BSS001FJZE. Fields date_mesure (ISO UTC), timestamp_mesure (integer, scale not yet verified), profondeur_nappe and niveau_eau_ngf (float), altitude_repere and altitude_station (float). Samples: BSS001FHPZ 60.595 m at 2026-12-01T23:00:00Z; BSS001FJZJ 15.197 m at 2026-12-02T06:00:00Z; BSS001FJZE 65.339 m at 2026-12-02T04:00:00Z. All first observations <48 h at run time. Exact descending order across pages, units/reference documentation, nulls and corrections require further qualification.
BDLISA WPS HTTPS returned SSL unexpected EOF on both calls. No insecure fallback. Station aquifer identifiers do not establish aquifers beneath a home. UDI query timed out at 25 s; ARS query skipped. Retry in separate campaign. #19 remains partial; evidence is not a full contract certification. Artifact: https://github.com/nufnuf37/ha-hydrofrance/actions/runs/46997909780/artifacts/15668492393 .


## Métadonnées de station — 3 décembre 2026

Le filtre exact `/stations?bss_id=<station de référence>&size=2&format=json` a renvoyé le libellé et la commune de la station, quatre codes BDLISA et `profondeur_investigation: 41.0`. La fiche publique ADES répond en HTTPS et affiche 41 m de profondeur d’investigation maximale. Pour Bourgueil (`BSS001HMAP`), Hub’Eau a renvoyé 40.0, le code commune `37031` et le code BDLISA `123AE05`.

L’attribut publié est la profondeur d’investigation du forage, distincte de la profondeur de l’eau. La valeur de référence `altitude_station: "-999.0"` a été observée sur cette station. Elle n’est pas publiée. L’altitude du repère de mesure relève des chroniques et reste à qualifier séparément. Les métadonnées sont chargées au démarrage de l’entrée après la première collecte, dans un délai maximal de cinq secondes. Si le référentiel échoue, les capteurs de mesures restent opérationnels.

## Chroniques historiques ADES — 3 décembre 2026

[Présentation officielle Hub’Eau](https://www.data.gouv.fr/dataservices/hubeau-piezometrie). Vérification HTTPS depuis le serveur DEV, sur la station publique BSS001HMAP (Bourgueil).

- `/api/v1/niveaux_nappes/chroniques?bss_id=BSS001HMAP&date_debut_mesure=2025-11-25&date_fin_mesure=2025-12-02&sort=asc&size=2&format=json&page=1` annonce sept lignes. Les pages 1 à 4 renvoient 2, 2, 2 puis 1 ligne et HTTP 206. Sur la dernière page, `next` est nul. Les sept dates et timestamps sont distincts et croissants sur cette fenêtre.
- Exemple public de la page 3 : `{"bss_id":"BSS001HMAP","code_bss":"04862X0003/FAEP","date_mesure":"2025-11-29","timestamp_mesure":1764450000000,"profondeur_nappe":3.16,"niveau_nappe_eau":29.17,"qualification":"Correcte","statut":"Donnée contrôlée niveau 2","code_continuite":"2"}`. Le timestamp en millisecondes correspond à 21 h UTC. `date_mesure` donne seulement le jour. Le champ d’altitude de ce flux est `niveau_nappe_eau`, tandis que le flux temps réel qualifié renvoie `niveau_eau_ngf`.
- Une fenêtre du 1er au 2 janvier 1900 renvoie HTTP 200 et zéro ligne pour cette station. Avec la fenêtre du premier point, `chroniques_tr` renvoie également zéro ligne alors que `chroniques` fournit des données contrôlées.
- Trois requêtes complémentaires sur les dates de cette station renvoient zéro ligne pour 29 → 29 novembre, le 29 seul pour 29 → 30 et le 30 seul pour 30 novembre → 1er décembre. Le 3 décembre à 00 h UTC est cependant présent à la fois dans la fenêtre du 1er au 3 et dans celle du 3 au 4 décembre. Le service peut donc inclure le minuit final. Le lecteur garde les fenêtres UTC disjointes en affectant ce point uniquement à la fenêtre suivante. Les cas nuls/censurés, les révisions, la couverture multi-annuelle et toutes les combinaisons de qualification restent à vérifier. Ne pas traiter les séries temps réel et historiques comme interchangeables.

## Relecture des chroniques ADES — 4 décembre 2026

Le lecteur HydroFrance et les agrégats ont été exécutés en lecture seule depuis DEV pour la station publique BSS001HMAP. Un premier essai sur une fenêtre de 31 jours a expiré après 12 s avant de produire un résultat. Le nouvel essai a utilisé des fenêtres de sept jours, comme le moteur d’import, un délai de 20 s et quatre observations par page.

| Fenêtre UTC (fin exclue) | Pages | Observations distinctes | Heures par grandeur | Observations écartées |
|---|---:|---:|---:|---:|
| 25 nov. → 2 déc. 2025 | 2 | 7 | 7 | 0 |
| 2 → 9 déc. 2025 | 2 | 7 | 7 | 0 |

Chaque observation est dans sa fenêtre UTC et aucun horodatage n’est commun aux deux fenêtres. Au 29 novembre 2025 à 21 h UTC, les valeurs relues correspondent à l’extrait précédent (3,16 m de profondeur et 29,17 m NGF, « Correcte », niveau de contrôle 2). Cette concordance porte sur un point de référence. Elle n’établit pas le comportement de la source en cas de révision ou de suppression. Le processus de qualification n’a pas écrit dans Recorder.

## Révisions et suppressions visibles dans Hub’Eau / Revisions and removals visible in Hub’Eau

### Contrat documentaire

La [fiche publique de l’API Piézométrie](https://www.data.gouv.fr/dataservices/hubeau-piezometrie) annonce une intégration quotidienne des mises à jour ADES. Le [rapport BRGM sur les services Web ADES, §4.3–4.4](https://infoterre.brgm.fr/rapports/RP-61860-FR.pdf#page=41) décrit une date de mise à jour des chroniques dans ADES lors d’un ajout, d’une modification ou d’une suppression. Il décrit un service ADES distinct. La [demande publique Hub’Eau #131](https://github.com/BRGM/hubeau/issues/131) concerne précisément l’absence de filtre par date de mise à jour. Aucun flux de changements ni marqueur de suppression n’a été identifié dans les sources consultées pour l’opération publique `chroniques`.

### Tentative du 4 décembre 2026

La première requête a expiré après 25 s sans octet reçu. La reprise sur les deux fenêtres avec `size=4` et `sort=asc` a récupéré deux pages par fenêtre. Les filtres `bss_id=BSS001HMAP` et `code_bss=04862X0003/FAEP` donnent les mêmes lignes (API 1.4.3). Avec `bss_id`, les quatre pages ont renvoyé HTTP 206. Les totaux bruts sont stables à 7 et 8. La dernière page de chaque fenêtre a `next: null`. Les horodatages sont croissants et distincts. La ligne du 9 décembre à 00 h UTC est hors de la deuxième fenêtre et laisse 7 lignes dans chacune, comme dans la recette DEV. Les deux filtres ont été relus lors de la même session, ce qui vérifie leur concordance. L’observation de référence du 29 novembre à 21 h UTC est inchangée.

Relevé de référence pour une future comparaison dans le temps. Toutes les lignes sont « Correcte », « Donnée contrôlée niveau 2 ».

| Mesure UTC | Profondeur (m) | Niveau NGF (m) | Dans la fenêtre |
|---|---:|---:|---|
| 2025-11-25T02:00:00Z | 3.20 | 29.13 | Oui |
| 2025-11-26T03:00:00Z | 3.21 | 29.12 | Oui |
| 2025-11-27T02:00:00Z | 3.21 | 29.12 | Oui |
| 2025-11-28T21:00:00Z | 3.21 | 29.12 | Oui |
| 2025-11-29T21:00:00Z | 3.16 | 29.17 | Oui |
| 2025-11-30T22:00:00Z | 3.14 | 29.19 | Oui |
| 2025-12-01T21:00:00Z | 3.13 | 29.20 | Oui |
| 2025-12-02T02:00:00Z | 3.13 | 29.20 | Oui |
| 2025-12-03T00:00:00Z | 3.14 | 29.19 | Oui |
| 2025-12-04T02:00:00Z | 3.15 | 29.18 | Oui |
| 2025-12-05T02:00:00Z | 3.15 | 29.18 | Oui |
| 2025-12-06T23:00:00Z | 3.14 | 29.19 | Oui |
| 2025-12-07T23:00:00Z | 3.12 | 29.21 | Oui |
| 2025-12-08T23:00:00Z | 3.11 | 29.22 | Oui |
| 2025-12-09T00:00:00Z | 3.11 | 29.22 | Non, borne de fin |

### Protocole de comparaison

1. Reprendre les deux fenêtres documentées pour BSS001HMAP via `chroniques`. Conserver pour chaque relevé l’heure UTC de collecte, les bornes, le filtre station, le tri, la taille de page, le statut HTTP, le total annoncé et toutes les pages. Vérifier la dernière page, le total brut avant filtrage et les éventuels doublons ou conflits. Rejeter le relevé pour la comparaison si une page manque, si le total change ou si la pagination ne se termine pas.
2. Appliquer les bornes locales UTC `[début, fin)` et comparer les observations par station et `timestamp_mesure` avant tout filtre de qualification. Comparer les profondeurs, les niveaux NGF, la qualification et le statut de contrôle, en gardant les valeurs absentes distinctes de zéro.
3. Une modification de valeur ou de qualification au même instant est une révision visible. Une observation historique nouvellement visible est un ajout. Une observation absente est un retrait possible du flux. Confirmer tout écart sur une autre lecture complète, si possible après le cycle quotidien de mise à jour. Pour attribuer un retrait à une suppression dans ADES, obtenir une preuve indépendante de la source. Une mesure devenue inéligible reste une révision de qualification si la ligne brute est toujours présente.

Les relevés de qualification restent en lecture seule. La détection d’un écart ne déclenche aucune réécriture ou suppression Recorder.

**English.** Hub’Eau documents a daily ADES refresh. The BRGM report describes change tracking in a separate ADES service. No change feed or deletion marker was identified in the public `chroniques` references reviewed. The first December 4 request timed out. A successful retry matched both station filters across all four pages (15 raw rows, 14 inside the UTC windows). The table records the baseline for a future comparison. Compare complete captures on identical UTC windows before applying quality filters. Recheck any changed or missing observation in a separate complete capture. API absence alone leaves the cause open.

## Filtre par nappe / Aquifer filter (#240) — 29 décembre 2026

Lecture seule vers 11 h UTC, `api_version` 1.5.0, opération `stations`.

| Requête | Résultat |
|---|---|
| `code_bdlisa=123AE05` | 62 stations en 0,09 s, toutes avec `123AE05` dans `codes_bdlisa` |
| `code_bdlisa=123AE05&bbox=0.0,46.9,1.3,47.8` | 20 stations : le filtre se combine avec l’emprise |
| `code_bdlisa=121AB` | 4 stations qui portent `121AB` ; celles de `121AB01` n’y sont pas |
| `code_bdlisa=123AE` ou `999ZZ99` | 0 station |
| `code_bdlisa=123AE05,121AB07` | 0 station : une seule valeur par requête |
| `codes_bdlisa=123AE05` (pluriel, le nom du champ) | 23 420 stations : **paramètre inconnu ignoré sans erreur** |

- La correspondance est exacte, sans préfixe ni niveau supérieur. HydroFrance n’élargit pas à une autre entité BDLISA.
- Un paramètre ignoré renverrait toute la France : l’adaptateur vérifie donc le code sur chaque ligne.
- Beaucoup de stations n’ont aucun code (`codes_bdlisa` nul) : elles ne peuvent pas être proposées, même si elles mesurent cette nappe.
- L’essai du 19 décembre 2026 avait expiré deux fois. Une expiration reste une erreur, jamais une liste vide.

**English.** `code_bdlisa` matches one exact code and combines with `bbox`. Unknown parameters are silently ignored, so each row is checked again.
