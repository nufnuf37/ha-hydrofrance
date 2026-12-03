# Tendances piézométriques / Groundwater trends

## Français

Prototype de calcul pour le #69. Les comparaisons portent sur une station, une grandeur et un flux source à la fois. Le point final est la mesure la plus récente du jeu de données. Le point de comparaison est la mesure disponible la plus proche de la cible. En cas d’égalité, le calcul retient le point antérieur. Les durées sont des intervalles UTC.

| Variation demandée | Écart maximal autour du point de comparaison |
|---|---:|
| 24 h | 3 h |
| 7 j | 12 h |
| 30 j | 24 h |

Ces tolérances sont des paramètres proposés pour le prototype, à valider sur plusieurs chroniques. Un point terminal vide ou l’absence de point admissible supprime le résultat correspondant. Le résultat donne les deux horodatages effectifs et le nombre de mesures distinctes et non nulles entre eux. Ce nombre renseigne l’échantillon observé. Il ne garantit pas une mesure pendant chaque heure ou chaque jour de l’intervalle. La variation est positive lors d’une remontée de nappe, que le calcul utilise une diminution de la profondeur ou une augmentation de l’altitude NGF.

### Capteurs Home Assistant

Après un [import ADES](HISTORICAL_IMPORT.md), ouvrir les options de la station et activer **Tendances de profondeur ADES**. Cette option est désactivée par défaut. La modifier recharge la station. Les trois capteurs lisent uniquement la série externe ADES de profondeur dans Recorder, avec une actualisation horaire. Une valeur positive indique une remontée de la nappe.

Les capteurs comparent des **moyennes horaires** au dernier point ADES importé, même si celui-ci est ancien. Ils affichent l’heure UTC de chaque extrémité et le nombre d’heures avec des données dans l’intervalle. Ce nombre ne mesure pas une couverture continue. Un capteur reste indisponible si le point de comparaison manque. Aucune interpolation ni collecte historique automatique n’est effectuée.


### Contrôle sur deux chroniques publiques

Le 3 décembre 2026, les dates de comparaison ont été vérifiées sur les réponses ADES pour les observations du 2 novembre jusqu’au 3 décembre 2025 à 00 h UTC inclus. Les écarts ci-dessous sont mesurés entre le point de comparaison retenu et la cible.

| Station | Observations de profondeur | Écart à 24 h | Écart à 7 j | Écart à 30 j |
|---|---:|---:|---:|---:|
| BSS001HMAP | 32 | +2 h | +3 h | −1 h |
| BSS001FHPZ | 31 | +17 h, résultat omis | −4 h | 0 h |

Le point final est celui de chaque chronique. Pour BSS001HMAP, le dernier point est exactement à la coupure du 3 décembre à 00 h UTC. Une vérification dédiée montre que Hub’Eau peut renvoyer ce point dans deux fenêtres adjacentes. Ces deux extraits montrent l’effet du seuil de 3 h sur le résultat de 24 h. Ils ne suffisent pas à généraliser les seuils à toutes les stations.

## English

The calculation compares observations of one quantity from a single station and source feed. It anchors to the newest observation and picks the available reading closest to each UTC lookback target. Ties use the earlier reading. The proposed endpoint tolerances are 3 hours for 24 hours, 12 hours for 7 days and 24 hours for 30 days.

Missing endpoints produce no result. Returned values include both actual measurement times and the number of distinct usable samples between them. The count describes the observed sample. It cannot establish continuous coverage. A positive difference means that the groundwater level rose, including when depth decreased. After an [ADES import](HISTORICAL_IMPORT.md), enable **ADES depth trends** from the station options to add 24-hour, 7-day and 30-day sensors. The option defaults to off. Changing it reloads the station. The sensors read only the imported ADES depth series in Recorder and refresh hourly. They compare hourly means against the latest imported hour, which may be old. Attributes report both UTC hours and the number of hours with usable means. Missing comparison points leave the corresponding sensors unavailable. The calculation does not interpolate or trigger an import.
