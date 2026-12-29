# Journal des changements

## 0.8.0 — 2026-12-29

### Nouveauté

- Pluie : nouveau choix du menu, « Cumuls de pluie » (#61 à #65). Deux sources, jamais fusionnées :
  - **votre pluviomètre** dans Home Assistant : cumuls sur 24 heures, 7, 30 et 90 jours, calculés depuis les statistiques que Home Assistant garde déjà. Le passé du capteur est donc disponible tout de suite, et rien ne sort de l'installation ;
  - **une station Météo-France**, facultative : pluie du dernier jour publié, puis cumuls sur 7, 30 et 90 jours. Deux accès au choix :
    - **sans clé** : données ouvertes de data.gouv.fr, sans inscription. Les dernières valeurs ont en général deux ou trois jours ;
    - **avec votre clé API gratuite** : Météo-France est interrogé directement, les derniers jours peuvent arriver plus tôt. La clé n'est envoyée qu'à Météo-France, et n'apparaît ni dans le journal ni dans le diagnostic.
    - On ajoute, change ou retire la clé avec « Reconfigurer », sans perdre les entités ni l'historique.
- Un cumul n'est donné que si au moins 90 % de la période est documentée. Sinon il est inconnu, avec la raison, la part couverte et le cumul partiel en attributs. Un trou n'est jamais compté comme du temps sec.
- Un capteur ambigu (hauteur en `measurement`) est refusé plutôt que deviné.
- Clé refusée ou expirée : Home Assistant en demande une autre, ou propose de continuer sans clé. Toutes les stations qui l'utilisaient suivent.
- Aucune entité existante ne change, et il n'y a pas de migration.

### Limite

- L'accès avec clé est écrit d'après la spécification officielle et testé avec des réponses simulées. Il reste à vérifier avec une vraie clé. L'accès sans clé est vérifié sur les données réelles.

## 0.7.0 — 2026-12-29

### Nouveauté

- Rivières : nouvelle entité « Niveau du débit pour la saison », en 7 niveaux, de « très bas » à « très haut » (#242). Elle compare le dernier débit moyen journalier publié aux débits journaliers de la même station à la même période (15 jours avant et après) sur les 30 dernières années.
  - Il faut au moins 15 années de référence. Sinon, l'état est inconnu et l'attribut `reason` dit pourquoi : pas de débit journalier, historique trop court ou dernier débit de plus de 4 jours.
  - C'est une description statistique : ni indice officiel, ni seuil de sécheresse, ni vigilance crues.
  - Première lecture d'environ 1 Mo par station, en arrière-plan, relue une fois par mois ; ensuite une petite requête toutes les 6 heures.
- Nappes : nouveau choix du menu, « Suivre la nappe de mon captage » (#240). Il propose les piézomètres qui portent exactement le code BDLISA confirmé dans les réseaux d'eau potable, à moins de 50 km du centre public de la commune. Les stations mesurées depuis moins de 24 heures viennent d'abord, puis les plus proches. Aucune n'est présélectionnée. S'il n'y en a pas, le parcours le dit et propose la recherche par distance.
- Aucun identifiant d'entité ne change, et il n'y a pas de migration. Chaque station de rivière déjà suivie gagne une entité.

## 0.6.9 — 2026-12-27

### Nouveauté

- Les entités de nappe, de réseau d'eau potable, d'analyses de l'eau et de ressource indiquent maintenant l'origine et la licence de leurs données, comme le faisaient déjà les rivières, les restrictions et la vigilance (#180). Une valeur saisie par l'utilisateur n'est attribuée à aucun organisme.
- L'appareil d'un réseau d'eau potable renvoie vers la page officielle des résultats du contrôle sanitaire sur data.gouv.fr. Il n'existe pas de page publique par réseau.
- Le diagnostic d'une entrée liste ses sources, leur licence et leur page officielle (`data_sources`). Cette liste ne contient rien de l'installation.
- Aucun identifiant d'entité ne change, et il n'y a pas de migration.

## 0.6.8 — 2026-12-25

### Nouveauté

- Nouveau premier choix du menu, « Mon domicile (recommandé) » : il configure en un seul parcours la nappe proche, la station de rivière proche, l'eau du robinet, les restrictions d'eau et la vigilance crues du domicile Home Assistant (#246, lot D). On coche les modules, une étape d'attente lance les recherches en parallèle, puis un seul récapitulatif propose les résultats de chaque module.
  - La station de nappe et la station de rivière les plus proches, pas encore configurées, sont présélectionnées, sauf si une station proche du même module est déjà suivie : relancer le parcours n'ajoute rien de lui-même.
  - Un réseau d'eau potable n'est présélectionné que s'il est le seul de la commune.
  - Aucun tronçon de vigilance n'est présélectionné : le plus proche n'est pas forcément celui qui peut inonder le domicile.
- Les entrées et sous-entrées créées sont exactement celles des choix détaillés, qui restent au menu. Ce qui existe déjà n'est pas recréé. Aucune entité existante ne change, et il n'y a pas de migration.
- La position du domicile part seulement vers Hub'Eau (stations proches) et API Géo (commune du domicile). Elle n'est ni enregistrée ni journalisée. VigiEau, le fichier DIS et le Sandre ne reçoivent que la commune ou son centre public, sauf si l'utilisateur choisit le domicile quand la commune est couverte par plusieurs zones d'alerte, comme dans le parcours détaillé.

### Interne

- Les recherches de nappes, de stations de rivière, de tronçons de vigilance et de réseaux d'eau potable sont sorties des étapes de configuration (`home_discovery.py`, `udi_flow.py`). Les choix détaillés les appellent et gardent leur comportement : mêmes candidats, mêmes libellés, mêmes messages et mêmes budgets de temps.
- Une étape `import`, réservée au parcours « Mon domicile », crée les entrées nappe, rivière et eau du robinet à l'identique (même titre, même unique_id, mêmes données). Elle refuse toute autre donnée.

## 0.6.7 — 2026-12-25

### Corrections

- L'intégration a maintenant son icône et son logo : une goutte bleue traversée de deux vagues, dans `custom_components/hydrofrance/brand/`. Home Assistant 2026.3 et plus les affiche au lieu de « icon not available » sur la page de l'intégration et sur les appareils. Il faut redémarrer Home Assistant après la mise à jour, et parfois vider le cache du navigateur (#259).
- Le dessin est original. Il est produit par `scripts/make_brand_icons.py`, qui n'utilise que la bibliothèque standard de Python, sous la licence du dépôt. Aucune entité ne change.

## 0.6.6 — 2026-12-25

### Nouveauté

- Les requêtes vers Hub'Eau, VigiEau, Vigicrues, le Sandre, l'API Géo et le BRGM portent un User-Agent dédié, `HydroFrance/<version> (+https://github.com/nufnuf37/ha-hydrofrance)`, au lieu de celui, générique, de Home Assistant. Les fournisseurs peuvent ainsi reconnaître le trafic de l'intégration et savoir où signaler un problème. La version est lue dans le manifeste, et la chaîne ne contient aucune donnée de l'installation (#239).

## 0.6.5 — 2026-12-25

### Nouveauté

- Nouveau blueprint « HydroFrance — me prévenir pour ce lieu » (`me_prevenir_lieu.yaml`) : une seule automatisation pour plusieurs entités d'un lieu (usages de l'eau, niveau de restriction, vigilance crues, rivière, nappe) au lieu d'une par entité (#246, lot C).
  - Usages et niveau de restriction : on est prévenu d'un changement entre deux états connus. Vigilance crues : mêmes règles et même niveau minimal que le blueprint de vigilance.
  - Rivière et nappe : seuils facultatifs « au-dessus de » et « en dessous de ». On est prévenu au franchissement, puis au retour. Sans seuil, une valeur ne prévient jamais.
  - Comme les autres blueprints, il ne notifie jamais depuis ou vers « inconnu » ou « indisponible ». Notification par défaut en français dans Home Assistant.
- Les deux blueprints existants ne changent pas. Aucune entité ne change.

## 0.6.4 — 2026-12-25

### Corrections

- Étape « Tronçons de vigilance crues » : elle annonçait encore des entités « dans une version ultérieure ». Elle décrit maintenant ce qui est créé (une entité « Vigilance crues » par tronçon, la « Vigilance crues maximale » du lieu) et renvoie au blueprint de notification (#260).
- Les textes de l’interface ne citent plus de numéro de ticket (un test le vérifie).
- Le README montre des captures d’écran (#261).

## 0.6.3 — 2026-12-25

### Corrections

- Tendances de profondeur ADES (24 h, 7 j, 30 j) arrondies au millimètre, la résolution la plus fine publiée par ADES : l’état ne montre plus de résidu comme `0.0100000000000016` (#255).
- Tendances et variations de hauteur et de débit des rivières : un écart nul s’affiche `0.0`, jamais `-0.0` (#255).

## 0.6.2 — 2026-12-24

### Publication

- Dépôt public sur GitHub (https://github.com/nufnuf37/ha-hydrofrance), installable par HACS comme dépôt personnalisé. Le manifeste (documentation, suivi des tickets, `codeowners` @nufnuf37) et l’adresse d’origine des blueprints pointent vers GitHub, pour que l’import marche chez tout le monde.
- README de présentation, modèle de ticket, signalement privé des failles, guide de contribution (GitHub est un miroir du dépôt de développement).
- Aucun changement de comportement ni d’entité.

## 0.6.1 — 2026-12-24

### Moins d’entités par défaut (#246, lot B)

- Restrictions d’eau : un nouveau profil coche par défaut l’eau du robinet et les thèmes « Arroser », « Nettoyer » et « Remplir ou vidanger », les plus courants pour un particulier. Une reconfiguration garde les choix enregistrés.
- Les diagnostics d’état de la collecte (« Source indisponible », « Données obsolètes », « Dernière collecte ») sont désactivés par défaut pour les entités **nouvellement créées** : source indisponible et données obsolètes pour la nappe et la rivière, les trois pour les restrictions et la vigilance. On les réactive dans Paramètres › Entités. Une entité déjà enregistrée garde son état actuel : rien ne change sur une installation existante.
- La date de mesure, l’altitude du zéro de l’échelle et la ressource en eau restent actives.

## 0.6.0 — 2026-12-24

### Vocabulaire (#246, lot A)

- Les noms des entités de restriction écrivent le type d’eau en mots courants : « Arroser · eau du robinet », « Niveau de restriction · eau de surface ». Les `entity_id` déjà créés ne changent pas ; le code (AEP, SUP, SOU) reste dans l’attribut `water_type`.
- Parcours de configuration : « code du point d’eau (BSS) » au lieu d’« identifiant BSS », « année des contrôles sanitaires » au lieu de « millésime DIS », « réseau d’eau potable » au lieu d’« UDI » ; les types d’eau commencent par « Eau du robinet », « Eau de surface », « Eau souterraine ». Les codes restent entre parenthèses.

## 0.5.2 — 2026-12-24

### Hydrométrie (#247)

- Les hauteurs sont mesurées depuis le zéro de l’échelle : attribut `height_reference` et altitude du zéro (`zero_altitude_m`, `altitude_system_code`) sur la hauteur, nouveau capteur diagnostic « Altitude du zéro de l’échelle ». Une hauteur négative est valide.
- Nouveau capteur « Variation de hauteur sur 7 jours » : écart avec la mesure la plus proche de 7 jours plus tôt, à 30 min près, jamais estimé.

### Corrections

- Variations de hauteur et de débit arrondies à la résolution de la source : l’état ne montre plus de résidu comme `0.0599999999999998`.
- Appareil piézomètre : le lien ADES est passé à la construction de `DeviceInfo`, qui n’est plus modifié après coup (déprécié depuis HA 2026.12, cassé en 2027.12, #244).

## 0.5.1 — 2026-12-19

### Corrections

- Blueprints de notification : l'action a maintenant une valeur par défaut (notification Home Assistant en français, remplacée à chaque changement). L'éditeur refusait d'enregistrer une automatisation sans action (« Missing input notify_action »).

## 0.5.0 — 2026-12-19

Première version destinée à une installation de production. Installation par copie (dépôt privé, pas de HACS) : voir [la distribution privée](docs/PRIVATE_DISTRIBUTION.md).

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

### Eau potable et origine de l’eau

- Configuration des réseaux d’eau potable (UDI) par code INSEE et millésime DIS, avec consultation des installations amont et choix explicite des ressources décrites.
- Analyses SISE-Eaux : conclusion officielle ARS, conformités et derniers résultats par paramètre, sans score local de potabilité.
- Contrats Hub’Eau `resultats_dis` et `communes_udi` qualifiés sur des réponses réelles ; aquifères BDLISA candidats soumis à confirmation ; preuves BNPE datées.

### Restrictions d’usage (VigiEau)

- Contrat VigiEau qualifié et adaptateur testé ; permissions par usage en quatre états (autorisé, interdit, sous conditions, inconnu), texte de l’arrêté conservé tel quel.
- Profil d’usage de l’eau par lieu, validité des arrêtés et fraîcheur des restrictions, liens d’arrêtés vérifiés avant exposition.

### Vigilance crues (Vigicrues)

- Contrat Vigicrues qualifié ; choix des tronçons d’un lieu par leur tracé officiel.
- Entités de niveau par tronçon suivi et niveau maximal du lieu ; « vert » seulement sur une collecte et un bulletin frais, jamais déduit d’une panne.

### Notifications

- Deux blueprints d’automatisation opt-in (vigilance crues, restrictions d’usage) : notification sur changement réel entre deux états connus, aucune commande automatique.

### Fiabilité et sécurité

- Fraîcheur piézométrique réévaluée pendant une panne longue ; station libérée à la fin d’un import historique.
- Collecte d’un seul réseau DIS à la fois, texte amont des erreurs borné.

### Outillage

- CI sur Gitea Actions avec un runner dédié : hassfest, contrôle HACS local, ruff étendu (dont règles de sécurité), mypy sur tout le composant, tests Home Assistant sur deux versions avec seuil de couverture, Python 3.14.
