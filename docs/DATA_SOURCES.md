# Sources de données — registre à valider

Les URL suivantes sont des points de départ documentaires ; aucun contrat JSON ou accès direct n’est considéré validé par ce fichier.

| Source | Usage | Documentation |
|---|---|---|
| API Géo | Communes | https://geo.api.gouv.fr/decoupage-administratif/communes |
| BDLISA | Aquifères | https://bdlisa.eaufrance.fr/ |
| Sandre / BNPE | Ouvrages et points de prélèvement publics, rapprochement par code BSS ; volumes annuels Hub’Eau Prélèvements (lus le 17/12/2026) | [Contrat, preuves et licences](api/BNPE_BDLISA_EVIDENCE.md) · Licence Ouverte 2.0 (Sandre), licence ouverte Etalab (Hub’Eau) · [Lesges](SISE_UPSTREAM.md#lecture-bnpe-du-17-décembre-2026--bnpe-read-of-17-december-2026) |
| Hub’Eau | Piézométrie | https://hubeau.eaufrance.fr/page/api-piezometrie |
| Hub’Eau | Hydrométrie (v2, H en mm, Q en l/s, UTC, historique d’un mois) | https://hubeau.eaufrance.fr/page/api-hydrometrie · [Preuves](api/HYDROMETRY_EVIDENCE.md) |
| Hub’Eau | Eau potable (v1.1.0 ; `communes_udi` et `resultats_dis` qualifiés le 17/12/2026 ; adaptateur `communes_udi` testé non branché, `resultats_dis` non intégré) | https://hubeau.eaufrance.fr/page/api-qualite-eau-potable · [Preuves `communes_udi`](api/UDI_SISE_EAUX_EVIDENCE.md#lecture-hubeau-réussie-du-17-décembre-2026) · [Preuves `resultats_dis`](api/DRINKING_WATER_EVIDENCE.md#contrat-json-hubeau-resultats_dis--17-décembre-2026) |
| DIS / SISE-Eaux | Analyses ARS et conclusions par prélèvement | [Contrat et preuves réelles](api/DRINKING_WATER_EVIDENCE.md) |
| Hub’Eau | Qualité environnementale, prélèvements | https://hubeau.eaufrance.fr/ |
| SISE-Eaux | Analyses et installations amont | https://www.data.gouv.fr/datasets/resultats-du-controle-sanitaire-de-leau-distribuee-commune-par-commune |
| VigiEau | Restrictions par type d’eau et profil (`/api/zones/v2` qualifié le 17/12/2026 ; adaptateur testé, non branché) | https://www.data.gouv.fr/dataservices/api-vigieau · [Preuves](api/VIGIEAU_EVIDENCE.md) · Licence Ouverte 2.0 (jeu de données) |
| Vigicrues | Vigilance par tronçon (nomenclature Sandre 837) et prévisions (API Services v1.1 qualifiée le 17/12/2026 ; adaptateur testé, non branché) | https://www.vigicrues.gouv.fr/services/v1.1 · [Preuves](api/VIGICRUES_EVIDENCE.md) · Licence Ouverte 2.0 |
| Sandre (VIC) | Tracés des tronçons de vigilance crues, WFS `sa:TronEntVigiCru` filtré par boîte (qualifié le 17/12/2026 ; sert seulement à proposer des tronçons, tracés non conservés) | https://services.sandre.eaufrance.fr/geo/vic · [Preuves](api/VIGICRUES_EVIDENCE.md#tracés-des-tronçons-wfs-du-sandre--section-traces-sandre-wfs--58) · Licence Ouverte 2.0 |
| Météo-France | Pluie quotidienne facultative : données ouvertes sans clé (qualifiées le 29/12/2026), ou API avec la clé de l’utilisateur (contrat lu, non vérifié avec une clé) | https://portail-api.meteofrance.fr/ · [Preuves](api/METEOFRANCE_EVIDENCE.md) · Licence Ouverte 2.0 |
| SISPEA | Tarifs, rendement | https://www.services.eaufrance.fr/ |

Pour chaque source, documenter : version, endpoints, paramètres, pagination, unités, dates et fuseaux, fréquence de publication, limites de requêtes, licence, attribution, couverture géographique, authenticité des résultats, exemples anonymisés et erreurs. Tester les réponses réelles avant codage. Les liens amont SISE-Eaux ne constituent pas une cartographie exhaustive des captages.

## Attribution des données du MVP

| Données | Provenance à conserver | Conditions documentées |
|---|---|---|
| Communes | API Découpage administratif (API Géo) et jeu Contours administratifs, data.gouv.fr | Le [jeu de données utilisé par l’API](https://www.data.gouv.fr/datasets/contours-administratifs) est diffusé sous ODbL. La licence [MIT du logiciel API Géo](https://github.com/datagouv/api-geo) couvre le code. |
| Entités hydrogéologiques locales | BDLISA v3, BRGM et OFB, diffusion Eaufrance/Sandre | Le [jeu Entités hydrogéologiques](https://www.data.gouv.fr/datasets/entites-hydrogeologiques-metropole-1) est sous Licence Ouverte 2.0 (vérifié le 27/12/2026). La [notice du référentiel](https://www.brgm.fr/fr/reference-projet-acheve/referentiel-hydrogeologique-francais-bdlisa) renvoie à la licence ouverte applicable aux informations publiques. Indiquer le millésime et la source du résultat WPS. |
| Stations et observations hydrométriques | Hub’Eau Hydrométrie, plateforme PHyC du SCHAPI | [Conditions générales Hub’Eau](https://hubeau.eaufrance.fr/page/conditions-generales) § 5.1.3 : Licence Ouverte Etalab, citation de l’auteur obligatoire. Éditeur de la donnée : Service central Vigicrues (PHyC). Consigner la station, la grandeur et la date de collecte. |
| Stations et mesures piézométriques | Hub’Eau, banque ADES, Système d’information sur l’eau | [Conditions générales Hub’Eau](https://hubeau.eaufrance.fr/page/conditions-generales) § 5.1.3 (relues le 27/12/2026) : Licence Ouverte Etalab, citation de l’auteur obligatoire. Le [BRGM](https://assistance.brgm.fr/fr/aide/HubEau) indique que les données publiques diffusées par ses API relèvent de la licence ouverte interministérielle. Consigner le flux utilisé et la date de collecte. |
| Réseaux d’eau potable et analyses | Ministère chargé de la santé, SISE-Eaux, export DIS sur data.gouv.fr | Le [jeu du ministère](https://www.data.gouv.fr/datasets/resultats-du-controle-sanitaire-de-leau-distribuee-commune-par-commune) et son [agrégation](https://www.data.gouv.fr/datasets/agregation-des-resultats-du-controle-sanitaire-de-leau-distribuee) sont sous Licence Ouverte 2.0 (vérifié le 27/12/2026). |

### Affichage dans Home Assistant (#180)

- Chaque entité dont la valeur vient d’une source publique porte l’attribut standard `attribution`. Les textes sont dans `data_sources.py`, `hydrometry_ha.py`, `restrictions_ha.py` et `vigilance_state.py`. Home Assistant ne traduit pas cet attribut : il reste en français.
- Une valeur saisie par l’utilisateur (code de réseau, ressource déclarée) n’a pas d’attribution.
- La branche documentée Voulzie–Champigny cite Eau de Paris et le BRGM sans leur prêter de licence ouverte ; la licence indiquée est celle des prélèvements DIS.
- Le diagnostic d’une entrée liste ses sources, leur licence et leur page officielle dans `data_sources`. Il cite aussi l’API Géo (ODbL), qui fournit le nom et le centre des communes.
- L’appareil d’un réseau d’eau potable renvoie vers le jeu du ministère : aucune page publique par réseau n’a été trouvée.

**English.** Every entity whose value comes from a public source carries the standard `attribution` attribute (French only: Home Assistant does not translate it). User-entered values have none. Entry diagnostics list the sources, their licence and official page under `data_sources`.

Les [preuves datées et requêtes reproductibles](API_CONTRACTS.md) distinguent les extraits réels des fixtures synthétiques. Les géométries administratives, limites d’aquifères et coordonnées du domicile ne sont pas redistribuées par le MVP.

## Ressources du réseau / Distribution resources

Le parcours UDI réutilise la [lecture datée des prélèvements DIS](SISE_UPSTREAM.md). L’association documentaire Voulzie–calcaires de Champigny associe une observation DIS de Montsouris aux publications d’Eau de Paris et du BRGM. Sa portée est limitée à une branche documentée, avec état inconnu pour les captages actifs, le mélange et l’attribution de Lesges. Les codes saisis manuellement sont des déclarations utilisateur.

The UDI flow uses dated DIS observations and separately attributes the documented Voulzie–Champigny branch to Eau de Paris and BRGM. Active abstractions, sample mix and Lesges resource attribution remain unknown. Manually entered identifiers are user declarations.

Le capteur de ressource restitue les liens DIS, Eau de Paris et BRGM séparément et identifie la confiance documentaire. Les déclarations utilisateur ont une confiance inconnue. / The resource sensor shows DIS, Eau de Paris and BRGM links separately. User declarations have unknown confidence.
