# Sources de données — registre à valider

Les URL suivantes sont des points de départ documentaires ; aucun contrat JSON ou accès direct n’est considéré validé par ce fichier.

| Source | Usage | Documentation |
|---|---|---|
| API Géo | Communes | https://geo.api.gouv.fr/decoupage-administratif/communes |
| BDLISA | Aquifères | https://bdlisa.eaufrance.fr/ |
| Sandre / BNPE | Ouvrages et points de prélèvement publics, rapprochement par code BSS | [Contrat et preuves](api/BNPE_BDLISA_EVIDENCE.md) · Licence Ouverte 2.0 |
| Hub’Eau | Piézométrie | https://hubeau.eaufrance.fr/page/api-piezometrie |
| Hub’Eau | Hydrométrie | https://hubeau.eaufrance.fr/page/api-hydrometrie |
| Hub’Eau | Eau potable | https://hubeau.eaufrance.fr/page/api-qualite-eau-potable |
| Hub’Eau | Qualité environnementale, prélèvements | https://hubeau.eaufrance.fr/ |
| SISE-Eaux | Analyses et installations amont | https://www.data.gouv.fr/datasets/resultats-du-controle-sanitaire-de-leau-distribuee-commune-par-commune |
| VigiEau | Restrictions | https://www.data.gouv.fr/dataservices/api-vigieau |
| Vigicrues | Vigilance | https://www.vigicrues.gouv.fr/ |
| Météo-France | Pluie facultative | https://portail-api.meteofrance.fr/ |
| SISPEA | Tarifs, rendement | https://www.services.eaufrance.fr/ |

Pour chaque source, documenter : version, endpoints, paramètres, pagination, unités, dates et fuseaux, fréquence de publication, limites de requêtes, licence, attribution, couverture géographique, authenticité des résultats, exemples anonymisés et erreurs. Tester les réponses réelles avant codage. Les liens amont SISE-Eaux ne constituent pas une cartographie exhaustive des captages.

## Attribution des données du MVP

| Données | Provenance à conserver | Conditions documentées |
|---|---|---|
| Communes | API Découpage administratif (API Géo) et jeu Contours administratifs, data.gouv.fr | Le [jeu de données utilisé par l’API](https://www.data.gouv.fr/datasets/contours-administratifs) est diffusé sous ODbL. La licence [MIT du logiciel API Géo](https://github.com/datagouv/api-geo) couvre le code. |
| Entités hydrogéologiques locales | BDLISA v3, BRGM et OFB, diffusion Eaufrance/Sandre | La [notice du référentiel](https://www.brgm.fr/fr/reference-projet-acheve/referentiel-hydrogeologique-francais-bdlisa) renvoie à la licence ouverte applicable aux informations publiques. Indiquer le millésime et la source du résultat WPS. |
| Stations et mesures piézométriques | Hub’Eau, banque ADES, Système d’information sur l’eau | Le [BRGM](https://assistance.brgm.fr/fr/aide/HubEau) indique que les données publiques diffusées par ses API relèvent de la licence ouverte interministérielle. Consigner le flux utilisé et la date de collecte. |

Les [preuves datées et requêtes reproductibles](API_CONTRACTS.md) distinguent les extraits réels des fixtures synthétiques. Les géométries administratives, limites d’aquifères et coordonnées du domicile ne sont pas redistribuées par le MVP.
