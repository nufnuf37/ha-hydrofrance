# HydroFrance — Vision produit

Observatoire du cycle de l’eau pour Home Assistant, destiné aux particuliers en France. Développement privé jusqu’à décision explicite de publication.

## Principes
- Configuration graphique sans YAML, multi-localisation et multi-station, modules facultatifs.
- Sources officielles, provenance et date des observations, aucune télémétrie propre.
- Distinguer ressources locales et ressources alimentant le réseau potable ; aucune association déduite de la seule proximité.
- Ne jamais transformer une donnée absente ou sous le seuil de quantification en zéro ; distinguer indisponibilité, ancienneté et non-conformité officielle.
- Pas de décision sanitaire ou de sécurité fondée uniquement sur des capteurs distants.

## Piliers
1. Resources : communes, UDI, captages, aquifères, provenance.
2. Monitoring : nappes, cours d’eau, pluviométrie, tendances.
3. Quality : eau potable, nappes, rivières.
4. Vigilance : restrictions VigiEau, crues Vigicrues.
5. Consumption : consommation locale, tarifs et performance SISPEA.

## MVP
Découverte géographique, sélection confirmée de piézomètres, profondeur et altitude, date réelle et diagnostic de fraîcheur. Une installation HA native sans service externe propre ni carte obligatoire.

Les contrats API, conditions de réutilisation et compatibilités HA/HACS doivent être validés avant implémentation. Les données de démonstration sont fictives et ne contiennent aucune adresse personnelle.
