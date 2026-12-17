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
