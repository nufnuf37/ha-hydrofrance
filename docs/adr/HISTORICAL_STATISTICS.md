# Historique Hub’Eau et séries Recorder

Statut proposé, 3 décembre 2026. Tickets #66, #67 et #68.

Les capteurs piézométriques actuels conservent leurs identifiants. Leurs statistiques natives représentent les états collectés par Home Assistant. La chronique historique ADES fournit des observations horodatées en amont et peut contenir des mesures contrôlées ou révisées. Les deux séries peuvent couvrir la même période et ont des règles d’agrégation différentes.

## Décision proposée

Utiliser des séries externes distinctes par station et grandeur, par exemple `hydrofrance:bss001hmap_groundwater_depth`. Employer la source `hydrofrance`, les mètres, la classe de conversion `distance`, une moyenne arithmétique et aucun cumul. Afficher explicitement l’origine de ces séries lorsqu’elles seront proposées dans le tableau de bord.

L’interface Python `async_add_external_statistics` de HA 2026.10.4 place des statistiques horaires dans la file Recorder. Le champ `start` accepte un horodatage doté d’un fuseau et aligné à l’heure. Le test de contrat vérifie la répétition d’un lot, la correction d’une heure et la coexistence avec une série native synthétique sur la même période. Il utilise un Recorder de test isolé et les interfaces Home Assistant. La [notification officielle sur l’API](https://contributors.home-assistant.io/blog/2025/10/16/recorder-statistics-api-changes/) décrit `mean_type` et `unit_class`.

## Conditions d’un futur import

- Activer l’import sur demande, par station et sur une fenêtre bornée. Écrire des lots bornés, sérialiser les importations de la même série et journaliser le point de reprise après confirmation du lot.
- Convertir les horodatages confirmés en heures UTC. Pour une heure comportant plusieurs observations admissibles, documenter comment calculer min, max et moyenne des observations, ainsi que la gestion des mesures révisées. Laisser vides les heures sans donnée et signaler les périodes de couverture partielle.
- Une correction d’heure doit être calculée à partir du lot complet des observations admissibles de cette heure. La suppression d’une observation source et les conflits de qualification restent à étudier avant de choisir une politique de resynchronisation.
- Conserver séparément les statistiques horaires natives et externes, même en cas de recouvrement. L’option consistant à écrire dans la série native présente un risque d’écrasement et mélangerait des valeurs construites sur des bases différentes. L’import complet et son annulation relèvent du #68.
