# Liens amont observés dans SISE-Eaux

Le graphe métier représente des relations orientées du réseau distribué vers une installation amont explicitement identifiée. Il utilise les preuves datées d’un même jour de prélèvement et conserve l’identifiant du prélèvement. Un prélèvement direct, dont le code amont est vide, ne crée aucune relation. Une contribution inconnue est distincte de 0 %. Les preuves identiques sont dédoublonnées et les prélèvements distincts restent consultables. Un cycle déclenche une erreur avec les identifiants concernés.

Cette brique hors ligne s’appuie sur les [preuves de l’export DIS](api/UDI_SISE_EAUX_EVIDENCE.md). Le pourcentage de l’export est attaché au prélèvement. Le graphe ne calcule aucun pourcentage cumulé et ne déduit aucune relation actuelle ni aucun lien vers un aquifère.

## English

The offline graph uses explicit links from distribution networks to upstream installations, scoped to one sampling date. Direct samples add no edge. Each edge retains its sample provenance and contributor percentage, including unknown values. Exact duplicate observations collapse, distinct samples are retained and cycles are rejected. The graph does not infer a present-day supply or calculate cumulative percentages.


## Lecture ciblée des prélèvements

Le client de l’API tabulaire data.gouv.fr demande un réseau et un jour de prélèvement exacts. L’essai réel du 5 décembre 2026 pour Lesges (`002001261`, 13 mars 2026) a retourné quatre lignes : trois prélèvements sur le réseau et une relation amont explicite vers `002001260`. Une réponse paginée ou incomplète provoque une erreur. La lecture est limitée à 50 prélèvements pour un jour et un réseau. Aucune conclusion sanitaire ni localisation n’est exportée par l’adaptateur.

The public sample lookup uses one network and one date. It rejects incomplete responses and preserves null contributions. The adapter exposes only dated upstream observations and does not infer a link to a BNPE structure or an aquifer.


## Lesges et la Vallée de la Vesle

- L’index DIS 2026 rattache Lesges à l’UDI `002001261`. Le 13 mars 2026, son prélèvement `00200208607` est associé à l’installation SISE-Eaux `002001260`, libellée TTP de Ciry-Salsogne dans PLV. La contribution indiquée est attachée à ce prélèvement.
- Le [rapport SESV 2020, pages 7–8](https://mairie-noroy.fr/wp-content/uploads/sites/94/2021/10/RPQS_2020-Eau-15102021.pdf#page=7) documente séparément le champ captant de la Vesle et la station de traitement de Ciry-Salsogne. Le [rapport SESV 2024, page 13](https://www.services.eaufrance.fr/sispea/referential/download-rpqs.action?collectivityId=332054&rpqsId=977433#page=13) décrit l’UDI de cette période. La liste de 2024 n’inclut pas Lesges, dont le rattachement figure dans le millésime DIS 2026.
- Pour deux codes BSS cités dans le [rapport SESV 2023, page 15](https://www.services.eaufrance.fr/sispea/referential/download-rpqs.action?collectivityId=332054&rpqsId=869773#page=15), l’export 2026 des points Sandre renvoie un point de type souterrain et un ouvrage distinct dans chaque cas. Les deux tables de correspondance du [catalogue AAC](https://www.data.gouv.fr/datasets/aires-dalimentation-de-captages-france-entiere-1) exposent respectivement les clés AAC–ouvrage et BSS–ouvrage. Elles ne contiennent pas le code de l’installation de traitement SISE-Eaux.

Cette piste apporte une preuve documentaire historique distincte de l’observation DIS 2026. Pour attribuer une ressource à Lesges, il manque une preuve datée reliant explicitement `002001260` aux ouvrages en service au moment du prélèvement. Le logiciel doit conserver l’origine détaillée en état inconnu en attendant cette preuve.

**English.** DIS records a dated upstream treatment installation. Historical reports describe the well field and treatment plant, but the inspected public crosswalks have no SISE-Eaux treatment identifier. An explicit dated treatment-to-abstraction link is still needed before attributing an aquifer to this UDI.
