# ADR-0002 — Configuration et identité des séries
Statut : proposé. Issues #21 #23 #24 #28.
## Contexte
Une même station peut intéresser plusieurs lieux. Renommer ou changer de lieu ne doit pas mélanger les historiques.
## Décision proposée
Identité d'observation fondée sur fournisseur, namespace, identifiant officiel, paramètre et contexte pertinent. Identité de configuration distincte, locale et opaque. Prototyper config entry par lieu avec subentries si HA cible les supporte ; sinon alternative explicite. Pour une même série partagée, éviter la duplication d'entités ou définir une identité d'instance stable sans dupliquer l'historique analytique. Ne jamais utiliser un libellé comme unique_id.
## Alternatives
Une entry par station simplifie certains coordinators mais complique la vision d'un lieu ; une entry globale complique reconfiguration et isolation. IDs par nom : instables.
## Conséquences
Règles de collision, suppression et partage à préciser avant première release ; migration testée. Changement de station = nouvelle série. Pas de remplacement silencieux.
## Validation
Prototype HA, tests deux lieux même station, ajout/suppression, renommage, migration, historique et registry.
