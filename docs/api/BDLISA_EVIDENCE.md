# Qualification du WPS BDLISA — 4 décembre 2026

La [documentation BDLISA](https://bdlisa.eaufrance.fr/decouvrir/les-services-de-valorisation-de-la-bdlisa) décrit le processus `log_hydro` et les paramètres X, Y, CRS. La capacité a été vérifiée sur `https://reseau.eaufrance.fr/geotraitements/bdlisa/services/wps/` (sans `www`). La négociation TLS a échoué sur l’hôte avec `www`. Les essais réussis utilisent HTTPS avec vérification TLS.

## Requêtes reproductibles

- `Service=WPS&Request=GetCapabilities` → HTTP 200, XML `wps:Capabilities` et identifiant `log_hydro`.
- `Service=WPS&Version=1.0.0&Request=Execute&Identifier=log_hydro`, avec `DataInputs=X=0.684;Y=47.394;CRS=EPSG:4326` et `RawDataOutput=log@MimeType=application/xml` → HTTP 200. C’est le point public de référence à Tours.
- Même appel avec `DataInputs=X=-4;Y=46;CRS=EPSG:4326` → HTTP 200 pour le point en mer.

## Contrat observé

Pour les deux points, la racine XML est `ResultatLog` et `Donnee/Version` vaut `3`. À Tours, `ListeEntites/Entite` contient 39 entités (9 nationales, 14 régionales, 16 locales). Le premier code local observé est `121AB05`, avec `Niveau id="3"`. `StructureLog` contient une hiérarchie. En mer, `ListeEntites` et `StructureLog` sont vides. Le serveur rapporte `DateCreation` sans indication de fuseau. L’essai utilise la date de collecte du 4 décembre comme référence.

Les codes dépendent du niveau et de la version du référentiel. La présence d’une entité dans la pile verticale décrit le référentiel au point interrogé. Elle ne démontre ni l’aquifère effectivement capté par un piézomètre, ni la provenance de l’eau potable. La couverture générale, la précision des limites et les cas d’erreur WPS restent à qualifier. Aucun flux Home Assistant ne consomme ce service dans cette PR.

**English.** The canonical HTTPS host returned WPS capabilities and XML results for a public point in Tours and an offshore point. The first contained 39 entities across three levels. The offshore result contained empty entity and structure elements. The vertical stack describes the reference dataset and does not establish a station’s screened aquifer or drinking-water provenance.

### Frontière franco-allemande

Deux réponses HTTPS `log_hydro` dans le même référentiel version 3 ont renvoyé HTTP 200.

| Point public | X (longitude) | Y (latitude) | Entités | Entités locales |
|---|---:|---:|---:|---:|
| Strasbourg | 7.7925 | 48.5709 | 23 | 11 |
| Côté Kehl | 7.8123 | 48.5737 | 0 | 0 |

À Strasbourg, les codes locaux incluent `221AA17`, `221AC09`, `221AE01` et `223AA09`. Le résultat vide côté Kehl décrit la couverture du référentiel à ce point. Voir les [résultats API Géo](GEO_EVIDENCE.md#frontière-franco-allemande).
