# Qualification MVP — 2026-12-03
Statut : partielle, documentation consultée ; aucun flux live certifié.

## API Géo
Documentation officielle https://geo.api.gouv.fr/decoupage-administratif/communes : paramètres lat, lon, fields, format documentés. Tentative d'ouverture d'une requête JSON sur coordonnées publiques d'une commune : inaccessible depuis l'outil de consultation. Ne pas en déduire une panne fournisseur. Aucun fixture réel collecté.

## BDLISA
https://bdlisa.eaufrance.fr/decouvrir/les-services-de-valorisation-de-la-bdlisa : WPS 1.0.0, Execute, Identifier=log_hydro, DataInputs X/Y/CRS, RawDataOutput log, XML. La documentation présente une URL HTTP ; vérifier HTTPS et sécurité XML avant activation. Aucun appel WPS réussi ni schéma validé. Prévoir transport XML dédié et limites de taille ; aucune désactivation TLS.

## Hub'Eau
https://hubeau.eaufrance.fr/page/api-piezometrie : ouverture inaccessible depuis cet environnement. Les paramètres stations/chroniques_tr et le format BSS restent à confirmer par réponse réelle. Ne pas coder un mapping supposé. Aucun piézomètre validé.

## Distribution
https://developers.home-assistant.io/docs/creating_integration_manifest/ : manifeste obligatoire, version pour custom integration, domain correspondant au dossier, config_flow seulement si fichier implémenté.
https://www.hacs.xyz/docs/publish/integration/ : une intégration par dépôt, fichiers runtime dans custom_components/domain, clés domain/documentation/issue_tracker/codeowners/name/version, assets de marque requis pour publication. Aucune compatibilité privée ou catalogue certifiée ; vérifier procédure sur instance cible.
## Suite
#19 et #93 restent ouverts. Tester depuis réseau autorisé, archiver réponses publiques expurgées et date, fixer version minimale HA/Python après essais. Aucun déploiement ni publication.
