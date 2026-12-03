# Préparation de l’import historique / Historical import preparation

## Français

Première étape du #68. Le calcul prépare les statistiques horaires d’une station à partir d’une fenêtre ADES complète. Il associe chaque valeur à l’heure UTC de sa mesure et calcule une moyenne arithmétique, un minimum, un maximum et un effectif par grandeur. Il omet les valeurs absentes, ne crée aucune valeur pour les heures vides et déduplique les observations identiques au même instant. Un conflit sur le même instant interrompt le lot.

Le prototype retient uniquement les observations qualifiées « Correcte » et dont le statut indique un contrôle de niveau 1 ou 2, libellés relevés dans l’exemple officiel Hub’Eau et dans la réponse de Bourgueil. Il compte à part les observations écartées par cette règle. Celle-ci devra être validée sur une couverture plus large avant activation. Les résultats décrivent les mesures disponibles dans l’heure et ne sont pas des moyennes pondérées par le temps. [Contrat Recorder](adr/HISTORICAL_STATISTICS.md) · [Preuves Hub’Eau](api/PIEZOMETRY_EVIDENCE.md) · [Documentation Hub’Eau](https://hubeau.eaufrance.fr/page/api-piezometrie).

Le moteur en brouillon séquence des lots de sept jours UTC au maximum. Il sérialise les deux grandeurs ensemble par station dans une instance partagée. Les ports de stockage et d’écriture sont injectés. Le checkpoint avance après confirmation de l’écriture ou après une fenêtre vide. Une interruption avant le checkpoint rejoue le lot complet. Les tests simulent une nouvelle instance, une erreur de stockage et une annulation pendant l’écriture. Les adaptateurs Home Assistant et l’activation explicite restent à intégrer. Une suppression amont ou un changement de qualification nécessite une politique de resynchronisation avant tout écrasement.

## English

The offline prototype creates hourly UTC summaries for one ADES station. It calculates arithmetic mean, minimum, maximum and sample count per quantity. Missing values and empty hours yield no statistics. Identical observations at the same instant are counted once. Conflicting observations fail the batch.

The proposed eligibility rule accepts only observations marked correct and controlled at level 1 or 2, based on the official example and the Bourgueil response. Exclusions are counted separately. The draft engine batches complete UTC days, serializes jobs per station and advances its checkpoint only after the injected writer confirms success. Tests use isolated adapters to exercise cancellation and restart. Home Assistant persistence, the Recorder writer and opt-in remain implementation work.
