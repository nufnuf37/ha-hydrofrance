# Qualification des unités de distribution et de SISE-Eaux

Ticket #30 · 4 décembre 2026 · Validation documentaire initiale

## Contrat documenté

- Hub’Eau expose `communes_udi` pour les liens commune–unité de distribution (UDI) et `resultats_dis` pour les analyses. Une UDI peut couvrir tout ou partie de plusieurs communes. Conserver tous les réseaux candidats et laisser le choix à l’utilisateur.
- Dans l’export DIS, joindre `UDI_COM` à `PLV` par `cdreseau`, puis `PLV` à `RESULT` par `referenceprel`. Pour un prélèvement effectué en amont, `PLV` peut fournir `cdreseauamont`, `nomreseauamont` et `pourcentdebit`. Ces champs sont vides lorsque le prélèvement a été effectué sur l’UDI. Conserver la provenance et la date du prélèvement. Un lien de prélèvement documente l’installation amont dans ce contexte. Toute attribution à un aquifère ou à un domicile nécessite une preuve distincte.
- Garder les codes officiels comme chaînes et conserver les résultats associés à l’ancien réseau si la sélection change. Les dates de validité et la pagination de l’API restent à qualifier sur des réponses réelles.

Sources officielles : [API Hub’Eau](https://www.data.gouv.fr/dataservices/hubeau-qualite-de-leau-potable) et [export DIS du ministère chargé de la Santé](https://www.data.gouv.fr/datasets/resultats-du-controle-sanitaire-de-leau-distribuee-commune-par-commune).

## Essai réseau

Requête GET vers `/api/v1/qualite_eau_potable/communes_udi` avec `size=1` et `code_commune` valant successivement 37261, 37018, 75056 et 44109. Les quatre tentatives ont dépassé le délai client de neuf secondes. Le test ne fournit ni code HTTP, ni réponse JSON, ni mesure de couverture.

## Cas réels dans l’export DIS agrégé

Le 5 décembre 2026, lecture intégrale du [fichier public Liens UDI–communes](https://www.data.gouv.fr/datasets/agregation-des-resultats-du-controle-sanitaire-de-leau-distribuee). SHA-256 du fichier compressé : `d9a7be1ed333a791a3e03fd9fe4b93684bd3f1f3a5dda286574115aed36c51f0`. L’extrait [COM_UDI](../../tests/fixtures/sise_eaux/com_udi.csv) conserve les chaînes d’origine, les zéros initiaux et les millésimes.

| Commune | INSEE | UDI distinctes en 2026 |
| --- | --- | ---: |
| L’Abergement-Clémenciat | 01001 | 1 |
| Langeais | 37123 | 1 |
| Ballan-Miré | 37018 | 2 |
| Tours | 37261 | 2 |
| Nantes | 44109 | 2 |
| Paris | 75056 | 4 |

Pour Lesges (`02421`), le millésime 2025 rattache la commune au réseau `002000226`. Le millésime 2026 donne `002001261`, avec un début d’alimentation au 1er janvier 2026. Le CSV fournit `debutalim` et `annee`, sans colonne de fin de validité. Garder les observations des deux millésimes avec leur provenance.

Deux nouveaux GET Hub’Eau pour Tours et Paris avec `size=1` ont expiré après 25 secondes, sans réponse HTTP ni octet reçu. Le CSV qualifie la cardinalité et un changement interannuel dans l’export DIS. Le contrat JSON Hub’Eau reste à vérifier.

## Vérifications restantes

1. Obtenir des réponses réelles sur un panel de communes urbaines et rurales, dont au moins une commune multi-UDI confirmée. Garder des extraits de données officielles dépourvus de coordonnées de domicile et de données personnelles.
2. Forcer plusieurs pages, suivre le lien de continuation documenté et vérifier le dédoublonnage par code réseau. Contrôler les dates absentes, les changements de réseau, les réponses vides, les délais et une interruption de pagination.
3. Vérifier les jointures sur des extraits réels de l’export DIS, avec un prélèvement sur UDI et un prélèvement en amont. Utiliser les extraits vérifiés dans les tests de contrat avant l’implémentation du #31.

## English summary

The official DIS tables join commune-to-network links and samples on `cdreseau`, and samples and results on `referenceprel`. Upstream sampling fields describe the source installation in the context of a sample. Preserve all candidate distribution networks and require explicit selection. Six live requests timed out. The official aggregate CSV confirms one-to-many links and a network identifier change between the 2025 and 2026 editions. The extracted fixture preserves the source values. API dates, pagination and representative fixtures remain to be verified.
