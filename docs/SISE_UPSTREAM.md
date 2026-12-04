# Liens amont observés dans SISE-Eaux

Le graphe métier représente des relations orientées du réseau distribué vers une installation amont explicitement identifiée. Il utilise les preuves datées d’un même jour de prélèvement et conserve l’identifiant du prélèvement. Un prélèvement direct, dont le code amont est vide, ne crée aucune relation. Une contribution inconnue est distincte de 0 %. Les preuves identiques sont dédoublonnées et les prélèvements distincts restent consultables. Un cycle déclenche une erreur avec les identifiants concernés.

Cette brique hors ligne s’appuie sur les [preuves de l’export DIS](api/UDI_SISE_EAUX_EVIDENCE.md). Le pourcentage de l’export est attaché au prélèvement. Le graphe ne calcule aucun pourcentage cumulé et ne déduit aucune relation actuelle ni aucun lien vers un aquifère.

## English

The offline graph uses explicit links from distribution networks to upstream installations, scoped to one sampling date. Direct samples add no edge. Each edge retains its sample provenance and contributor percentage, including unknown values. Exact duplicate observations collapse, distinct samples are retained and cycles are rejected. The graph does not infer a present-day supply or calculate cumulative percentages.
