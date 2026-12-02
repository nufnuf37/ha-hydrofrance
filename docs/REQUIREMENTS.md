# Cahier des charges fonctionnel
Statut : spécification initiale, évolutive. Références : [vision](PRODUCT_VISION.md), [roadmap](ROADMAP.md), [backlog](BACKLOG.md). Les exigences ci-dessous ne décrivent pas des fonctionnalités déjà implémentées.

## Exigences transversales
| ID | Exigence | Acceptation |
|---|---|---|
| R-01 | Configuration graphique native, sans YAML ni serveur HydroFrance | Installation neuve depuis UI et désinstallation testées |
| R-02 | Modules indépendants et facultatifs, plusieurs lieux et stations | Un utilisateur peut activer uniquement qualité potable ou piézométrie ; panne isolée |
| R-03 | Choix explicite des ressources | Aucun remplacement automatique de station/UDI ; distance et provenance visibles |
| R-04 | Identité stable des séries | Renommer un lieu ou appareil ne perd pas l'historique ; changer de station crée une autre série |
| R-05 | Qualité des données | Source, date réelle, qualification, unité et ancienneté accessibles ; aucun zéro de substitution |
| R-06 | Résilience | Timeout, 429, 5xx, pagination, schéma invalide, reprise et déchargement testés |
| R-07 | Confidentialité | Pas de télémétrie propre, données personnelles expurgées des diagnostics |
| R-08 | Interopérabilité HA | Entités natives, Recorder et automatisations, cartes personnalisées facultatives |
| R-09 | Accessibilité | Français/anglais, messages d'erreur compréhensibles, pas de dépendance à la couleur seule |
| R-10 | Distribution | Installation privée documentée, aucune publication sans décision explicite |

## Périmètre par module
| Module | Données et interactions | Versions / issues |
|---|---|---|
| Resources | Commune INSEE, aquifères locaux BDLISA, réseaux UDI, ressources alimentant le réseau, preuves et validité, sélection manuelle | v0.1–0.2, #4 #5 |
| Monitoring | Profondeur et altitude des nappes, hauteur et débit des rivières, pluviométrie locale ou publique, tendances | v0.1–0.7, #6 #7 #11 #12 |
| Quality | Analyses ARS par UDI, conformité officielle, TH, TAC, minéraux, nitrates, pesticides, PFAS, métaux, microbiologie ; analyses environnementales séparées | v0.3–0.8, #8 #10 |
| Vigilance | VigiEau par usage/profil/origine, arrêté, dates et exceptions ; vigilance Vigicrues par tronçon | v0.5, #9 |
| Consumption | Tarifs SISPEA millésimés, rendement, volumes annuels BNPE, compteur HA et estimation du coût | v0.9, #13 |
| Présentation | Cartes natives, carte facultative, graphiques et blueprints opt-in | v0.9, #14 |

## Règles métier
- Les aquifères sous un lieu et ceux alimentant son réseau peuvent être différents. Un rapprochement par proximité ne prouve pas une connexion.
- Pour une nappe, profondeur décroissante = remontée, à référentiel constant. L'altitude piézométrique est distincte de la profondeur d'investigation.
- Les mesures censurées (< seuil) conservent leur opérateur et seuil ; les statistiques doivent expliciter leur traitement. Une mesure non effectuée est inconnue.
- La conformité ARS est une conclusion officielle datée, pas un score reconstruit. Les analyses de nappe ou rivière n'établissent pas la potabilité.
- Les restrictions conditionnelles ne sont pas des autorisations simples. Source indisponible ne signifie pas absence de restriction.
- Une vigilance officielle ne constitue pas une prédiction d'inondation à l'adresse.
- Les cumuls de pluie exigent couverture et gestion des resets ; les tendances exigent fenêtres et tolérance documentées.
- Les tarifs et volumes annuels ne sont pas des mesures instantanées. Le coût estimé n'est pas une facture.

## MVP v0.1
Entrée graphique, recherche de piézomètres autour d'un lieu, sélection confirmée, collecte temps réel, deux mesures principales et diagnostics, Recorder et exemple Lovelace. Critères #19 #23–#29. Rayon proposé 20 km, polling proposé 3 h, obsolescence proposée 48 h. Ces valeurs doivent être validées et configurables.
## Hors périmètre initial
Commande automatique d'équipements, prévisions propriétaires de crue, service cloud central obligatoire, diagnostic sanitaire individuel, garantie de couverture nationale, IPS non validé, modification SQL directe de Recorder.
