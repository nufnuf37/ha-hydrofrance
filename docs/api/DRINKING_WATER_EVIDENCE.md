# Analyses ARS / ARS analyses

Le 5 décembre 2026, `resultats_dis?code_reseau=075000221&size=1` a expiré après 25 secondes, sans réponse. L’API tabulaire a répondu 404 sur la ressource agrégée RESULT `5a84f909-4019-40c4-816a-f2f2c9372b24`. Le contrat d’une collecte filtrée et paginée reste à qualifier.

L’[archive départementale DIS du 1er décembre 2026](https://www.data.gouv.fr/datasets/resultats-du-controle-sanitaire-de-leau-distribuee-commune-par-commune?resource_id=f59d34dc-8263-4e50-8e52-0b9284686836) permet une qualification hors ligne sous Licence Ouverte 2.0. SHA-256 `3076d443dc7d352b1274a850bbfd18798a26fb5aaf41732c193d7df7d469910e`. La source ministérielle annonce une actualisation mensuelle avec remplacement du fichier annuel en cours.

Les extraits [PLV](../../tests/fixtures/sise_eaux/quality_plv.csv) et [RESULT](../../tests/fixtures/sise_eaux/quality_result.csv) conservent uniquement les champs du contrat nécessaires sur deux prélèvements de Paris Centre (`075000221`). La jointure passe par `referenceprel`. Pour le pH, un même prélèvement contient une mesure sans `referenceanl` et une analyse de laboratoire. Les deux sont conservées. Pour le dichloroéthane, `rqana` donne `<0,10` alors que `valtraduite` vaut zéro. La borne observée et la limite de qualité sont conservées dans deux champs. Le résultat textuel est conservé tel que publié. Les codes et la conclusion officiels viennent de PLV.

**English.** The Hub’Eau request timed out and the aggregate RESULT resource had no Tabular API response beyond HTTP 404. The official departmental archive supplies two samples and multiple analysis types for offline contract tests. Sample identity joins the tables, exact duplicate observations collapse, distinct analyses are retained, and censored results keep their reported bound separately from regulatory quality limits.

## Lecture partielle / Partial reads

Le 5 décembre 2026, trois requêtes HTTP 206 ont lu le répertoire ZIP puis les deux membres du département 075. L’adaptateur a relu 180 prélèvements et 8 839 résultats de Paris Centre, comme la lecture locale de l’archive complète. Il impose le même ETag aux trois lectures et vérifie leur taille. Le téléchargement de l’archive complète est évité. Le code est testé hors Home Assistant.

Three HTTP 206 requests retrieved the ZIP directory and the two Paris department files. The resulting 180 samples and 8,839 results matched the local full archive. Tests cover filtering, a changed ETag, a server returning the full file, and Retry-After.
