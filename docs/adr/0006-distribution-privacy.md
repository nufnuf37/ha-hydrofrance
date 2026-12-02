# ADR-0006 — Distribution privée et compatibilité
Statut : proposé. Issues #18 #93 #94 #95 #97 #98.
## Contexte
Le dépôt est privé pendant le développement. Les règles HACS et HA évoluent ; la licence et la version minimale doivent être confirmées.
## Décision proposée
Développement privé, tests en instance isolée et installation privée documentée après vérification des mécanismes supportés. Pas de publication, changement de visibilité, soumission catalogue ni artefact externe sans autorisation explicite. Aucune télémétrie propre ; données domestiques non transmises aux fournisseurs. Licence Apache-2.0 proposée, vérifier licence existante et accord avant modification. Matrice HA/Python fondée sur exigences réelles.
## Alternatives
Publication précoce : non autorisée. Dépendance à infrastructure personnelle : exclue. Version minimale arbitraire : risque de compatibilité.
## Conséquences
Certaines validations de catalogue pourront attendre une décision de publication ; tests privés et dry-run CI en amont. Audit licences, confidentialité et historique Git avant ouverture.
## Validation
#93 : procédure privée reproductible et matrice datée. #95 : audit sécurité et licences. #98 : décision explicite du propriétaire.
