# Liens amont observés dans SISE-Eaux

Le graphe métier représente des relations orientées du réseau distribué vers une installation amont explicitement identifiée. Il utilise les preuves datées d’un même jour de prélèvement et conserve l’identifiant du prélèvement. Un prélèvement direct, dont le code amont est vide, ne crée aucune relation. Une contribution inconnue est distincte de 0 %. Les preuves identiques sont dédoublonnées et les prélèvements distincts restent consultables. Un cycle déclenche une erreur avec les identifiants concernés.

Cette brique hors ligne s’appuie sur les [preuves de l’export DIS](api/UDI_SISE_EAUX_EVIDENCE.md). Le pourcentage de l’export est attaché au prélèvement. Le graphe ne calcule aucun pourcentage cumulé et ne déduit aucune relation actuelle ni aucun lien vers un aquifère.

## English

The offline graph uses explicit links from distribution networks to upstream installations, scoped to one sampling date. Direct samples add no edge. Each edge retains its sample provenance and contributor percentage, including unknown values. Exact duplicate observations collapse, distinct samples are retained and cycles are rejected. The graph does not infer a present-day supply or calculate cumulative percentages.


## Lecture ciblée des prélèvements

Le client de l’API tabulaire data.gouv.fr demande un réseau et un jour de prélèvement exacts. L’essai réel du 5 décembre 2026 pour Lesges (`002001261`, 13 mars 2026) a retourné quatre lignes : trois prélèvements sur le réseau et une relation amont explicite vers `002001260`. Une réponse paginée ou incomplète provoque une erreur. La lecture est limitée à 50 prélèvements pour un jour et un réseau. Aucune conclusion sanitaire ni localisation n’est exportée par l’adaptateur.

The public sample lookup uses one network and one date. It rejects incomplete responses and preserves null contributions. The adapter exposes only dated upstream observations and does not infer a link to a BNPE structure or an aquifer.
