# Modèle de données métier
Statut : contrat interne proposé ; les champs des fournisseurs restent à valider dans [API_CONTRACTS](API_CONTRACTS.md). Types Python immuables pour observations, dataclasses/enums ou équivalent après ADR. Pas de dépendance Home Assistant dans les modèles métier.

## Identités et objets
| Objet | Champs principaux | Contraintes |
|---|---|---|
| Location | local_id, label, latitude, longitude, commune_insee?, timezone, mode | local_id opaque stable ; coordonnées privées ; INSEE chaîne avec zéros initiaux |
| SourceRef | provider, namespace, external_id | identifiants officiels conservés tels quels ; alias explicites |
| Station | ref, kind, label, coordinates?, commune?, water_body_refs, aquifer_refs, metadata | kinds piezometer, hydrometric, groundwater_quality, surface_quality, rainfall ; forage et mesure distincts |
| DistributionUnit | ref, label, commune_refs, valid_from?, valid_to? | identifiants UDI chaînes ; plusieurs UDI par commune |
| Resource | ref, kind, label, aquifer_ref?, water_body_ref? | groundwater/surface/unknown ; pas d'inférence automatique |
| Relationship | from_ref, to_ref, type, evidence[], confidence, valid_from?, valid_to?, verified_at? | relation orientée, plusieurs preuves, aucune certitude par proximité |
| Evidence | source_url, source_version?, published_at?, retrieved_at, method, licence?, note | pas de données privées ou jetons URL |
| Parameter | ref, label, quantity_kind, source_unit?, canonical_unit?, conversion_id? | catalogue versionné ; conversion explicitement validée |
| Observation | series_key, measured_at, retrieved_at, published_at?, numeric_value?, text_value?, raw_value?, raw_unit?, unit?, censor?, qualification?, provenance, revision? | UTC aware ; valeur finie ; pas de mélange entre résultats |
| Censor | operator, threshold, unit, kind | <, <=, >, >= selon source ; seuil quantification/détection distinct |
| Compliance | official_status, scope, sample_ref?, assessed_at?, evidence | conclusion officielle séparée de comparaison locale |
| Restriction | source_ref, profile, origin, usage, status, conditions, validity, decree_ref, evidence | allowed/prohibited/conditional/unknown, selon preuve ; conditions et horaires en texte libre conservé tel quel, jamais réduits à un booléen ; niveau de zone sans effet sur l'usage ([règle #56](RESTRICTIONS.md)) |
| SeriesKey | provider, source_ref, parameter_ref, context? | indépendant du nom affiché ; contexte si réellement nécessaire (profil/usage) |
| FetchStatus | last_attempt, last_success?, error_kind?, retry_after?, source_health | état collecte séparé de mesure |
| DerivedMetric | series_key, window, value?, unit, coverage?, method_version, computed_at | paramètres de méthode et couverture documentés |

## Sémantique
Observation numérique, textuelle, censurée, absente ou invalide : états explicites. Une valeur négative finie n'est pas automatiquement invalide. Pour une observation censurée, la limite n'est pas une mesure exacte ; pas de substitution implicite. Ne pas comparer des unités sans conversion contrôlée.
Horodatage source sans fuseau : interpréter uniquement selon contrat fournisseur ; sinon marquer ambigu, pas de supposition UTC. Convertir en UTC pour calculs ; affichage HA local. Date seule : conserver précision jour, ne pas inventer heure. Un instant futur anormal doit être diagnostiqué.
## Disponibilité
Séparer source_health (ok/degraded/error), observation_status (valid/censored/missing/invalid) et freshness (fresh/stale/unknown). Une ancienne valeur peut être conservée en cache mais l'entité live suit la politique du module. Qualité potable : dernière analyse affichable avec date et ancienneté ; monitoring temps réel : stale rend mesure live indisponible par défaut.
## Relations
Confiance : confirmed (relation explicite officielle), documented (document officiel daté), probable (preuves concordantes non conclusives), indicative (géographique), unknown ; user_asserted est une origine de preuve, pas un niveau automatique. Les conflits restent visibles ; relations temporelles ne sont pas écrasées.
## Persistance
Config entry : choix utilisateur et identifiants stables, options bornées, version de migration. Runtime : clients, coordinators, caches bornés. Store HA versionné si nécessaire pour checkpoints et cache de métadonnées ; aucune base SQL propre obligatoire. Recorder gère états ; historique externe via interface supportée après prototype. Ne pas stocker réponses complètes en attributs.
## Déduplication
Utiliser identifiant observation officiel si stable ; sinon tuple documenté série/instant/échantillon/paramètre et révision. En cas de doublons conflictuels, stratégie par fournisseur, traçabilité et tests. Ne jamais agréger différents UDI ou référentiels sans méthode explicite.
