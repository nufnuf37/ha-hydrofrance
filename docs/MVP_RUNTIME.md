# Première intégration piézométrique — candidate de développement

Cette branche introduit un ConfigFlow graphique, une entrée par station BSS, un coordinator par entrée et un collecteur partagé par installation. Les coordonnées du domicile sont modifiables et transmises à Hub'Eau uniquement pour la découverte ; elles ne sont pas persistées. Une station doit avoir au moins une grandeur exploitable et une observation de moins de 48 heures au moment du choix. Aucun remplacement automatique. Les entités sont profondeur (m), altitude NGF (m), date de mesure, source indisponible, données obsolètes. Les mesures obsolètes ou la panne de collecte rendent les capteurs numériques indisponibles ; le dernier horodatage reste accessible en cas de panne. Les états de fraîcheur sont réévalués lors du cycle coordinator de cinq minutes, tandis que le cache limite la collecte réseau normale à environ trois heures. Le délai Retry-After est respecté par le collecteur partagé. Le diagnostic n'expose pas les coordonnées ni les réponses brutes.

Limites : sélection par station, pas encore de gestion multi-modules, OptionsFlow, réglages d'intervalle par lieu, historique importé, classement par télémétrie de toutes les stations ou API Géo dans le parcours graphique. Les noms d'appareils sont provisoires. Les tests HA utilisent des API simulées ; une recette réelle sur HA DEV reste requise. Version de manifeste 0.0.1 conservée tant que la recette n'est pas terminée. Ne pas installer sur la production. BDLISA WPS et qualité de l'eau restent à qualifier.

Après validation CI, sur le clone de la sandbox uniquement :
git fetch origin
git switch dev/ha-piezometry-mvp
git pull --ff-only
export HA_VERSION=2026.10.4
docker compose -f dev/compose.yaml restart homeassistant
Ouvrir http://localhost:8124, Paramètres > Appareils et services > Ajouter une intégration > HydroFrance. Si la sandbox a été installée autrement, monter ou copier le dossier custom_components/hydrofrance dans son propre dossier /config, puis redémarrer. Aucun token HA ou HACS nécessaire.
