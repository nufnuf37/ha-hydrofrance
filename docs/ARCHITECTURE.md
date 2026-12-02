# Architecture proposée

Statut : proposition à valider par ADR et prototypes.

`custom_components/hydrofrance/` contient le manifeste, config_flow, plateformes, coordinators, modèles, clients API, calculs et traductions FR/EN. Les clients sont indépendants des entités HA ; utiliser la session HTTP asynchrone partagée de HA. Une collecte mutualisée par source et périmètre, pas une requête par entité. Les tâches doivent être annulées lors du déchargement.

## Données
Identifiants officiels stables (source, station/UDI, paramètre), horodatage de mesure et de collecte séparés, valeur brute et unité source, qualification, provenance et état de fraîcheur. Les relations UDI/captage/aquifère portent preuve, date et confiance. Ne jamais fusionner les séries lors d’un changement de station.

## Résilience
Timeout, pagination bornée, gestion HTTP 429 et Retry-After, backoff, validation de schéma, cache borné ; erreurs isolées par module. Aucun zéro par défaut. Diagnostic de disponibilité distinct de la fraîcheur. Redaction des coordonnées, adresses et identifiants sensibles dans les diagnostics.

## Configuration
ConfigFlow, OptionsFlow, reconfiguration et éventuellement subentries après validation de la compatibilité HA. Sélection explicite des stations et UDI ; modules facultatifs ; pas de service externe propre. Découverte géographique sans assimilation de proximité et lien hydrogéologique.

## Historique
Recorder natif pour les états collectés ; étudier les interfaces publiques de statistiques externes pour les données antérieures. Pas d’accès SQL direct. Import désactivé par défaut, idempotent et annulable.

## Distribution
HACS et autres mécanismes de distribution HA uniquement après vérification des exigences réelles. Pas de publication ni de télémétrie sans accord.
