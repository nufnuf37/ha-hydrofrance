# Liens amont observés dans SISE-Eaux

Le graphe métier représente des relations orientées du réseau distribué vers une installation amont explicitement identifiée. Il utilise les preuves datées d’un même jour de prélèvement et conserve l’identifiant du prélèvement. Un prélèvement direct, dont le code amont est vide, ne crée aucune relation. Une contribution inconnue est distincte de 0 %. Les preuves identiques sont dédoublonnées et les prélèvements distincts restent consultables. Un cycle déclenche une erreur avec les identifiants concernés.

Cette brique hors ligne s’appuie sur les [preuves de l’export DIS](api/UDI_SISE_EAUX_EVIDENCE.md). Le pourcentage de l’export est attaché au prélèvement. Le graphe ne calcule aucun pourcentage cumulé et ne déduit aucune relation actuelle ni aucun lien vers un aquifère.

## English

The offline graph uses explicit links from distribution networks to upstream installations, scoped to one sampling date. Direct samples add no edge. Each edge retains its sample provenance and contributor percentage, including unknown values. Exact duplicate observations collapse, distinct samples are retained and cycles are rejected. The graph does not infer a present-day supply or calculate cumulative percentages.


## Lecture ciblée des prélèvements

Le client de l’API tabulaire data.gouv.fr demande un réseau et un jour de prélèvement exacts. L’essai réel du 5 décembre 2026 pour Lesges (`002001261`, 13 mars 2026) a retourné quatre lignes : trois prélèvements sur le réseau et une relation amont explicite vers `002001260`. Une réponse paginée ou incomplète provoque une erreur. La lecture est limitée à 50 prélèvements pour un jour et un réseau. Aucune conclusion sanitaire ni localisation n’est exportée par l’adaptateur.

The public sample lookup uses one network and one date. It rejects incomplete responses and preserves null contributions. The adapter exposes only dated upstream observations and does not infer a link to a BNPE structure or an aquifer.


## Mémoire des archives départementales DIS (#203)

Mesure réelle du 18 décembre 2026 (11:43 à 11:44 UTC), dans un processus séparé du conteneur HA DEV (Python 3.14.9, aiohttp 3.14.5). Elle appelle `read_department` sur les éditions 2025 et 2026 en parallèle, comme le collecteur. Le département le plus lourd des deux archives est le 077 : 10,8 Mo compressés et 65,1 Mo décompressés en 2025, 9,7 et 55,7 Mo en 2026. Le plus gros fichier est `DIS_RESULT_2025_077.txt`, avec 62,5 Mo décompressés.

| Cas | Durée | Pic RSS au-dessus de la base | Pic `tracemalloc` |
|---|---|---|---|
| 1 réseau, le plus échantillonné du 077 (83 prélèvements, 12 613 résultats) | 5,3 s | +40 Mo | 36,7 Mo |
| 1 réseau inexistant (aucune ligne conservée) | 4,8 s | +31 Mo | — |
| 3 réseaux du 077 en parallèle | 13,8 s | +94 Mo | 96,1 Mo |

Le pic croît à peu près linéairement avec le nombre de réseaux collectés en même temps, et dépasse 100 Mo dès 4 réseaux lourds. Depuis #203, un verrou unique par instance HA (`DIS_COLLECTION_LOCK`) ne collecte qu'un réseau DIS à la fois. Les deux éditions d'un réseau restent lues en parallèle, et le verrou n'est rendu qu'une fois les deux lectures terminées, même en cas d'échec. Les lectures d'archives, cause du pic mesuré, ne se cumulent donc plus : on attend environ 40 Mo, quel que soit le nombre de réseaux. L'analyse des lignes d'un réseau (`parse_dis_results`) se fait hors du verrou, mais sur des lignes déjà filtrées à ce seul réseau. Chaque réseau supplémentaire allonge le démarrage d'environ 5 s. Quand des paramètres de qualité sont choisis, la plateforme `sensor` attend le premier rafraîchissement de ses réseaux. Au-delà d'environ 12 réseaux lourds (60 s), HA signalerait une plateforme lente, puis poursuivrait le démarrage. Mesure faite sur un poste DEV, pas sur un Raspberry Pi ni un HA Green.

**English.** Measured on 18 December 2026 with the real reader on the heaviest department (077), both editions in parallel: about +40 MB RSS for one network and +94 MB for three networks in parallel. A single per-instance lock now collects one DIS network at a time, so the peak stays near one network's.

## Lesges et la Vallée de la Vesle

- L’index DIS 2026 rattache Lesges à l’UDI `002001261`. Le 13 mars 2026, son prélèvement `00200208607` est associé à l’installation SISE-Eaux `002001260`, libellée TTP de Ciry-Salsogne dans PLV. La contribution indiquée est attachée à ce prélèvement.
- Le [rapport SESV 2020, pages 7–8](https://mairie-noroy.fr/wp-content/uploads/sites/94/2021/10/RPQS_2020-Eau-15102021.pdf#page=7) documente séparément le champ captant de la Vesle et la station de traitement de Ciry-Salsogne. Le [rapport SESV 2024, page 13](https://www.services.eaufrance.fr/sispea/referential/download-rpqs.action?collectivityId=332054&rpqsId=977433#page=13) décrit l’UDI de cette période. La liste de 2024 n’inclut pas Lesges, dont le rattachement figure dans le millésime DIS 2026.
- Pour deux codes BSS cités dans le [rapport SESV 2023, page 15](https://www.services.eaufrance.fr/sispea/referential/download-rpqs.action?collectivityId=332054&rpqsId=869773#page=15), l’export 2026 des points Sandre renvoie un point de type souterrain et un ouvrage distinct dans chaque cas. Les deux tables de correspondance du [catalogue AAC](https://www.data.gouv.fr/datasets/aires-dalimentation-de-captages-france-entiere-1) exposent respectivement les clés AAC–ouvrage et BSS–ouvrage. Elles ne contiennent pas le code de l’installation de traitement SISE-Eaux.

Cette piste apporte une preuve documentaire historique distincte de l’observation DIS 2026. Pour attribuer une ressource à Lesges, il manque une preuve datée reliant explicitement `002001260` aux ouvrages en service au moment du prélèvement. Le logiciel doit conserver l’origine détaillée en état inconnu en attendant cette preuve.

Le [RPQS SESV 2024, § 2.3.2](https://www.services.eaufrance.fr/sispea/referential/download-rpqs.action?collectivityId=332054&rpqsId=977433#page=17) rattache quatre forages à la station de traitement de Ciry-Salsogne. L’[avis d’étude du SESV du 29 avril 2026](https://www.francemarches.com/files/BOAMP/26-43678.html) énumère les mêmes forages pour le champ captant. La jointure par égalité exacte de `CdNationalPTE` dans l’[export Sandre des points 2026](https://services.sandre.eaufrance.fr/telechargement/geo/PRL/2026/CSV/PointPrelevement_FRA.csv) donne les quatre résultats suivants. SHA-256 de l’export `ae36aaef55b30b441cf71706c71e64191d4f9a7e2c1d933b7a1b8a8878338474`. Licence Ouverte 2.0.

| Forage | Identifiant BSS | Ouvrage BNPE |
|---|---|---|
| F1 | `BSS000HGJX` | `OPR0000034600` |
| F2 | `BSS000HGRA` | `OPR0000628209` |
| F3 | `BSS000HGSW` | `OPR0000628210` |
| F6 | `BSS000HGZZ` | `OPR0000628212` |

Les quatre lignes indiquent un point souterrain et la masse d’eau `FRHG106`. Les dates de connexion point–ouvrage couvrent uniquement l’année 2023 dans l’export. Le millésime de publication 2026 ne prolonge pas leur portée. L’[arrêté du 27 mai 2013, art. 1-2](https://www.aisne.gouv.fr/content/download/7764/42270/file/mai#page=19) réservait l’utilisation de F2 aux ruptures d’approvisionnement d’un autre ouvrage. L’avis de 2026 établit le périmètre de l’étude. Pour confirmer les ouvrages effectivement mobilisés le 13 mars 2026, il reste à obtenir le relevé d’exploitation ou une attestation SESV ou ARS reliant le traitement `002001260` aux codes BSS ou BNPE pour cette date. `FRHG106` identifie une masse d’eau, avec un référentiel distinct de BDLISA.

**English.** DIS identifies the Ciry-Salsogne treatment installation on 13 March 2026. The 2024 operator report links the plant to four wells, and the April 2026 operator notice lists the same wells in the well field. An exact BSS match identifies one BNPE structure per well in the Sandre extract, whose point-to-structure dates cover 2023. Operating records or confirmation from SESV or ARS are still needed to establish which structures supplied the plant on the sample date.

### Lecture BNPE du 17 décembre 2026 / BNPE read of 17 December 2026

Le 17 décembre 2026, [Hub’Eau Prélèvements](https://hubeau.eaufrance.fr/page/api-prelevements-eau) (OpenAPI 1.1.0) a été interrogé pour les quatre ouvrages ci-dessus, sans demander les coordonnées ni les noms. Les réponses non modifiées sont dans [`tests/fixtures/hubeau`](../tests/fixtures/hubeau). Elles portent l’heure de capture, le code HTTP et l’empreinte SHA-256. Le [test](../tests/test_lesges_evidence.py) vérifie les constats suivants :

- Les quatre ouvrages sont souterrains (`SOUT`), en exploitation depuis 2008 (2014 pour F6), sans date de fin et sans code BDLISA renseigné.
- Les volumes annuels vont jusqu’à 2024. Il n’y en a aucun pour 2026, l’année du prélèvement.
- De 2008 à 2018, seul F1 a des volumes. De 2019 à 2024, les quatre ouvrages publient chaque année **le même volume** (45 989 m³ en 2024), qualifié de mesure directe. Ces chiffres ne permettent pas d’identifier les ouvrages en service.

Conclusion : aucune source ouverte consultée ne relie l’installation `002001260` aux ouvrages qui l’alimentaient le 13 mars 2026. La ressource de Lesges reste **inconnue** dans HydroFrance. Seul le relevé d’exploitation, ou une attestation du SESV ou de l’ARS, permettrait de conclure.

**English.** On 17 December 2026 Hub’Eau Prélèvements returned the four structures as groundwater, in operation without end date and without a BDLISA code. Yearly volumes stop at 2024. From 2019 the same volume is published for all four wells. No open source links installation `002001260` to the wells that supplied it on 13 March 2026, so the Lesges resource stays unknown.


## Paris Centre et Montsouris

Dans PLV, le prélèvement du 27 janvier 2026 pour Paris Centre (`075000221`) renvoie l’installation amont `075000211`, nommée réservoir de Montsouris. Ce code identifie le stockage au point de contrôle. Les 100 % du prélèvement concernent cette installation.

La [description du réseau par Eau de Paris](https://www.eaudeparis.fr/distribuer-leau) indique que les eaux traitées du Loing, du Lunain et de la Voulzie arrivent à Montsouris. Le [communiqué du 2 décembre 2025](https://www.eaudeparis.fr/sites/default/files/2025-12/CP%20Eau%20de%20Paris%20s%C3%A9curise%20laqueduc%20du%20Loing%20contribuant%20%C3%A0%2020_%20de%20leau%20potable%20distribu%C3%A9%20%C3%A0%20Paris.pdf) mentionne aussi le champ captant des Vals de Seine dans le système de l’aqueduc du Loing. Ces sources établissent une origine souterraine à l’échelle de la filière. Le [rapport du BRGM sur la Voulzie](https://infoterre.brgm.fr/rapports/88-SGN-369-EEE.pdf#page=47) rattache les sources de la Voulzie aux calcaires de Champigny. Il documente une branche de la filière et ne donne ni les captages actifs ni la part de chaque aquifère dans le prélèvement de janvier 2026.

**English.** The 27 January 2026 Paris Centre sample identifies Montsouris reservoir. Eau de Paris documents groundwater supply chains reaching that reservoir. BRGM documents the Champigny limestone connection for the Voulzie springs. The individual active abstraction points and aquifer proportions for the sample remain unknown.
