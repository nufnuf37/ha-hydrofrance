# Tendances piézométriques / Groundwater trends

## Français

Prototype de calcul pour le #69. Les comparaisons portent sur une station, une grandeur et un flux source à la fois. Le point final est la mesure la plus récente du jeu de données. Le point de comparaison est la mesure disponible la plus proche de la cible. En cas d’égalité, le calcul retient le point antérieur. Les durées sont des intervalles UTC.

| Variation demandée | Écart maximal autour du point de comparaison |
|---|---:|
| 24 h | 3 h |
| 7 j | 12 h |
| 30 j | 24 h |

Ces tolérances sont des paramètres proposés pour le prototype, à valider sur plusieurs chroniques. Un point terminal vide ou l’absence de point admissible supprime le résultat correspondant. Le résultat donne les deux horodatages effectifs et le nombre de mesures distinctes et non nulles entre eux. Ce nombre renseigne l’échantillon observé. Il ne garantit pas une mesure pendant chaque heure ou chaque jour de l’intervalle. La variation est positive lors d’une remontée de nappe, que le calcul utilise une diminution de la profondeur ou une augmentation de l’altitude NGF.

Le prototype ne réalise aucune interpolation et ne modifie aucun état Home Assistant. Avant affichage, définir avec des données réelles la fraîcheur exigée au point final et l’indication de couverture pour l’utilisateur. Les résultats d’un flux ADES et ceux du temps réel nécessitent des identités de série distinctes.

## English

The calculation compares observations of one quantity from a single station and source feed. It anchors to the newest observation and picks the available reading closest to each UTC lookback target. Ties use the earlier reading. The proposed endpoint tolerances are 3 hours for 24 hours, 12 hours for 7 days and 24 hours for 30 days.

Missing endpoints produce no result. Returned values include both actual measurement times and the number of distinct usable samples between them. The count describes the observed sample. It cannot establish continuous coverage. A positive difference means that the groundwater level rose, including when depth decreased. This offline prototype performs no interpolation. Live freshness and coverage rules remain to be validated before any Home Assistant display.
