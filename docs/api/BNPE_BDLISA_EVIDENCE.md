# Comparaison BNPE, BSS et BDLISA

Le [référentiel Sandre des ouvrages et points de prélèvement](https://www.data.gouv.fr/datasets/ouvrages-de-prelevement-france-entiere-1) distingue l’ouvrage (`CdOuvragePrel`), le point (`CdPointPrelevement`) et le point d’eau BSS (`CdNationalPTE`). L’association d’un point à un ouvrage est datée et peut changer. Le [dictionnaire Sandre](https://www.sandre.eaufrance.fr/definition/PRL/2.1) précise leur sémantique. Les seuls candidats du prototype viennent de l’égalité d’un identifiant BSS national, actuel ou historique, pour un point souterrain `SOUT`. Des codes locaux numériques existent dans le même champ et ne servent pas à la jointure.

Le 5 décembre 2026, l’[export CSV 2026](https://services.sandre.eaufrance.fr/telechargement/geo/PRL/2026/CSV/PointPrelevement_FRA.csv) a été comparé aux réponses publiques Hub’Eau Piézométrie. SHA-256 du CSV : `ae36aaef55b30b441cf71706c71e64191d4f9a7e2c1d933b7a1b8a8878338474`. Pour le cas public d’irrigation retenu, le point déclare `BSS000HYEN` et la masse d’eau `FRHG308`. [Hub’Eau](https://hubeau.eaufrance.fr/api/v1/niveaux_nappes/stations?bss_id=BSS000HYEN&size=2) renvoie un enregistrement piézométrique de même identifiant indiquant le code BDLISA `139AC02` et le code de masse d’eau `HG308`. Trois autres recherches BSS sur des points échantillonnés ont renvoyé une liste vide. Le jeu d’essai extrait uniquement les champs nécessaires et omet coordonnées, noms et identifiants opérationnels des ouvrages.

Le code de masse d’eau et le code BDLISA ont chacun leur référentiel. La date de raccordement point–ouvrage ne représente pas une date de validité aquifère. Les codes BDLISA de la station donnent des candidats à confirmer, y compris quand il n’y en a qu’un. Plusieurs candidats sont conservés sans choix automatique. Le module hors ligne ne démontre ni l’exploitation actuelle, ni un rattachement SISE-Eaux ou UDI.

Le catalogue Sandre déclare une Licence Ouverte 2.0. Pour les données Hub’Eau, les conditions de diffusion peuvent dépendre du jeu : la [distribution des données de qualité des nappes](https://www.data.gouv.fr/dataservices/hubeau-qualite-des-nappes-deau-souterraine) mentionne le floutage des coordonnées des captages AEP. L’import ne rapproche pas les coordonnées et le prototype ne republie pas de géométrie.

## Confirmation dans Home Assistant (17 décembre 2026)

Le parcours UDI applique cette comparaison aux identifiants BSS modernes déclarés comme aquifère local ou puits personnel (voir le [guide UDI](../UDI_HOME_ASSISTANT.md#confirmer-un-aquifère-bdlisa)). Il appelle `GET /api/v1/niveaux_nappes/stations?bss_id=…&size=2&format=json`, seulement sur `hubeau.eaufrance.fr`. Une réponse vide ne produit aucun candidat, et une réponse à plusieurs lignes ou paginée est refusée. Chaque code BDLISA reste à confirmer, et une sélection vide laisse l’aquifère inconnu. Lectures publiques du 17 décembre 2026 (une ligne, pas de page suivante), reprises dans les tests natifs :

| `bss_id` | `code_bss` | `codes_bdlisa` | Cas de test |
|---|---|---|---|
| BSS001HMAP | 04862X0003/FAEP | 123AE05 | un candidat, accepté ou refusé |
| BSS000HYEN | 01194X0149/FEA7 | 139AC02 | avec BSS001HMAP : deux fiches, cas ambigu |
| BSS999TEST ([pseudonyme](../PRIVACY.md#stations-pseudonymisées--pseudonymised-stations)) | BSS999TEST/X | 121AB01, 121AB06, 121AB08, 121AB30 | une fiche, quatre candidats, cas ambigu |

`BSS000ZZZZ` renvoie `count: 0` ([contrat API](../API_CONTRACTS.md)). Les tests HA simulent les appels avec ces réponses. Ils ne constituent pas une recette HA DEV. La confirmation reste une déclaration de l’utilisateur et ne prouve ni l’exploitation d’un ouvrage ni l’origine de l’eau distribuée.

## Licences et restrictions de diffusion (vérifiées le 17 décembre 2026)

| Source | Conditions | Conséquence pour HydroFrance |
|---|---|---|
| Référentiel Sandre des ouvrages et points de prélèvement | Licence Ouverte 2.0 ([catalogue](https://www.data.gouv.fr/datasets/ouvrages-de-prelevement-france-entiere-1)) | Codes BSS, points et ouvrages utilisables avec mention de la source |
| Hub’Eau Prélèvements (BNPE) | [Conditions générales Hub’Eau § 5.1.3](https://hubeau.eaufrance.fr/page/conditions-generales) : licence ouverte Etalab, citation de l’auteur obligatoire. Selon la [page de l’API](https://hubeau.eaufrance.fr/page/api-prelevements-eau), les données sont issues des redevances des agences et offices de l’eau. Les usages exonérés n’y figurent pas et les volumes inférieurs à 10 000 m³ ne sont pas déclarés. | Volumes annuels publiés avec retard (dernière année 2024 au 17/12/2026). Ils ne prouvent ni l’absence d’un prélèvement, ni l’activité d’un ouvrage un jour donné. |
| Hub’Eau Piézométrie (ADES), codes BDLISA des stations | Licence ouverte selon le [BRGM](https://assistance.brgm.fr/fr/aide/HubEau) | Candidats BDLISA à confirmer par l’utilisateur |
| BDLISA | Référentiel BRGM et OFB, [notice du référentiel](https://www.brgm.fr/fr/reference-projet-acheve/referentiel-hydrogeologique-francais-bdlisa) | Codes seulement, sans géométrie redistribuée |
| Captages d’eau potable | La [diffusion des données de qualité des nappes](https://www.data.gouv.fr/dataservices/hubeau-qualite-des-nappes-deau-souterraine) mentionne le floutage des coordonnées des captages AEP | HydroFrance ne demande ni ne stocke les coordonnées ou les noms des ouvrages. Les fixtures BNPE sont requises avec `fields`, sans ces champs. |

## English

The offline comparison accepts exact modern or legacy BSS identifiers for groundwater abstraction points only. It reports BDLISA codes from matching measurement records as review candidates, preserving multiple matches. Water-body and BDLISA identifiers belong to separate references. The public fixture contains a documented irrigation example and excludes names and coordinates. An explicit link to an actual supply network remains separate work. Since 17 December 2026, the UDI resource flow looks up declared modern BSS identifiers for local aquifers and personal wells and asks the user to confirm each BDLISA candidate, with nothing preselected. Empty selections, missing records and failed requests leave the aquifer unknown. Tests replay public responses read that day for BSS001HMAP (123AE05), BSS000HYEN (139AC02) and BSS999TEST (four codes); they are simulated, not an HA DEV acceptance.

Licences checked on 17 December 2026: Sandre references are under Licence Ouverte 2.0. Hub’Eau datasets, including BNPE abstractions, are under the Etalab open licence with mandatory attribution. BNPE volumes come from water-agency charges, omit exempt uses and volumes below 10,000 m³, and are published with a delay. HydroFrance stores no coordinates or names of abstraction structures.
