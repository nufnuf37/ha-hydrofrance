# Analyses ARS / ARS analyses

Le 5 décembre 2026, `resultats_dis?code_reseau=075000221&size=1` a expiré après 25 secondes, sans réponse. L’API tabulaire a répondu 404 sur la ressource agrégée RESULT `5a84f909-4019-40c4-816a-f2f2c9372b24`. Le contrat d’une collecte filtrée et paginée reste à qualifier.

L’[archive départementale DIS du 1er décembre 2026](https://www.data.gouv.fr/datasets/resultats-du-controle-sanitaire-de-leau-distribuee-commune-par-commune?resource_id=f59d34dc-8263-4e50-8e52-0b9284686836) permet une qualification hors ligne sous Licence Ouverte 2.0. SHA-256 `3076d443dc7d352b1274a850bbfd18798a26fb5aaf41732c193d7df7d469910e`. La source ministérielle annonce une actualisation mensuelle avec remplacement du fichier annuel en cours.

Les extraits [PLV](../../tests/fixtures/sise_eaux/quality_plv.csv) et [RESULT](../../tests/fixtures/sise_eaux/quality_result.csv) conservent uniquement les champs du contrat nécessaires sur deux prélèvements de Paris Centre (`075000221`). La jointure passe par `referenceprel`. Pour le pH, un même prélèvement contient une mesure sans `referenceanl` et une analyse de laboratoire. Les deux sont conservées. Pour le dichloroéthane, `rqana` donne `<0,10` alors que `valtraduite` vaut zéro. La borne observée et la limite de qualité sont conservées dans deux champs. Le résultat textuel est conservé tel que publié. Les codes et la conclusion officiels viennent de PLV.

**English.** The Hub’Eau request timed out and the aggregate RESULT resource had no Tabular API response beyond HTTP 404. The official departmental archive supplies two samples and multiple analysis types for offline contract tests. Sample identity joins the tables, exact duplicate observations collapse, distinct analyses are retained, and censored results keep their reported bound separately from regulatory quality limits.

## Lecture partielle / Partial reads

Le 5 décembre 2026, trois requêtes HTTP 206 ont lu le répertoire ZIP puis les deux membres du département 075. L’adaptateur a relu 180 prélèvements et 8 839 résultats de Paris Centre, comme la lecture locale de l’archive complète. Il impose le même ETag aux trois lectures et vérifie leur taille. Le téléchargement de l’archive complète est évité. Le code est testé hors Home Assistant.

Three HTTP 206 requests retrieved the ZIP directory and the two Paris department files. The resulting 180 samples and 8,839 results matched the local full archive. Tests cover filtering, a changed ETag, a server returning the full file, and Retry-After.

## Contrat JSON Hub’Eau `resultats_dis` — 17 décembre 2026

Le 17 décembre 2026 (vers 00 h 25, heure de Paris), `resultats_dis` et `communes_udi` ont répondu en moins de 0,1 s. Le [document OpenAPI 3.0.1](https://hubeau.eaufrance.fr/api/v1/qualite_eau_potable/api-docs) annonce la version 1.1.0 et décrit les filtres réseau, prélèvement, paramètre Sandre ou SISE-Eaux et dates. Il donne `date_prelevement` comme clé de tri, décroissante par défaut. Huit réponses non modifiées sont conservées dans [`tests/fixtures/hubeau`](../../tests/fixtures/hubeau). Chacune porte l’URL, le code HTTP, l’horodatage UTC de capture et l’empreinte SHA-256 du corps brut. Elles ne contiennent ni coordonnées ni données personnelles. Le [test de contrat](../../tests/test_hubeau_dis_contract.py) les vérifie hors ligne.

| Constat | Preuve |
|---|---|
| 32 champs par ligne. `resultat_numerique` est un nombre ou `null`. Les autres champs sont des chaînes ou `null`, sauf `reseaux`. `date_prelevement` est un instant UTC suffixé `Z`. | Toutes les fixtures |
| Les filtres `code_reseau`, `code_prelevement`, `code_parametre`, `code_parametre_se`, `date_min_prelevement` et `date_max_prelevement` sont respectés par toutes les lignes reçues. | Paris Centre, Lesges, UDI rurale |
| `count` est stable entre les pages. Les liens `next` et `last` sont fournis. **La dernière page d’une collection paginée répond aussi 206.** Seul `next: null` marque la fin de la collection. Une réponse sans ligne renvoie 200, `count: 0` et `data: []`. | Turbidité Lesges, 2 pages de 2 ; UDI rurale ; réseau inconnu |
| Un résultat censuré (`<0,30`) et un résultat qualitatif (`Aspect normal`) ont `resultat_numerique = 0.0`. Ce zéro ne doit pas être lu comme une mesure. Le résultat non mesuré `N.M.` a `resultat_numerique = null`. | Lesges 13/03/2026, Paris Centre 27/01/2026 |
| Un prélèvement effectué en amont porte `code_installation_amont`, et `reseaux[].debit` y donne la contribution déclarée (`100 %`). Ces deux champs sont absents ou nuls pour un prélèvement effectué sur le réseau. | Lesges : 1 prélèvement amont (`002001260`) et 3 directs le même jour |
| La conclusion et les quatre indicateurs de conformité du prélèvement sont répétés à l’identique sur chaque ligne. Exemples : Paris Centre le 25/06/2026 (limites C, références N) et Lesges le 13/03/2026 (limites physico-chimiques N). | Trois UDI |
| Mise en correspondance des colonnes avec les fichiers DIS : `code_prelevement`→`referenceprel`, `code_parametre_se`→`cdparametresiseeaux`, `code_type_parametre`→`qualitparam`, `resultat_alphanumerique`→`rqana`, `libelle_unite`→`cdunitereferencesiseeaux`, `limite_qualite_parametre`→`limitequal`, `reference_qualite_parametre`→`refqual`, `reference_analyse`→`referenceanl`, `conformite_limites_*`→`plvconformite*`. Après ce passage, les deux prélèvements de Paris Centre donnent les mêmes 10 résultats que l’archive DIS, y compris les deux mesures de pH. | `test_results_match_the_dis_archive_for_the_same_samples` |

Limites :
- `date_prelevement` est un instant UTC, alors que `dateprel` de DIS est une date civile. Les deux dates peuvent différer pour un prélèvement fait entre minuit et 1 h ou 2 h, heure de Paris. Les fixtures en sont éloignées.
- Le corps brut est en UTF-8 correct, vérifié sur les octets. Il faut lire la réponse en UTF-8 : décodée avec la page de code Windows, elle affiche des libellés corrompus.
- Une page au-delà de 20 000 résultats (page 1001 de 20 lignes pour Paris Centre) a été servie.
- La disponibilité reste instable : timeouts et HTTP 503 le 5 décembre 2026.

Décision : le module qualité continue d’utiliser l’archive DIS. Une intégration REST demanderait un ticket distinct, avec reprise sur `next`, pagination interrompue et 503.

**English.** On 17 December 2026 the Hub’Eau `resultats_dis` operation answered. Eight unmodified responses are stored with their capture time, HTTP status and body SHA-256. All rows honour the network, sample, parameter and date filters. `count` is stable across pages, and the last page of a paginated collection also returns 206: only a null `next` ends the collection. Censored and qualitative results carry `resultat_numerique = 0.0`, which is not a measurement; `N.M.` carries null. Upstream samples expose the upstream installation and the declared share in `reseaux[].debit`. Mapped onto the DIS columns, the two Paris Centre samples produce exactly the same ten results as the DIS archive. Dates are UTC instants, whereas DIS sample dates are calendar dates. The body is valid UTF-8. The quality module keeps using the DIS archive; any REST integration needs its own ticket.
