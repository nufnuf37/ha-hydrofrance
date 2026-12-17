# ADR-0007 — Lieu et profils d'usage en subentries

Statut : accepté pour les restrictions d'eau (#54), décision du mainteneur du 17 décembre 2026. Précise [ADR-0002](0002-identity-and-config.md) sans la remplacer.

## Contexte

ADR-0002 proposait une entrée par lieu, avec des subentries « si HA cible les supporte ». Les modules livrés n'en ont pas : une entrée par piézomètre ([ADR station](PIEZOMETRY_STATION_ENTRY.md)), par station de rivière et par commune UDI. Les restrictions VigiEau dépendent d'un lieu, et plusieurs profils peuvent y coexister (particulier et exploitation agricole, par exemple). Home Assistant 2026.10 fournit `ConfigSubentryFlow`, `async_get_supported_subentry_types(entry)`, la reconfiguration d'une subentry et l'unicité de `unique_id` par subentry. Ces points ont été vérifiés dans `homeassistant/config_entries.py` au tag 2026.10.4.

## Décision

- Nouveau type d'entrée `entry_type: "location"` : une commune, identifiée par `unique_id = "location:<code INSEE>"`. Données : code INSEE, nom et département publics. Aucune coordonnée, aucune adresse.
- Chaque profil VigiEau est une subentry `restrictions`, avec `unique_id` = profil (un profil par lieu). Données : profil, types d'eau, thématiques, mode de localisation et, seulement pour le centre public de la commune, ce point public.
- La commune d'un lieu ne change pas : la reconfiguration de l'entrée est refusée et il faut ajouter un nouveau lieu. Le profil d'une subentry ne change pas ; ses types, ses thématiques et sa localisation se reconfigurent.
- Seules les entrées `location` proposent des subentries et n'ont pas d'options. Les entrées existantes (piézomètres, rivières, UDI) restent identiques : aucune migration.
- Identifiants des futures entités (#55) : `<subentry_id>:<type d'eau>:<clé de thématique>`, où la clé est un slug ASCII stable du libellé VigiEau (`restrictions_profile.theme_key`).

## Complément du 17 décembre 2026 — vigilance crues (#58)

Décision du mainteneur : une subentry `vigilance` par lieu au plus (`unique_id` « vigilance »), qui porte la liste des tronçons Vigicrues suivis (`{code, name, origin}`, 1 à 10). Après le choix de la commune, l’utilisateur choisit la première subentry (restrictions ou vigilance), si bien qu’un lieu peut ne suivre que la vigilance. Les tronçons se reconfigurent ; la subentry garde son identité. Identifiants prévus pour les entités de #59 : `<subentry_id>:section:<code>`. Un tronçon retiré retirera son entité, sans purge du Recorder.

## Alternatives

- Un `entry_type` par profil : cohérent avec les modules existants, mais deux profils d'un même lieu deviennent deux entrées sans lien.
- Migrer tous les modules vers une entrée par lieu : changement transverse, risque sur les identifiants et Recorder des entrées en service. Écarté de #54.

## Conséquences

- Deux régimes coexistent : entrées par station pour les modules existants, lieu avec subentries pour les restrictions, puis éventuellement Vigicrues (#59).
- Collecte (#55) : une requête VigiEau par profil (le profil filtre les usages côté serveur), toutes les 6 h, par un collecteur partagé par l'intégration (Retry-After commun) ; un coordinateur par subentry, pannes isolées. Un changement de subentry recharge le lieu.
- Supprimer une subentry supprime ses entités et son appareil (mécanisme natif de HA) ; retirer une thématique ou un type retire l'entité concernée. Le Recorder n'est jamais purgé par l'intégration.
- Les entrées lieu n'ont toujours pas d'options : la cadence de 6 h est fixe (décision du mainteneur du 17 décembre 2026).

## Validation

Tests HA natifs `tests/ha/test_restrictions_flow.py` sur 2026.10.3 et 2026.10.4 : création du lieu et de son premier profil, ajout, doublon de profil, reconfiguration, chargement sans entité, absence d'options, entrées existantes sans subentry.

**English.** A `location` entry (one commune, `location:<INSEE>`, no coordinates) holds one `restrictions` subentry per VigiEau profile. The commune and the profile are identities and cannot change; water types, themes and location mode can be reconfigured. Existing station entries are unchanged and not migrated. Future entity IDs: `<subentry_id>:<water type>:<theme key>`. Since #58, at most one `vigilance` subentry per place holds the followed Vigicrues sections; #59 entity IDs will be `<subentry_id>:section:<code>`.
