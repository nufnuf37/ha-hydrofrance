# Import historique ADES / ADES historical import

## Français

Dans **Paramètres → Appareils et services → HydroFrance**, ouvrir les options de la station et choisir **Importer l’historique ADES**. Une fois les dates confirmées, l’import se poursuit en arrière-plan. Rouvrir les options et choisir **Voir la progression ou annuler l’import** pour consulter les jours traités. Valider cet écran uniquement pour annuler. **Voir le résultat du dernier import** indique si cet import a abouti, a été annulé ou a échoué, avec les dates demandées et le nombre de jours traités. Le résultat est disponible jusqu’au déchargement de la station ou au redémarrage de HA. Le checkpoint persistant reste disponible pour la reprise. Les paramètres de collecte restent accessibles dans le même menu.

L’import est à la demande. Dans **Outils de développement → Actions**, un administrateur peut exécuter `hydrofrance.import_history` avec l’identifiant BSS d’une station HydroFrance chargée. Recorder doit être actif. Donner `start` (date UTC incluse) et `end` (date UTC exclue) au format AAAA-MM-JJ. La fenêtre couvre 1 à 366 jours complets et se termine au plus tard à la date UTC du jour. Le chargement de l’intégration ne lance aucun import.

```yaml
action: hydrofrance.import_history
data:
  station: BSS001HMAP
  start: "2025-11-25"
  end: "2025-11-26"
```

`hydrofrance.cancel_history` accepte le même champ `station`. L’annulation, le déchargement de l’entrée ou l’arrêt de HA met fin au traitement. Les écritures déjà mises en file par Recorder peuvent aboutir. Pour reprendre après une interruption ou une erreur temporaire, relancer la même station avec les mêmes dates. Un seul import par station peut tourner à la fois. Les lots couvrent au maximum sept jours. Le checkpoint versionné dans le stockage HA avance après relecture du lot externe dans Recorder ou après une fenêtre vide. Une répétition d’un lot remet à jour ses mêmes heures. Une demande déjà terminée est sans effet.

L’action administrateur `hydrofrance.history_status` accepte le même champ `station`. Pendant un import, elle donne les dates demandées, la prochaine date à traiter, le nombre de jours confirmés et le total. La progression inclut les fenêtres vides traitées. Pendant le chargement initial du checkpoint, la prochaine date et le nombre de jours confirmés sont indéterminés. La réponse indique `active: false` dès que l’import se termine ou est annulé.

Deux séries externes distinctes, `hydrofrance:bss001hmap_groundwater_depth` et `hydrofrance:bss001hmap_groundwater_elevation`, contiennent les moyennes arithmétiques, minima et maxima par heure UTC, en mètres. Les observations identiques au même instant sont dédupliquées et un conflit interrompt le lot. Seules les mesures « Correcte » et contrôlées de niveau 1 ou 2 sont retenues. Les heures vides et les valeurs manquantes sont omises. Les cinq entités existantes conservent leurs identifiants et leurs séries Recorder natives. La couverture amont peut être partielle. La resynchronisation des suppressions et corrections amont reste hors périmètre.

## English

Open the HydroFrance station options in **Settings → Devices & services** and choose **Import ADES history**. Confirm the dates to start a background import. Reopen the options and choose **View progress or cancel the import** to see how many days have been processed. Submit that screen to cancel the import. **View last import result** shows whether it completed, was cancelled or failed, along with the requested dates and processed day count. This result is available until the station is unloaded or HA restarts. The persistent checkpoint remains available for resuming. Collection settings remain available in the same menu.

In **Developer tools → Actions**, an administrator can run `hydrofrance.import_history` for a loaded HydroFrance station with Recorder enabled. Supply its BSS identifier as `station` and the inclusive `start` and exclusive `end` UTC dates as YYYY-MM-DD. Select 1–366 complete days ending at or before today's UTC date. Import runs only on explicit request.

Run `hydrofrance.cancel_history` with the same `station` to stop the job. Pending Recorder writes may still commit. To resume after cancellation, restart or a temporary failure, rerun with the original dates. Imports are serialized per station. The versioned HA checkpoint advances after Recorder readback, or after an empty batch. Each batch spans at most seven days. Replay updates the same hours and rerunning a completed range is a no-op.

The admin action `hydrofrance.history_status` takes the same `station` field. During an import it reports the requested dates, the next day to process, the number of confirmed days and the total. Progress includes processed empty windows. The next date and confirmed day count are unknown while the checkpoint is loading. The action returns `active: false` once an import finishes or is cancelled.

Separate depth and NGF elevation external series contain hourly arithmetic means, minima and maxima in metres. Only correct, level 1 or 2 controlled observations are eligible. Identical observations at the same instant are counted once. Conflicts stop a batch. Missing values and empty hours yield no rows. The five existing entities retain their IDs and native Recorder history. Upstream coverage can be partial. Resynchronization of upstream revisions and deletions is outside this import.

[Contrat Recorder / Recorder contract](adr/HISTORICAL_STATISTICS.md) · [Preuves Hub’Eau / Hub’Eau evidence](api/PIEZOMETRY_EVIDENCE.md) · [Documentation Hub’Eau](https://hubeau.eaufrance.fr/page/api-piezometrie)

## Validation pluriannuelle / Multi-year validation

Le test de volume du #73 utilise deux fenêtres annuelles adjacentes totalisant 731 jours, 35 088 observations synthétiques et 17 544 heures par grandeur. Il exerce le lecteur paginé et le moteur avec des lots de sept jours, vérifie les moyennes et les extrema contre des valeurs calculables indépendamment, puis simule une défaillance en deuxième page. Le lot incomplet n’est pas écrit et la reprise redemande le lot à partir du checkpoint. Une fenêtre distincte qui chevauche une période terminée réécrit les heures corrigées dans le writer de test. La relance à dates identiques d’une demande achevée reste sans effet.

The #73 volume test uses adjacent yearly ranges spanning 731 days. It exercises the real paging and import logic with a synthetic source and an in-memory upsert writer. It checks aggregate values and bounds, retry after a mid-window failure, and replay of corrected hours through a distinct overlapping range. The 731-day scenario does not measure live Recorder throughput, process memory, or upstream revision and deletion coverage.

### Recorder isolé / Isolated Recorder

Le test natif `tests/ha/test_recorder_volume.py` importe deux fenêtres annuelles adjacentes dans un vrai Recorder SQLite de test avec stockage HA. Il vérifie chaque heure des deux séries externes et la conservation d’un point de la série native. La ligne `ADES_RECORDER_VOLUME` de la CI donne le débit de bout en bout, le pic d’allocations Python au-dessus du niveau initial et le plus grand retard observé sur un réveil prévu toutes les 10 ms. La mesure inclut les écritures, leur relecture et les checkpoints, avec `tracemalloc` actif. La relecture finale exhaustive est hors mesure. Les chiffres caractérisent le runner et la source synthétique. Le pic d’allocations Python exclut notamment les allocations natives de SQLite.

The native test measures two adjacent yearly requests on an isolated SQLite Recorder. It validates every recorded hour and checks that a native statistic remains intact. The CI log reports throughput, the peak traced Python allocations above baseline, and the worst observed delay beyond a 10 ms heartbeat. These are measurements of the instrumented runner with synthetic upstream data, without timing thresholds. They do not measure total process RSS or production performance.

**Mesure DEV du 4 décembre 2026.** Sur HA 2026.10.4 dans un conteneur temporaire sans réseau, limité à un CPU et 768 Mio, les 35 088 lignes ont été importées et confirmées en 72,666 s, soit 482,9 lignes/s. Le pic d’allocations Python tracées a augmenté de 0,953 Mio. Le plus grand retard au-delà du réveil prévu de 10 ms a été de 24,5 ms sur 6 493 réveils. La vérification finale a retrouvé chaque ligne externe attendue et le point natif de contrôle.

**December 4, 2026 DEV run.** HA 2026.10.4 ran in a temporary offline container limited to one CPU and 768 MiB. The import confirmed 35,088 rows in 72.666 s, or 482.9 rows/s. Peak traced Python allocations increased by 0.953 MiB. The highest additional delay beyond the 10 ms heartbeat was 24.5 ms across 6,493 ticks. The final readback confirmed all expected external rows and the native control point.

**Mesure CI du 4 décembre 2026.** Sur le [run natif de `d6ce193`](https://github.com/nufnuf37/ha-hydrofrance/actions/runs/47242760496/job/144737353582) avec HA 2026.10.4 et le plugin pytest 0.13.375, le test SQLite a confirmé les 35 088 lignes en 77,177 s (454,6 lignes/s). Le pic d’allocations Python tracées a augmenté de 189,877 Mio et le retard maximal supplémentaire a atteint 154,7 ms sur 6 028 réveils. Les 26 tests natifs ont réussi. Cette mesure historique inclut la capture des logs SQL au niveau INFO.

**December 4, 2026 CI run.** The native job for `d6ce193` used HA 2026.10.4 and pytest plugin 0.13.375. The SQLite test confirmed 35,088 rows in 77.177 s (454.6 rows/s), with 189.877 MiB additional peak traced Python allocations and a maximum additional delay of 154.7 ms across 6,028 ticks. All 26 native tests passed. This historical measurement includes capture of INFO-level SQL logs.

**Diagnostic CI / CI diagnosis.** Le [profil des allocations](https://github.com/nufnuf37/ha-hydrofrance/actions/runs/47303206221/job/144939637161) a retrouvé 189,863 Mio d’allocations encore actives en fin d’import, dont 139,952 Mio attribués au module Python `logging`. Le benchmark relève désormais le niveau des logs SQLAlchemy à WARNING pendant les deux imports mesurés. Les avertissements et erreurs restent visibles. Le test continue de confirmer les checkpoints, chaque ligne externe et le point natif. La mesure exclut la relecture finale exhaustive et ne fixe pas de borne de latence ou de mémoire.

The [allocation profile](https://github.com/nufnuf37/ha-hydrofrance/actions/runs/47303206221/job/144939637161) found 189.863 MiB of live traced allocations above baseline at the end of import, including 139.952 MiB attributed to Python's `logging` module. The benchmark now sets SQLAlchemy logging to WARNING for the two measured imports. Warnings and errors remain visible, and the checkpoint, external row and native control assertions still run. Full final readback is outside the measurement. No latency or memory threshold is enforced.

## Recette des tendances ADES / ADES trend acceptance

### Français

Sur HA DEV, utiliser BSS001HMAP (Bourgueil) comme station de test distincte de BSS999TEST ([pseudonyme](PRIVACY.md#stations-pseudonymisées--pseudonymised-stations)). Importer du **4 novembre 2025 inclus au 9 décembre 2025 exclu**, en UTC. Utiliser une entrée de test dont la série externe ne contient pas de données plus récentes. Après confirmation du résultat d’import, ouvrir **Tendances de profondeur ADES** dans les options, puis activer les capteurs. Ce réglage recharge la station de test. Vérifier les trois entités sur la page de l’appareil.

Les cinq lots de sept jours interrogés le 4 décembre 2026 contiennent 35 observations admissibles, chacune dans une heure distincte. Un appel au lot du 18 au 25 novembre a expiré après 25 s avec `code_bss`, puis la lecture avec `bss_id` a abouti. Le minuit du 9 décembre est hors de la période. Les valeurs ci-dessous sont calculées à partir des réponses Hub’Eau. Le rendu dans Home Assistant reste à vérifier.

### English

On HA DEV, use BSS001HMAP (Bourgueil) as a test station separate from BSS999TEST. Import **November 4, 2025 inclusive to December 9, 2025 exclusive** in UTC. Use a test entry whose external series has no newer data. After the import succeeds, open **ADES depth trends** in station options and enable the sensors. The setting reloads the test station. Verify all three entities on the device page.

The five weekly windows queried on December 4, 2026 contained 35 eligible observations in distinct hours. The November 18–25 request using `code_bss` timed out after 25 seconds, and a request using `bss_id` then succeeded. Midnight on December 9 falls outside the range. The table gives reference values calculated from Hub’Eau responses. The Home Assistant display still requires validation.

### Valeurs de référence / Reference values

`latest_hour_utc` = `2025-12-08T23:00:00+00:00` (3.11 m).

| Fenêtre / Window | `previous_hour_utc` | Profondeur précédente / Previous depth (m) | Remontée / Rise (m) | `sampled_hours` |
|---|---|---:|---:|---:|
| 24 h | `2025-12-07T23:00:00+00:00` | 3.12 | +0.010 | 2 |
| 7 j / 7 d | `2025-12-01T21:00:00+00:00` | 3.13 | +0.020 | 8 |
| 30 j / 30 d | `2025-11-08T04:00:00+00:00` | 3.29 | +0.180 | 31 |

Les fenêtres sont relatives à la dernière heure ADES importée. Les tolérances autour de l’heure visée sont de ±3 h, ±12 h et ±24 h. Une fenêtre sans heure de comparaison dans sa tolérance rend le capteur indisponible. `sampled_hours` compte les heures présentes entre les deux extrémités, incluses. Une valeur positive indique une remontée de la nappe.

Windows are relative to the latest imported ADES hour. The matching tolerances are ±3 h, ±12 h and ±24 h. A sensor is unavailable when its window has no comparison hour within tolerance. `sampled_hours` counts populated hours between the two endpoints, inclusive. Positive values indicate rising groundwater.
