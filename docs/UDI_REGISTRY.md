# Prototype de registre complémentaire

Le format contient un document JSON UTF-8 par commune. Les cinq champs obligatoires sont `schema_version` (1), `commune` (code INSEE), `published_on` (date ISO), `licence` et `network_ids` (liste de codes SISE-Eaux en chaînes de neuf chiffres). La date identifie l’édition des données. Le validateur autorise Licence Ouverte 2.0, CC BY 4.0 et CC0 1.0 pour ce prototype. Le contrôle automatique de la licence déclarée ne remplace pas la vérification des droits sur la source avant distribution.

Le chargement est hors ligne. L’objet immuable retourné peut être conservé en mémoire par commune et date de publication. Les champs libres, les coordonnées et les identifiants de captage sont exclus du format. Un document peut proposer des références de réseau. Leur niveau de preuve doit être évalué avant toute présentation ou association dans Home Assistant.

## English

The offline prototype validates one UTF-8 JSON document per municipality. It keeps the schema version, municipality code, dated edition, licence and distribution-network identifiers. The immutable edition can be cached locally. Additional fields, coordinates and abstraction identifiers are rejected. The declared licence and source rights require review before distributing an edition.
