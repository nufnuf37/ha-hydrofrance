# Journal des changements

## En développement

### Configuration et piézométrie

- Configuration graphique par domicile, coordonnées, commune ou identifiant BSS, avec sélection explicite de la station.
- Cinq entités natives par station, métadonnées publiques, diagnostics et réglages de cadence et de fraîcheur.
- Déploiement automatique sur le bac à sable Home Assistant DEV.

### Hydrométrie

- Qualification des contrats Hub’Eau Hydrométrie v2 et fixtures publiques (Loire et Cher à Tours, Choisille à Fondettes).
- Adaptateur Hub’Eau Hydrométrie : hauteur et débit en unités SI, variation sur 24 h, collecte partagée.
- Configuration d’une station de rivière : recherche par domicile, coordonnées, commune ou code, filtre par rivière, options de cadence et de fraîcheur.
- Capteurs de rivière : hauteur, débit, variations sur 24 h, date de mesure, diagnostics de source et de fraîcheur, attribution des données et lien Hydroportail.

### Statistiques ADES

- Import à la demande par lots UTC, avec progression, annulation et reprise par checkpoint après confirmation Recorder.
- Cartes de statistiques externes et tendances de profondeur facultatives sur 24 h, 7 j et 30 j.
- Vérification pluriannuelle sur SQLite et relecture bornée en cas de confirmation Recorder prématurée.

Les preuves, les commits et les limites sont suivis dans [l’état du projet](docs/PROJECT_STATUS.md).
