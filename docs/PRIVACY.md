# Confidentialité et sécurité des données
Statut : politique de conception interne, à auditer avant publication (#95). Ne constitue pas une déclaration de conformité juridique certifiée.
## Données traitées
| Donnée | Usage | Destination proposée |
|---|---|---|
| Coordonnées/adresse du lieu | géocodage, découverte et restrictions | HA local et fournisseurs nécessaires selon module |
| Code INSEE / UDI / station | requêtes de données publiques | fournisseurs concernés |
| Profil et origine de l'eau | restrictions | VigiEau si nécessaire |
| Clé météo facultative | authentification | fournisseur météo uniquement |
| Consommation, entité locale | statistiques et estimation | HA local uniquement |
| Cache et checkpoints | fonctionnement et imports | stockage HA local |
Pas de télémétrie propre, publicité, compte HydroFrance obligatoire ou serveur central requis. Les fournisseurs externes peuvent néanmoins journaliser les requêtes et l'adresse IP ; les coordonnées ne restent donc pas exclusivement locales si une découverte distante est utilisée.
## Minimisation
Informer avant envoi de coordonnées ou adresse. Privilégier code commune ou identifiant de station si suffisant ; ne pas transmettre consommation, nom du domicile ou entity_id aux API publiques. Ne pas envoyer de localisation à un module désactivé. Ne jamais collecter de clé en clair dans YAML ou documentation ; stockage selon mécanismes HA supportés, sans promettre chiffrement au repos non vérifié.
## Diagnostics et logs
Expurger récursivement coordonnées, adresse, labels privés, tokens, clés, en-têtes auth, URL et paramètres sensibles, identifiants locaux et consommation. Utiliser liste d'autorisation pour diagnostics exportés ; un message HTTP fournisseur peut contenir des données personnelles. Tests de fuite via captures logs et fixtures. Pas de payload complet en logs par défaut.
## Sécurité réseau
HTTPS, validation TLS active, endpoints officiels contrôlés, timeout, taille de réponse et pagination bornées ; ne pas accepter URL arbitraire utilisateur sans revue SSRF. Respecter Retry-After ; pas de contournement de quotas. Ne pas exécuter texte ou contenu issu d'une API. Valider schémas et nombres finis.
## Conservation et suppression
Cache borné et durée documentée par source ; supprimer stockage propre lors de suppression config entry selon politique HA vérifiée. Ne pas effacer silencieusement les historiques Recorder ou entités d'autres intégrations ; expliquer les actions utilisateur nécessaires. Export diagnostic volontaire uniquement.
## Données ouvertes
Respecter licence, attribution, millésime et restrictions de diffusion. Ne pas publier des coordonnées de captages non autorisées ni réidentifier des adresses à partir de contributions. Le registre complémentaire n'accepte que preuves publiques publiables, sans informations personnelles.
## Publication
Dépôt privé jusqu'à accord explicite. Revue des dépendances, secrets, historique Git et artefacts avant toute ouverture. Canal de signalement sécurité à définir avec le propriétaire. Aucun token ni donnée domestique dans les exemples ou tests.

## Hôtes contactés (filtrage sortant)

Relevé dans le code le 18 décembre 2026 (listes `allowed_hosts` des clients HTTP et constantes d’hôte). La liste ne couvre que les flux de cette intégration, pas ceux de HA. Toutes les requêtes passent en HTTPS (TCP 443) ; chaque client refuse un autre hôte, un autre port ou un autre schéma, et ne suit pas les redirections (`allow_redirects=False`). Le filtrage doit se faire par nom d’hôte, avec la résolution DNS de ces noms, car les adresses IP des services peuvent changer. Un hôte bloqué fait échouer la fonction concernée, sans repli vers un autre hôte. Les phases #59 et #60 ajouteront des collectes Vigicrues : ce tableau sera mis à jour avec elles.

| Hôte | Fonction | Moment | Données envoyées |
|---|---|---|---|
| `hubeau.eaufrance.fr` | piézométrie, hydrométrie | configuration ; collecte toutes les 5 minutes par entrée ; import historique sur demande | à la configuration, boîte autour du centre de la commune ou de la position du domicile HA si l’étape « domicile » ou le parcours « Mon domicile » (#246) est choisi ; à la collecte, code BSS ou code de station ; à l’import, code BSS et dates. Une boîte centrée sur le domicile permet d’en déduire la position approchée |
| `geo.api.gouv.fr` | recherche de commune, commune contenant un point | configuration seulement | nom ou code postal saisi ; position du domicile HA, une fois par action, si elle est choisie (#54), dont la commune du domicile du parcours « Mon domicile » (#246) |
| `reseau.eaufrance.fr` | aquifère BDLISA (WPS) | configuration piézométrie, si l’option est cochée | centre public de la commune |
| `api.vigieau.gouv.fr` | restrictions d’eau | configuration ; collecte toutes les 5 minutes | code INSEE et profil ; après un 409, au choix, centre de la commune ou position du domicile (#54, #55) |
| `www.vigicrues.gouv.fr` | référentiel des tronçons | configuration (#58) | aucun paramètre |
| `services.sandre.eaufrance.fr` | tronçons proches (WFS) | configuration (#58) | boîte de 10 km autour du centre de la commune |
| `tabular-api.data.gouv.fr` | réseaux d’une commune, prélèvements récents | configuration de l’eau potable, y compris « Mon domicile » | code INSEE, code de réseau |
| `www.data.gouv.fr` | catalogue des archives qualité (DIS) | collecte qualité (toutes les 24 heures par défaut) | aucune coordonnée ni code de lieu |
| `static.data.gouv.fr` | archives départementales DIS, lues par plages d’octets | collecte qualité | aucune coordonnée ; le fichier lu indique le département |
| `www.data.gouv.fr`, `tabular-api.data.gouv.fr` | pluie quotidienne sans clé, facultative (#63) | configuration ; collecte toutes les 6 heures, seulement si une station est suivie sans clé | département, identifiant de station, dates |
| `public-api.meteofrance.fr` | pluie quotidienne, facultative (#63) | configuration ; collecte toutes les 6 heures, seulement si une station est suivie avec une clé | clé API de l’utilisateur (en-tête), département, identifiant de station, dates |

Liens seulement, jamais contactés par l’intégration : `regleau.s3.gra.perf.cloud.ovh.net` (arrêtés VigiEau), `vigieau.gouv.fr`, `ades.eaufrance.fr`, `www.hydro.eaufrance.fr`, `www.eaudeparis.fr`, `infoterre.brgm.fr`. Le navigateur de l’utilisateur les ouvre s’il clique dessus.

## Impact Recorder

Les états des entités suivent la configuration Recorder de HA. L’import historique (`hydrofrance.import_history`) n’a lieu que sur demande d’un administrateur : une station et 1 à 366 jours par appel, deux séries horaires (profondeur et cote NGF), soit au plus 17 568 lignes par appel. La mesure DEV du 4 décembre 2026 a importé deux fenêtres annuelles adjacentes d’une même station (731 jours, 35 088 lignes) en 72,666 s (voir [l’import historique](HISTORICAL_IMPORT.md)). Faire une sauvegarde HA avant un import long. La suppression d’une entrée ne supprime ni l’historique natif ni les statistiques importées : utiliser les outils de purge de HA.

## Restrictions d’eau (#54)

| Donnée | Envoyée à | Enregistrée |
|---|---|---|
| Nom de commune ou code postal recherché | API Géo | non |
| Position du domicile HA (commune du domicile, ou vérification après un 409) | API Géo, une fois par action | non |
| Code INSEE, profil | VigiEau à chaque vérification | oui (entrée et subentry) |
| Centre public de la commune (après un 409, au choix) | VigiEau, dès la validation de l’étape puis à chaque collecte (#55) | oui, point public |
| Position du domicile (après un 409, au choix) | API Géo puis VigiEau, dès la validation de l’étape ; VigiEau à chaque collecte (#55) | non, relue dans HA |
| Origine de l’eau, thématiques | aucun service | oui |

Les journaux ne contiennent que des types d’exception et des issues (`usable`, `ambiguous`, `unsupported`). Le diagnostic ne contient ni code INSEE, ni nom de commune, ni coordonnée ; il ne reprend que des valeurs connues (profils, types, thématiques du catalogue) et compte les autres libellés sans les recopier (tests natifs `test_restrictions_flow.py`).

## Vigilance crues (#58)

| Donnée | Envoyée à | Enregistrée |
|---|---|---|
| Centre public de la commune (API Géo) | WFS du Sandre, sous forme de boîte de 10 km, à chaque affichage de l’étape | non |
| Liste des tronçons | aucune requête : le référentiel Vigicrues est lu en entier, sans paramètre | oui : code, nom et origine des tronçons choisis |

Aucune position du domicile n’est utilisée. Les journaux ne contiennent que des types d’exception et des compteurs ; le diagnostic donne le nombre de tronçons, pas leurs codes, qui situent le lieu le long d’une rivière (test natif `test_vigilance_flow.py`).

## Mon domicile (#246)

| Donnée | Envoyée à | Enregistrée |
|---|---|---|
| Position du domicile HA | Hub’Eau (boîte de recherche des nappes et des rivières) et API Géo (commune du domicile), une fois par parcours, seulement pour les modules cochés | non |
| Code INSEE de la commune du domicile | fichier DIS (tabular-api.data.gouv.fr), VigiEau | oui, comme les parcours détaillés |
| Centre public de la commune | WFS du Sandre (boîte de 10 km) | non |
| Position du domicile, après un 409 et si l’utilisateur la choisit | API Géo puis VigiEau, comme le parcours détaillé | non, empreinte seule |

Les entrées créées sont celles des parcours détaillés : aucune coordonnée du domicile, ni distance, ni libellé de recherche. Les journaux ne contiennent que des types d’exception, des issues VigiEau et des comptes, jamais un code ni une position (test natif `test_my_home_flow.py`).

## Nappe du captage (#240)

| Donnée | Envoyée à | Enregistrée |
|---|---|---|
| Code INSEE de la commune de l’entrée d’eau potable | API Géo, pour son centre public | déjà dans cette entrée |
| Centre public de la commune (boîte de 50 km) et code BDLISA confirmé | Hub’Eau | non |

La position du domicile n’est pas utilisée.

## Pluie (#61 à #65)

| Donnée | Envoyée à | Enregistrée |
|---|---|---|
| Pluviomètre Home Assistant | personne : lecture locale des statistiques | identifiant du capteur |
| Clé API Météo-France, seulement si l’utilisateur en donne une | public-api.meteofrance.fr, en en-tête seulement | oui, dans l'entrée de configuration de Home Assistant |
| Nom de commune ou code postal | API Géo | non |
| Département, puis identifiant de la station choisie | avec clé : public-api.meteofrance.fr ; sans clé : www.data.gouv.fr et tabular-api.data.gouv.fr | station : oui |

La clé n'apparaît ni dans une URL, ni dans le journal, ni dans le diagnostic, ni dans un formulaire prérempli (tests `test_meteofrance.py`, `test_rainfall.py`). Comme tout secret d'intégration, Home Assistant la garde en clair dans son dossier de configuration et ses sauvegardes. Aucun appel à Météo-France sans entrée de ce type.

## Stations pseudonymisées / Pseudonymised stations

La commune et les stations du mainteneur sont remplacées par des pseudonymes dans les tests et la documentation : Ville-Exemple (`99123`), les stations de rivière `Z990000001` et `Z990000101`, le piézomètre `BSS999TEST` et sa commune Commune-Exemple. Les valeurs mesurées des fixtures sont réelles ; codes, noms, communes et coordonnées ne le sont pas.

The maintainer's municipality and stations are replaced by these pseudonyms in tests and docs; fixture values are real, codes, names, municipalities and coordinates are not.
