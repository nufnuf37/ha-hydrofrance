# État du projet HydroFrance

> **Archive figée au 18 décembre 2026.** Ce document n’est plus mis à jour. L’état courant est suivi dans les jalons et les tickets Gitea (voir [HANDOVER.md](HANDOVER.md)), les versions publiées dans le [CHANGELOG](../CHANGELOG.md). Les mentions de GitHub comme référence ci-dessous datent d’avant la migration vers Gitea : GitHub est aujourd’hui un miroir public.

Dernière mise à jour : 17 décembre 2026. Ce document est un instantané : GitHub (branches, PR, issues, CI) prime sur les statuts ci-dessous.

## Périmètre et état
Dépôt privé nufnuf37/ha-hydrofrance, domaine hydrofrance, Apache-2.0. Pas de release publiée. Manifeste 0.0.1. Le MVP piézométrique fonctionne sur une instance HA DEV réelle, mais n'est pas encore stabilisé ni destiné à la production. Roadmap : docs/ROADMAP.md ; backlog : docs/BACKLOG.md ; vision : docs/PRODUCT_VISION.md. Les 98 issues initiales ne sont pas toutes terminées : consulter leurs critères avant clôture.

## Historique des fusions
- #99 : fondations, laboratoire API.
- #100 : modèle d'observation et preuves API.
- #101 : client HTTP async et adaptateurs API Géo / Hub'Eau.
- #102 : collecte mutualisée, cache et gestion de Retry-After.
- #103 : CI native HA et sandbox Docker.
- #104 : ConfigFlow, coordinator, cycle de vie, capteurs, diagnostics, FR/EN.
- #106 : préqualification des stations et conservation des résultats partiels. Fusion `3f458400ce6d95037940d7137c4176d8f5c5ebf3`.
- #107 : choix explicite domicile ou coordonnées. Fusion `286425b41ba905793e2fa529aac294deb5a02a43`.
- #108 : recherche par commune ou code postal. Fusion `f236f9eeb08719ca216cc53228b1df048dd854a6`.
- #109 : sélection par identifiant BSS. Fusion `d096cfac178e5ecf92bbee8524c86c7dad29ea1a`.
- #110 : métadonnées publiques et lien ADES. Fusion `313c58fcea62d3b275af0f124e9593bfd26802b4`.

- #111 : cadence et seuil de fraîcheur par station. Fusion `887b0bfeafab7c7cbec6511a1c3afae7fe067435`.

## Validation automatisée
PR #104 : 26 tests unittest et 5 tests HA réussis. CI de référence : HA Core 2026.10.4, Python 3.14, pytest-homeassistant-custom-component 0.13.375 ; tests Python indépendants sur 3.12. La version minimale HA supportée n'est pas définie. Les tests natifs utilisent des API simulées. Les contrôles Ruff/mypy, matrice de compatibilité et validation de distribution restent à compléter.
- CI HA #104 : https://github.com/nufnuf37/ha-hydrofrance/actions/runs/47023392202
- PR #106, head 5fbf0de3ea33a1d01fe81aa412fdf5ababb69efc : Scaffold checks 47026415741 et HA runtime tests 47026415846 réussis (vérifiés le 3 décembre).
- PR #106, code `6b5eb05ac33c04e5f738b69897cc58f64f73eb8e` : [tests Python](https://github.com/nufnuf37/ha-hydrofrance/actions/runs/47074444384) et [tests natifs HA](https://github.com/nufnuf37/ha-hydrofrance/actions/runs/47074444100) réussis. La recette DEV ci-dessous couvre ce même code.

## Recette réelle HA DEV
Le 3 décembre 2026, l'utilisateur a installé HydroFrance et configuré BSS999TEST ([pseudonyme](PRIVACY.md#stations-pseudonymisées--pseudonymised-stations)). Capture de la page appareil : profondeur 24,153 m ; altitude NGF 61,407 m ; dernière mesure « Avant-hier » ; données obsolètes OK ; source indisponible OK. Les cinq entités sont visibles. Valeurs historiques de recette, pas des données actuelles. GPS HA prérempli, découverte et sélection fonctionnent. Recette de #106 après mise à jour et redémarrage : les cinq identifiants et les trois points Recorder déjà observés depuis minuit pour chacun des capteurs de profondeur et d'altitude NGF sont conservés. Une recherche de 20 km depuis un point public à Tours a proposé six stations. Une recherche sur un point public en mer a renvoyé `no_stations`. Les deux parcours ont été vérifiés via l'API HA avec Hub'Eau réel, puis annulés sans ajouter d'entrée. Panne réelle et rétablissement restant à valider.
Une liste de 16 stations a d'abord entraîné de nombreux échecs de configuration ; l'utilisateur a ensuite confirmé que la sixième station fonctionne. Ne pas interpréter le premier signalement comme une panne générale. La station existante doit rester configurée et conserver ses identifiants.

## Preuves API et blocages
- API Géo : lookup Tours 37261 vérifié. Hub'Eau stations bbox et chroniques_tr HTTP 200/206 qualifiés partiellement. Voir docs/api/PIEZOMETRY_EVIDENCE.md.
- Régression 47025186064 : 12 identifiants publics testés via bss_id et code_bss. BSS999TEST et Bourgueil BSS001HMAP renvoient des mesures ; les autres renvoient des réponses vides sur au moins un filtre, deux requêtes secondaires ont expiré. Ne pas généraliser à toutes les stations ni traiter le référentiel comme une preuve de télémétrie.
- BSS001HMAP : test utilisateur curl sur serveur puis JsonClient/PiezometryClient dans le conteneur HA réussi. API 1.4.3 ; 2281 lignes annoncées ; mesure 2026-12-02T04:00:00Z, profondeur 3,19 m, altitude NGF 29,14 m, repère 32,33 m, timestamp millisecondes 1796184000000. Les deux identifiants renvoient la même première mesure. La cause d'un éventuel échec résiduel pour cette station dans l'UI n'est pas établie.
- Le référentiel a renvoyé un nom de commune incohérent pour BSS004LBWJ (Montendre) ; vérifier les métadonnées et leur provenance, ne pas corriger arbitrairement.
- BDLISA WPS HTTPS : échec TLS. Aucun fallback HTTP ni désactivation TLS. codes_bdlisa dans stations ne démontrent ni la nappe sous le domicile ni l'origine de l'eau potable.
- communes_udi : timeout 25 s ; resultats_dis non qualifié. Les autres sources et licences restent à qualifier selon docs/API_CONTRACTS.md.
- Les cartes natives ADES et l’import à la demande sont disponibles (voir les jalons ci-dessous). Aucun calcul IPS validé.

## Dernier jalon
PR #106 https://github.com/nufnuf37/ha-hydrofrance/pull/106, dev/station-discovery-fix. Préqualification des mesures avant choix, limite 24 candidats et budget 90 s, commune/âge, fallback code_bss si réponse vide, diagnostics sans coordonnées, conservation des candidats validés sur timeout. La revue a étendu le budget de 90 s à la découverte initiale et borné la durée de vie des alias BSS à celle des entrées chargées. Des tests HA simulés couvrent le délai de découverte et la conservation des résultats partiels sur timeout ou HTTP 429. CI et recette DEV réussies sur le code indiqué ci-dessus. Le déploiement DEV a été effectué via SSH avec une sauvegarde de l'intégration. Le runner était actif, mais le workflow HA DEV sandbox était absent de main et de la branche de la PR lors de la vérification.

La PR #107 (code `ab6c03441e3eebbce270e4115b3479e11a6600db`) ajoute le choix du domicile ou des coordonnées manuelles avec confirmation du rayon. [Scaffold](https://github.com/nufnuf37/ha-hydrofrance/actions/runs/47083489766) et [tests natifs HA](https://github.com/nufnuf37/ha-hydrofrance/actions/runs/47083489659) réussis. Sur DEV, le formulaire domicile a été vérifié sans lancer la recherche à cette adresse. Le parcours coordonnées a proposé six stations autour d’un point public à Tours. Après redémarrage, les cinq entités existantes et les points Recorder vérifiés sont toujours présents.

La PR #108 ajoute la recherche par nom/code postal (API Géo). [Scaffold](https://github.com/nufnuf37/ha-hydrofrance/actions/runs/47085017200) et [tests natifs HA](https://github.com/nufnuf37/ha-hydrofrance/actions/runs/47085017268) réussis sur le code `9fd47b0154133718463f493f6e4d4bcd9094b2d2`. Recette DEV après redémarrage : huit communes pour 37190, message attendu pour 00000 et six stations après sélection de Tours. Les cinq entités existantes et les points Recorder vérifiés sont conservés. Les formulaires temporaires ont été annulés.

La PR #109 ajoute la saisie directe d’un identifiant BSS. [Scaffold](https://github.com/nufnuf37/ha-hydrofrance/actions/runs/47086510171) et [tests natifs HA](https://github.com/nufnuf37/ha-hydrofrance/actions/runs/47086510385) réussis sur le code `fc394b9bbf622f94ba540077c709086a1e3382e4`. Recette DEV après redémarrage : erreurs distinctes pour le format invalide et l’identifiant absent. Une saisie de BSS001HMAP en minuscules et entourée d’espaces a proposé la station de Bourgueil à confirmer. Formulaires annulés sans création d’entrée. Le contrôle de doublon est couvert par le test automatisé. Les cinq entités existantes et les points Recorder vérifiés sont conservés.

La PR #110 ajoute les métadonnées publiques de station et le lien ADES. [Scaffold](https://github.com/nufnuf37/ha-hydrofrance/actions/runs/47089650485) et [tests natifs HA](https://github.com/nufnuf37/ha-hydrofrance/actions/runs/47089650604) réussis sur `aea82d8e18a028405fd0d9126e0610991b4d4da1`. Après redémarrage DEV, BSS999TEST affiche sa commune, le nom officiel, le code INSEE, quatre codes BDLISA et une profondeur d’investigation de 41 m. L’API du registre confirme le lien ADES de l’appareil. Les cinq identifiants d’entités et les trois points Recorder vérifiés pour chacun des capteurs de mesures sont conservés. Une indisponibilité du référentiel sans perte des mesures est couverte par un test simulé.

La PR #111 ajoute les options par piézomètre : cadence 60–1 440 min (défaut 180) et fraîcheur 6–168 h (défaut 48). [Scaffold](https://github.com/nufnuf37/ha-hydrofrance/actions/runs/47115243401) et [tests natifs HA](https://github.com/nufnuf37/ha-hydrofrance/actions/runs/47115243501) réussis sur `f7eac3771983dc74389d21a2977d850b1040971c`. Sur DEV, l’API HA a enregistré et relu 240 min / 72 h pour la station existante, puis confirmé le retour à 180 min / 48 h. Les cinq identifiants d’entités et les trois points Recorder vérifiés pour chacun des capteurs de mesures sont conservés. Les tests simulés couvrent l’application du seuil sans rechargement, les cadences isolées et le maintien de Retry-After. Aucun délai de collecte grandeur nature n’a été chronométré.

## Validation multi-station et suivi des tickets

- #20 clôturé après vérification des changements fusionnés (#101, #102, #104) et des tests du transport.
- Un test natif HA couvre deux stations et deux cadences, la perte et le retour du flux d’une station avec horloge simulée, ainsi que le déchargement et le rechargement avec le même identifiant d’entité. Sur DEV, BSS999TEST et BSS001HMAP ont été chargées ensemble avec cinq entités chacune et des valeurs numériques sur les deux capteurs de Bourgueil. Après le retrait de l’entrée de test BSS001HMAP, les cinq identifiants de BSS999TEST et les trois points Recorder de chacun de ses deux capteurs de mesure ont été retrouvés. Voir la [recette Recorder et le tableau de bord](PIEZOMETRY_DASHBOARD.md) pour le suivi du #29.

## Recette Recorder et tableau de bord

- Sur une instance HA 2026.10.4 éphémère et isolée sur le serveur DEV, Recorder a restitué pour la profondeur et l’altitude NGF les valeurs avant panne, l’état indisponible puis les valeurs après rétablissement simulé. Le diagnostic de source et la date de dernière mesure ont été vérifiés. La station de l’instance DEV habituelle n’a pas été utilisée pour provoquer la panne.
- Sur l’instance DEV habituelle, Recorder a fourni dix moyennes horaires numériques pour chacun des deux capteurs de BSS999TEST sur la période vérifiée. Le [guide](PIEZOMETRY_DASHBOARD.md) fournit l’installation privée et les cartes natives associées. Le rendu visuel reste à contrôler.

## Déploiement automatique DEV

La PR #115 introduit le workflow **HA DEV sandbox** pour les changements HydroFrance poussés sur `main` ou `dev/**`. Le runner dédié vérifie le conteneur et le volume de configuration existants. Il sauvegarde le code installé, redémarre DEV et contrôle la réponse HTTP et l’empreinte des fichiers depuis le conteneur. Le lancement manuel accepte une version HA exacte. Voir [le guide de test](HA_TEST_ENVIRONMENT.md) pour le périmètre et les limites.

Les [déploiements DEV sur branche](https://github.com/nufnuf37/ha-hydrofrance/actions/runs/47122852226), [sur main](https://github.com/nufnuf37/ha-hydrofrance/actions/runs/47123156419) et [en lancement manuel](https://github.com/nufnuf37/ha-hydrofrance/actions/runs/47123312421) ont réussi sur HA 2026.10.4. La PR #115 est fusionnée et le #114 est clôturé. Lors de cette recette, BSS999TEST a conservé ses cinq entités et Recorder a restitué trois états contrôlés par capteur de mesure. Le lancement manuel a réutilisé la version installée. Une mise à niveau reste à valider lors d’une intervention planifiée.

## Icônes et diagnostics de piézométrie

Les cinq entités existantes disposent d’icônes déclaratives Home Assistant, avec une variante quand un problème est actif. L’export de diagnostic distingue l’horodatage de la mesure, celui de sa récupération, son âge et son seuil de fraîcheur. Il expose aussi la cadence, le résultat de collecte (mesure, réponse vide, limitation ou indisponibilité) et les horodatages du dernier appel terminé et de la dernière réponse traitée sans erreur. Une réponse vide peut être une réussite de collecte. Les lectures du cache et l’attente imposée à une autre station ne créent pas d’appel fictif. L’horodatage de la dernière tentative correspond au début du dernier appel terminé. Les horodatages de collecte sont en mémoire et repartent au chargement du collecteur. Le code conserve les cinq identifiants, les états et les unités existants.

PR #116, code `d2e678b8d625ea021d26c4f1cbcc2513abd904ba` : [contrôles Python](https://github.com/nufnuf37/ha-hydrofrance/actions/runs/47127300684), [tests natifs HA](https://github.com/nufnuf37/ha-hydrofrance/actions/runs/47127296018) et [déploiement DEV](https://github.com/nufnuf37/ha-hydrofrance/actions/runs/47127216074) réussis. Après le redémarrage sur HA 2026.10.4, la lecture du registre DEV a confirmé l’entrée BSS999TEST et ses cinq identifiants. Le rendu des icônes et la relecture des points Recorder pour cette PR restent à vérifier via une session HA DEV authentifiée.

La PR #116 est fusionnée dans `dceab1faec0d3bc32712c591ab2bf7ebcfc39422`. Après le [déploiement depuis main](https://github.com/nufnuf37/ha-hydrofrance/actions/runs/47128508769), l’entrée DEV et les cinq identifiants correspondent au registre vérifié sur la branche. Le fichier Recorder a conservé son identité dans le volume. Les [tests natifs sur main](https://github.com/nufnuf37/ha-hydrofrance/actions/runs/47128508624) sont verts. La relecture des points et le rendu des icônes restent à faire via une session HA DEV authentifiée.

## Préparation de l’historique

Le prototype #66 exerce Recorder en CI sur des données synthétiques. La [proposition sur les séries externes](adr/HISTORICAL_STATISTICS.md) définit leur coexistence avec les séries natives. La [qualification #67](api/PIEZOMETRY_EVIDENCE.md#chroniques-historiques-ades--3-décembre-2026) couvre une fenêtre historique paginée de Bourgueil, un cas vide et le chevauchement possible à minuit UTC. Le [lecteur borné #118](https://github.com/nufnuf37/ha-hydrofrance/pull/118) a été vérifié sur l’API réelle depuis DEV dans un processus distinct. Le [prototype de tendances #119](https://github.com/nufnuf37/ha-hydrofrance/pull/119) a été exercé sur deux chroniques publiques. La [revue de distribution #120](https://github.com/nufnuf37/ha-hydrofrance/pull/120) documente la procédure privée, la compatibilité observée et les limites HACS. Ces travaux sont proposés en PR. Aucun import de données historiques n’a été activé.

Les PR #117 à #120 sont fusionnées. Les chroniques restent séparées du temps réel et le calcul des tendances reste hors de l’interface Home Assistant. La [préparation des agrégats horaires](HISTORICAL_IMPORT.md) couvre la première étape du #68.

## Prochaines priorités
1. Contrôler les prochains déploiements DEV et valider un changement de version lors d’une mise à niveau planifiée.
2. Valider le rendu des tendances dans une session HA DEV authentifiée sur une station de test distincte de BSS999TEST. Contrôler la conservation des cinq identifiants et de l’historique natif de BSS999TEST.
3. Avant toute resynchronisation automatique, qualifier les révisions et suppressions Hub’Eau sur des instantanés comparables.
4. Vérifier les limites de la distribution.
5. Stabiliser le MVP avant modules suivants : origine eau potable, qualité ARS, hydrométrie (livrée en phase 4, voir plus bas), restrictions/vigilance, pluviométrie, qualité environnementale, consommation, dashboards.
Découpage v0.0.2 (sélection), v0.0.3 (localisation), v0.0.4 (ergonomie), v0.0.5 (options), v0.0.6 (historique/tendances), v0.1.0 (MVP) proposé et non contractuel. Aucune publication sans accord explicite.

## Environnement de test
Instance HA DEV distincte de la production, créée par l'utilisateur. Accès LAN uniquement, non accessible depuis l'environnement distant de l'agent. Adresse et paramètres personnels hors Git. L'accès SSH a été vérifié depuis le poste autorisé. Voir docs/HA_TEST_ENVIRONMENT.md et dev/compose.yaml (bind loopback par défaut ; le déploiement utilisateur peut différer). Vérifier le chemin du clone et le nom du conteneur auprès de l'utilisateur si nécessaire. Ne pas modifier le serveur, ouvrir de port ou demander de secret sans nécessité et autorisation. 

## Import historique à la demande (#68)

La PR #121 ajoute deux actions administrateur pour lancer et annuler un import, un checkpoint versionné dans le stockage HA, et une écriture dans des séries Recorder externes distinctes. Chaque lot non vide est relu avant d’avancer le checkpoint. Voir [le guide FR/EN](HISTORICAL_IMPORT.md). Les tests natifs couvrent un Recorder isolé avec observations simulées, l’annulation, la recréation du moteur, la reprise et la coexistence avec une série native. La recette de BSS999TEST sur l’instance DEV et la qualification de la couverture ADES au-delà des fenêtres documentées restent à confirmer.

## Options et cartes ADES (#72)

Les PR #122 à #124 ajoutent les exemples de cartes pour les séries externes, la progression par action administrateur et le pilotage de l’import depuis les options de station. Le mainteneur a validé le rendu des deux cartes sur DEV. Sur le commit `17201c88e0c181a68d26581c068fde21a7c0fed9`, les [tests natifs](https://github.com/nufnuf37/ha-hydrofrance/actions/runs/47214364466) et le [déploiement DEV](https://github.com/nufnuf37/ha-hydrofrance/actions/runs/47214364241) sont verts. Le contrôle après déploiement a retrouvé l’entrée BSS999TEST, ses cinq identifiants et le même fichier Recorder. La recette visuelle des options et la comparaison de points natifs antérieurs au redémarrage restent à effectuer.

## Tendances et qualification pluriannuelle — 4 décembre 2026

Les PR #121 à #128 sont fusionnées. Le #68 (moteur) et le #72 (interface) restent ouverts. Le #73 (qualification) est clôturé au 4 décembre avec les limites détaillées dans le ticket. Le #125 affiche le résultat du dernier import. Le #126 expose trois capteurs facultatifs (24 h, 7 j et 30 j) alimentés par les moyennes horaires externes ADES. Le [déploiement DEV de #126](https://github.com/nufnuf37/ha-hydrofrance/actions/runs/47216814975) a réussi. Le dernier contrôle DEV transmis confirme les cinq entités et la présence de l’historique natif de BSS999TEST depuis sa création le 3 décembre vers 4 h. L’option de tendances y était désactivée. Le rendu des tendances reste à observer sur une station de test.

Sur `main` à `d6ce193`, le [run HA natif](https://github.com/nufnuf37/ha-hydrofrance/actions/runs/47242760496) a exécuté 26 tests avec succès. Scaffold exécute les tests Python indépendants et la compilation sur les PR vers `main` et les push sur `dev/**`. Il ne se déclenche pas sur les push vers `main`. Les fichiers de #128 ne correspondent pas aux filtres du déploiement automatique DEV.

Le #127 couvre la pagination, les agrégats, la reprise après une erreur et la réécriture sans doublon d’heures corrigées dans une fenêtre distincte qui se chevauche. Le #128 vérifie les deux séries complètes et un point natif sur SQLite. La [validation FR/EN](HISTORICAL_IMPORT.md#validation-pluriannuelle--multi-year-validation) consigne les mesures CI et DEV autonome. Les tests nominaux et dégradés sont documentés et instrumentés. Le profil de la PR #130 attribue près de 140 Mio d’allocations actives au module Python de journalisation. Le benchmark relève le niveau des logs SQLAlchemy à WARNING pendant la mesure. Les mesures de mémoire et de latence caractérisent les exécutions observées. Les révisions et suppressions réelles restent à observer si la resynchronisation entre dans le périmètre. Les [preuves Hub’Eau](api/PIEZOMETRY_EVIDENCE.md) documentent 14 observations en quatre pages sur deux lots de sept jours, sans doublon entre lots, et un timeout sur une fenêtre de 31 jours.

La qualification documentaire des révisions distingue le mécanisme de mise à jour ADES de l’opération publique `chroniques` de Hub’Eau. Après un timeout initial de 25 s, la relecture complète de BSS001HMAP a confirmé 15 lignes brutes et 14 dans les fenêtres UTC avec les deux filtres station. L’instantané est conservé pour une comparaison ultérieure. Les [preuves et le protocole de comparaison](api/PIEZOMETRY_EVIDENCE.md#révisions-et-suppressions-visibles-dans-hubeau--revisions-and-removals-visible-in-hubeau) précisent les contrôles de pagination et les preuves requises pour attribuer un retrait à ADES.

Pour la recette #72, les [valeurs de référence FR/EN](HISTORICAL_IMPORT.md#recette-des-tendances-ades--ades-trend-acceptance) couvrent les trois fenêtres de BSS001HMAP. Elles ont été calculées hors HA à partir de 35 observations publiques admissibles. La vérification visuelle sur DEV et le contrôle de BSS999TEST restent à effectuer.

Le test natif #72 de cycle de vie exerce les options réelles de Home Assistant avec une lecture de tendances simulée. Il vérifie la désactivation, le déchargement et rechargement, puis la réactivation avec les mêmes trois identifiants de tendance et les cinq identifiants natifs. Le changement d’option ne lance aucun import ADES. La comparaison des états et de l’historique sur DEV reste une recette distincte.

Un test natif relie le moteur d’import ADES et la lecture des tendances via un Recorder SQLite isolé. Les observations simulées couvrent les trois fenêtres et deux mesures dans la dernière heure. Le test vérifie la moyenne horaire, le checkpoint final, les heures de comparaison, la couverture et l’isolation des séries natives et des stations.

Après la fusion de #134, la [CI de main](https://github.com/nufnuf37/ha-hydrofrance/actions/runs/47340917799) a observé une première relecture vide alors que le thread Recorder terminait le commit. La confirmation relit le même lot jusqu’à quatre fois dans le délai existant. Les trois pauses totalisent 350 ms. Le lot est écrit une seule fois et le checkpoint reste conditionné à la vérification des valeurs. Le test simule la première relecture vide avant de lire SQLite.

## Suivi de la phase 1

Le périmètre de travail couvre les fondations v0.0.1 et le MVP piézométrique v0.1.0 de la [feuille de route](ROADMAP.md). Les travaux ADES déjà fusionnés restent suivis dans leurs tickets v0.7.0. La clôture de la phase est suivie dans les epics #1, #2, #3, #4 et #6.

- Les 19 tickets du périmètre v0.0.1–v0.1.0, dont les cinq epics, sont fermés. Les dernières preuves lient l’attribution et le modèle au #156, le test SQLite de passage de version et de restauration au #157, et le repli communal BDLISA au #158.
- Le [run de `2a967ed`](https://github.com/nufnuf37/ha-hydrofrance/actions/runs/47340917799) conserve l’échec qui a révélé la course Recorder. Le correctif #135 est validé sur `a2a1711` par les [tests natifs](https://github.com/nufnuf37/ha-hydrofrance/actions/runs/47342113405) et le [déploiement DEV](https://github.com/nufnuf37/ha-hydrofrance/actions/runs/47342113472).

La matrice CI confirme Home Assistant 2026.10.3 et 2026.10.4 sur Python 3.14. Le rechargement d’une entrée au format v1 du premier MVP est validé en test natif. Les [preuves API du MVP](API_CONTRACTS.md#preuves-du-mvp--4-décembre-2026) recensent les lectures publiques API Géo, BDLISA et Hub’Eau.

### Proposition de validation de la phase 1

La clôture GitHub concerne les critères de développement. La recette de décision sur HA DEV reste à exécuter. Elle doit conserver l’entrée BSS999TEST et son historique. Vérifier la préservation des cinq identifiants et d’au moins un point Recorder antérieur au déploiement, puis la découverte sur une commune publique avec l’option BDLISA activée et désactivée. Annuler le formulaire après l’observation des candidats. L’absence de résultat ou un échec BDLISA doit laisser disponibles les candidats Hub’Eau. Vérifier le détail du lot de preuves et les limites avant d’approuver tout changement de périmètre.

La mise à niveau et le retour arrière SQLite ont réussi dans la [CI isolée](https://github.com/nufnuf37/ha-hydrofrance/actions/runs/47372873747). Le rechargement du registre d’entités d’une entrée v1 est couvert séparément par les tests natifs. Le contrôle visuel des tendances ADES sur Bourgueil relève du #72. Aucune publication ou release n’est engagée par cette recette.

## Phase 2 — découverte dans ConfigFlow

**Phase 2 close le 17 décembre 2026.** L’epic #5 et ses tickets #30 à #37 et #178 sont clos. Fusions : #189 (`3f147aa`, #178), #190 (`c6c8dad`, #30), #191 (`8d5aeb3`) et #192 (`f990d60`) pour le #33. Sur `f990d60`, [Scaffold](https://github.com/nufnuf37/ha-hydrofrance/actions/runs/49937728812), les [tests natifs HA](https://github.com/nufnuf37/ha-hydrofrance/actions/runs/49937729453) et le [déploiement DEV](https://github.com/nufnuf37/ha-hydrofrance/actions/runs/49937729158) sont verts. Suite hors epic : #193, attestation SESV/ARS pour Lesges, dont la ressource reste inconnue d’ici là.

La #192 branche la comparaison BSS–BDLISA sur le parcours UDI. Pour un aquifère local ou un puits personnel, chaque identifiant BSS moderne déclaré est recherché dans Hub’Eau Piézométrie. Les codes BDLISA trouvés sont proposés à confirmer, sans présélection, et le cas ambigu est signalé. Seuls les codes cochés sont enregistrés (`user_confirmed`). Une panne de l’API, traitée identifiant par identifiant, ne bloque pas la déclaration. Les tests HA natifs simulent les réponses publiques lues le 17 décembre pour BSS001HMAP, BSS000HYEN et BSS999TEST ([preuves](api/BNPE_BDLISA_EVIDENCE.md#confirmation-dans-home-assistant-17-décembre-2026)).

Recette HA DEV d’ensemble du 17 décembre 2026 (HA 2026.10.4, code `f990d60`, détail dans #5) :
- Relevé de départ : 28 identifiants HydroFrance, 5 entrées, premiers points Recorder de BSS999TEST, BSS000SYKG, Paris, Lesges et K490003010.
- Paris : reconfiguration sans ressources après découverte DIS réelle (4 réseaux proposés, aucun présélectionné). Les 2 UDI et la branche Voulzie–Champigny, avec ses attributs, sont conservées.
- Lesges : lecture DIS réelle du 13 mars 2026, étape « ressource inconnue », aucune recherche piézométrique. Formulaire fermé sans enregistrer.
- Confirmation BSS sur une entrée de test (commune 37031, réseau 037000828, puits personnel). BSS999TEST affiche l’étape ambiguë avec quatre candidats réels, sans présélection. Pour BSS001HMAP, 123AE05 a été confirmé : le capteur expose `user_confirmed`, le code et la fiche source.
- Lecture amont réelle de Lesges : le 14 mars 2026 donne un résultat vide, affiché à part ; le 13 mars donne `002001260` à 100 %. Une panne réelle de Hub’Eau n’a pas été reproduite : elle reste couverte par les tests simulés seulement.
- Après redémarrage du seul conteneur DEV : les 28 identifiants d’origine sont conservés (2 entités de test en plus), les 6 entrées sont chargées, les premiers points Recorder et les attributs sont identiques.
- Le diagnostic de l’entrée de test contient le code BDLISA confirmé, sans code déclaré ni coordonnée.

Sur `main` à `8beaa20`, [Scaffold](https://github.com/nufnuf37/ha-hydrofrance/actions/runs/47510421331), les [tests natifs HA](https://github.com/nufnuf37/ha-hydrofrance/actions/runs/47510421336) et le [déploiement DEV](https://github.com/nufnuf37/ha-hydrofrance/actions/runs/47510421288) sont verts. Les lectures réelles de [`communes_udi`](api/UDI_SISE_EAUX_EVIDENCE.md#nouvelle-lecture-hubeau-du-5-décembre-2026) ont donné quatre HTTP 503 et un délai dépassé. La [jointure BSS–BNPE à Ciry-Salsogne](SISE_UPSTREAM.md#lesges-et-la-vallée-de-la-vesle) donne quatre ouvrages candidats. Leur mobilisation au 13 mars 2026 reste à confirmer. Les critères correspondants de #30, #33 et #5 restent ouverts.

Au 5 décembre 2026, la #168 est fusionnée dans `4359453`. Les contrôles Scaffold, HA natif et déploiement DEV de ce commit sont verts. Les preuves Lesges et Paris Centre sont proposées dans la #169. La #170 expose la consultation amont par date et UDI et documente sa recette DEV. Les deux PR ont une CI verte sur leurs révisions contrôlées.

Le #36 ajoute un choix explicite de contexte et de ressources dans le parcours UDI. Les déclarations utilisateur, l’inconnu, les erreurs de lecture et les branches documentées sont distincts. Paris Centre conserve l’incertitude sur le mélange et les captages actifs. Lesges reste inconnu tant que le lien daté SISE-Eaux–BNPE manque. Voir [le guide UDI](UDI_HOME_ASSISTANT.md).


La PR #171 (code `da9e76c`) a réussi 84 tests Python locaux, [Scaffold](https://github.com/nufnuf37/ha-hydrofrance/actions/runs/47460627593) et la [matrice HA](https://github.com/nufnuf37/ha-hydrofrance/actions/runs/47460627624). Sur DEV 2026.10.4, le script de déploiement a vérifié l’empreinte des fichiers. Dans Chrome, le parcours de reconfiguration de Paris a affiché les quatre contextes, proposé la branche Voulzie–Champigny et confirmé la mise à jour. Les 18 identifiants d’entités du registre, les trois entrées et le fichier Recorder ont été retrouvés à l’identique. Le cas Lesges et les déclarations multiples sont couverts par des tests natifs simulés.

Le #37 ajoute des capteurs descriptifs et l’attribution des sources, un diagnostic borné et un exemple de carte Lovelace. Les entités existantes conservent leurs identifiants.

La PR #172 a été qualifiée sur le code `6450e0b`. [Scaffold](https://github.com/nufnuf37/ha-hydrofrance/actions/runs/47461307567) et la [matrice HA 2026.10.3/2026.10.4](https://github.com/nufnuf37/ha-hydrofrance/actions/runs/47461307624) ont réussi.

Sur HA DEV 2026.10.4, l’appareil Centre affiche le capteur réseau `075000221` et le nouveau capteur `sensor.centre_ressource_en_eau`. L’état Voulzie–calcaires de Champigny porte la date DIS, les liens DIS, Eau de Paris et BRGM, la confiance documentaire et les deux limites d’attribution. L’Historique après redémarrage montre des états antérieurs pour Paris Centre et la profondeur de BSS999TEST. Les trois entrées, les 18 identifiants d’entités d’origine et le fichier Recorder sont conservés. Depuis le conteneur DEV, la lecture publique DIS a retourné `075000211` pour Paris Centre et `002001260` pour Lesges, chacun associé à 100 % au point de contrôle du prélèvement. Le résultat Lesges n’a produit aucune ressource documentée. Le diagnostic et les cas manuels sont couverts par les tests HA natifs. Sur HA DEV 2026.10.4, la carte du guide a affiché dans l’aperçu Lovelace le réseau 075000221, la branche Voulzie–calcaires de Champigny, le 27 janvier 2026, la confiance documented et le lien Eau de Paris. L’aperçu a été fermé sans enregistrer la carte.

## Phase 3 — qualité de l’eau potable

Les PR #175 et #176 livrent les tests sur données DIS et les capteurs ARS par UDI. Les [preuves de collecte](api/DRINKING_WATER_EVIDENCE.md) décrivent la source ministérielle retenue et l’échec d’accès à `resultats_dis`. La [recette HA 2026.10.4](DRINKING_WATER_HOME_ASSISTANT.md#recette--acceptance) a produit six capteurs sur les données réelles de Paris Centre. Sur la révision finale de #176, [Scaffold](https://github.com/nufnuf37/ha-hydrofrance/actions/runs/47530343262) et la [matrice native HA 2026.10.3/2026.10.4](https://github.com/nufnuf37/ha-hydrofrance/actions/runs/47530343212) sont verts.

Le commit `2b2de48` a réussi [Scaffold sur main](https://github.com/nufnuf37/ha-hydrofrance/actions/runs/47530600634) et le [déploiement HA DEV](https://github.com/nufnuf37/ha-hydrofrance/actions/runs/47530600637). Le déploiement vérifie le démarrage et le code installé. Les mesures de la recette réelle proviennent du conteneur isolé.

## Phase 4 — hydrométrie

Les PR #179 (preuves API, `e70e305`), #184 (adaptateur et modèle, `10671a2`), #185 (ConfigFlow et options, `284c86f`) et #186 (collecte et entités, `0602102804ca82f23905eb6e1701ec9babb42861`) sont fusionnées. Sur `0602102`, [Scaffold](https://github.com/nufnuf37/ha-hydrofrance/actions/runs/49826064168), les [tests natifs HA](https://github.com/nufnuf37/ha-hydrofrance/actions/runs/49826064059) et le [déploiement DEV](https://github.com/nufnuf37/ha-hydrofrance/actions/runs/49826063858) sont verts. Le [guide FR/EN](HYDROMETRY_HOME_ASSISTANT.md) décrit l’installation, les sept entités, les options, les cartes natives et les limites d’interprétation.

Recette HA DEV du 16 décembre 2026 (HA 2026.10.4, code `0602102`) :
- La station publique K490003010 (la Loire à Tours - Pont Mirabeau) a été ajoutée par son code.
- Les valeurs sont identiques à une lecture Hub’Eau directe : 1,149 m et 197 m³/s, variations +0,149 m et +38 m³/s.
- Les unités, attributs, l’attribution et le lien Hydroportail ont été vérifiés.
- La recherche autour du centre public de Tours avec le filtre `Cher` n’a proposé que la station du Cher. Le formulaire a été annulé.
- Le diagnostic ne contient aucune coordonnée.
- Les options 60 min / 12 h ont été appliquées, puis les valeurs par défaut restaurées.
- Après le redémarrage du conteneur DEV, les 28 identifiants HydroFrance et les premiers points Recorder des 17 capteurs existants (BSS999TEST, BSS000SYKG, UDI de Paris et de Lesges) sont identiques.
- Statistiques horaires relues le 16 décembre à 22 h 35 UTC par l’API WebSocket : la période de 15 h à 16 h UTC existe pour la hauteur, le débit et les deux variations de la Loire, avec les valeurs ci-dessus ; la date de mesure n’en a pas, ce qui est normal.
- Le mainteneur a confirmé que les trois cartes natives du guide s’affichent correctement sur un tableau de bord DEV, avec les valeurs et unités attendues.
- La station de la Loire reste configurée sur DEV à la demande du mainteneur.

Non vérifié en réel : une panne de Hub’Eau (seule la panne simulée en CI est couverte), une hauteur négative et la révision d’une valeur brute. Défaut connu, non traité : la piézométrie ne réévalue pas sa fraîcheur pendant une panne longue, contrairement aux stations de rivière. Suites ouvertes : #180 (attribution des sources sur les autres modules), #181 (historique initial par exports en masse), #182 (API ONDE) et #183 (température des cours d’eau).

## Phase 5 — restrictions et vigilance

Ordre validé le 17 décembre 2026 (#173) :
1. Lot 1, sans recette DEV : #53 (contrat VigiEau) et #57 (contrat Vigicrues).
2. Restrictions : #56 (permissions), #54 (profil d'usage), puis #55 (collecte, première recette DEV).
3. Vigilance : #58 (tronçons), puis #59 (vigilance, deuxième recette DEV).
4. #60 (notifications), en fin de phase.

Le lot 1 est clos le 17 décembre 2026 :
- PR #196 (#53, fusion `66b2956`). Sur `66b2956`, [Scaffold](https://github.com/nufnuf37/ha-hydrofrance/actions/runs/49946345071) et les [tests natifs HA](https://github.com/nufnuf37/ha-hydrofrance/actions/runs/49946345049) sont verts.
- PR #197 (#57, fusion `4013e78`). Sur `4013e78`, [Scaffold](https://github.com/nufnuf37/ha-hydrofrance/actions/runs/49947743560) et les [tests natifs HA](https://github.com/nufnuf37/ha-hydrofrance/actions/runs/49947743437) sont verts.

Niveau de preuve : API réelle (sondes en lecture seule du 17 décembre, de 00 h 35 à 00 h 46 UTC, sur des points publics uniquement) et tests simulés. Il n'y a pas de recette HA DEV : aucun ConfigFlow ni aucune entité n'utilise encore les adaptateurs `api/vigieau.py` et `api/vigicrues.py`. Les preuves sont consignées dans [VIGIEAU_EVIDENCE.md](api/VIGIEAU_EVIDENCE.md) et [VIGICRUES_EVIDENCE.md](api/VIGICRUES_EVIDENCE.md).

Constats qui orientent la suite :
- VigiEau : seule `/api/zones/v2` distingue l'absence confirmée de restriction (`confirmed_none`) d'une donnée inconnue (`unavailable`). La v1 renvoie la même réponse pour une commune inconnue et une commune sans restriction.
- VigiEau accepte en silence un profil ou un type d'eau inconnus.
- VigiEau : une commune à plusieurs zones d'un même type répond 409. La recherche par point lève l'ambiguïté, au prix d'une localisation plus précise (#54).
- VigiEau : les conditions et horaires n'existent qu'en texte libre (traité par #56, voir plus bas).
- Vigicrues : les niveaux suivent la nomenclature Sandre 837 (1 à 4), sans code « non couvert ». Un tronçon absent du bulletin reste inconnu, jamais vert.
- Vigicrues : les codes inconnus sont servis en HTTP 200 avec un message d'erreur.
- Vigicrues : la fraîcheur du bulletin, le polling et les entités relèvent de #59.

Règle de #9 appliquée par les deux adaptateurs : une donnée inconnue, absente, contradictoire ou en échec n'est jamais interprétée comme une autorisation ou comme une vigilance verte. Aucune commande automatique.

Le lot 2 (#56, permissions par usage) est clos le 17 décembre 2026 : PR #205, fusion `8032079`. Sur `8032079`, [Scaffold](https://github.com/nufnuf37/ha-hydrofrance/actions/runs/50026030374), les [tests natifs HA](https://github.com/nufnuf37/ha-hydrofrance/actions/runs/50026030400) (2026.10.3 et 2026.10.4) et [HA DEV sandbox](https://github.com/nufnuf37/ha-hydrofrance/actions/runs/50026030329) sont verts. Couverture du module : 100 %.
- Module pur `restrictions.py` : états `allowed`, `prohibited`, `conditional` et `unknown` par usage et par type d'eau, avec le texte de l'arrêté conservé tel quel. Règle, motifs ambigus et limites : [RESTRICTIONS.md](RESTRICTIONS.md).
- `allowed` seulement pour un `confirmed_none` daté ou la phrase exacte « Pas de limitation sauf arrêté (municipal) spécifique ». Toute interdiction suivie d'un texte est `conditional`. Le niveau de zone n'intervient jamais.
- Niveau de preuve : API réelle (sondes en lecture seule du 17 décembre, 09 h 17 et 09 h 35 UTC, Rennes, centre public d'Auch, Saint-Denis) et tests simulés. Sur 108 textes réels : 84 conditionnels, 13 interdits, 7 autorisés, 4 inconnus. Pas de recette HA DEV : aucune entité n'utilise encore le modèle.

Le lot 3 (#54, profil d'usage) est clos le 17 décembre 2026 : PR #207, fusion `8c3605d`. Sur `8c3605d`, [Scaffold](https://github.com/nufnuf37/ha-hydrofrance/actions/runs/50033324447), les [tests natifs HA](https://github.com/nufnuf37/ha-hydrofrance/actions/runs/50033324847) (2026.10.3 et 2026.10.4) et [HA DEV sandbox](https://github.com/nufnuf37/ha-hydrofrance/actions/runs/50033324375) sont verts.
- Entrée « lieu » (`location:<INSEE>` ; code INSEE, nom et département, jamais de coordonnées) et une subentry `restrictions` par profil VigiEau ([ADR-0007](adr/0007-location-subentries.md)). Profil, origine de l'eau déclarée (AEP, SOU, SUP) et thématiques. Parcours détaillé dans [CONFIG_FLOW.md](CONFIG_FLOW.md#restrictions-deau--water-restrictions).
- Après un 409, le point envoyé à VigiEau est au choix de l'utilisateur : le centre public de la commune, ou le domicile, vérifié comme situé dans la commune et jamais enregistré. Le diagnostic et les journaux ne contiennent ni code INSEE ni coordonnée.
- Thématiques : un catalogue de 14, relevé le 17 décembre sur toutes les zones sous arrêté, auquel s'ajoutent celles de l'arrêté en vigueur au lieu. Pas de sous-usage. Une thématique absente d'un arrêté reste inconnue, jamais autorisée.
- Niveau de preuve : API réelle (sondes en lecture seule du 17 décembre, de 10 h 09 à 10 h 24 UTC, sans aucun lieu personnel) et tests simulés. Constat : le centre public d'Auch se trouve dans la commune de Duran ([GEO_EVIDENCE.md](api/GEO_EVIDENCE.md)). Pas de recette HA DEV : aucune entité.

Le lot 4 (#55, collecte VigiEau et entités) est clos le 17 décembre 2026. Il a été livré en deux PR :
- PR #209, fusion `c50f3b7` : la partie pure. [Scaffold](https://github.com/nufnuf37/ha-hydrofrance/actions/runs/50039194433), [tests natifs HA](https://github.com/nufnuf37/ha-hydrofrance/actions/runs/50039194493) et [HA DEV sandbox](https://github.com/nufnuf37/ha-hydrofrance/actions/runs/50039194467) verts.
- PR #210, fusion `4f17bf8` : la collecte et les entités. [Scaffold](https://github.com/nufnuf37/ha-hydrofrance/actions/runs/50042418037), [tests natifs HA](https://github.com/nufnuf37/ha-hydrofrance/actions/runs/50042418239) (2026.10.3 et 2026.10.4) et [HA DEV sandbox](https://github.com/nufnuf37/ha-hydrofrance/actions/runs/50042418025) verts.

Ce que le lot apporte :
- Collecte : polling fixe de 6 h par profil, partagé et coalescé ; la fraîcheur est réévaluée toutes les 5 min. Un profil en échec n'affecte pas les autres.
- Entités, détaillées dans le [catalogue](ENTITY_CATALOG.md) : une permission par (type d'eau, thématique), un niveau de zone par type, et des diagnostics (collecte en échec, données périmées après 24 h, dernière collecte réussie).
- Règle de #9 : une donnée expirée, future, non datée, en échec, périmée, une réponse où la source ne sait pas, ou une erreur inattendue ne donne jamais `allowed`. Une restriction connue reste visible jusqu'à 24 h ([RESTRICTIONS.md](RESTRICTIONS.md)).
- Réparations :
  - 409 apparu après la création ;
  - domicile déplacé : seule une empreinte SHA-256 tronquée est enregistrée, et aucune requête n'est envoyée tant que le profil n'est pas reconfiguré.
- Niveau de preuve :
  - tests simulés : 14 tests natifs des entités ;
  - API réelle : appel en lecture seule le 17 décembre à 14 h 48 UTC sur Rennes ;
  - **première recette HA DEV** le 17 décembre, de 14 h 46 à 14 h 51 UTC. Un lieu de test « Rennes (35) », par la commune, donne 8 entités cohérentes avec l'API. Après redémarrage du seul conteneur, les identifiants et les premiers points Recorder sont inchangés. Après suppression du lieu, avec accord, DEV est revenu exactement au relevé initial.
- Limite : pas de 409 réel en recette, car Rennes n'a qu'une zone. Le 409, le centre de commune et le domicile ne sont couverts que par les tests.

Le lot 5 (#58, tronçons Vigicrues) est clos le 17 décembre 2026. Il a été livré en deux PR :
- PR #212, fusion `8fea56c` : la partie pure (`api/sandre_vic.py`, `vigilance_sections.py`, `VigicruesClient.sections()`). [Scaffold](https://github.com/nufnuf37/ha-hydrofrance/actions/runs/50138670388), [tests natifs HA](https://github.com/nufnuf37/ha-hydrofrance/actions/runs/50138670364) et [HA DEV sandbox](https://github.com/nufnuf37/ha-hydrofrance/actions/runs/50138670342) verts.
- PR #213, fusion `b252388` : le flux HA. [Scaffold](https://github.com/nufnuf37/ha-hydrofrance/actions/runs/50172505782), [tests natifs HA](https://github.com/nufnuf37/ha-hydrofrance/actions/runs/50172506151) (2026.10.3 et 2026.10.4) et [HA DEV sandbox](https://github.com/nufnuf37/ha-hydrofrance/actions/runs/50172505790) verts.

Ce que le lot apporte :
- Une subentry `vigilance` par lieu, qui ne stocke que `sections: [{code, name, origin}]` (1 à 10 tronçons, origine `proposed` ou `manual`). Parcours détaillé dans [CONFIG_FLOW.md](CONFIG_FLOW.md).
- Candidats : les tronçons dont le tracé officiel (WFS du Sandre `sa:TronEntVigiCru`) passe à 10 km ou moins du centre public de la commune, triés, aucun coché d'office. Saisie manuelle des codes, vérifiés dans le référentiel Vigicrues.
- Si Vigicrues ne répond pas ou renvoie un référentiel vide, rien n'est enregistré.
- Après le choix de la commune, un menu propose « restrictions » ou « vigilance » pour la première subentry.
- Aucune entité : #59 créera `<subentry_id>:section:<code>`. Le diagnostic ne donne que le nombre de tronçons.
- Niveau de preuve :
  - tests simulés : 13 tests natifs du flux de vigilance, passés pour la première fois en CI avec #213 (ils ont révélé un menu sans méthode d'étape, corrigé) ;
  - API réelle : sondes Sandre en lecture seule du 17 décembre sur des centres publics de commune (Tours, Aurillac) ;
  - Vigicrues réel : non. Le 17 décembre, de 18 h 59 UTC jusqu'à au moins 22 h UTC, toutes les routes `services/*` répondaient 302 vers l'accueil (maintenance). Les noms de LC185, LC285 et LC295 sont repris du Sandre et marqués « synthetic » ;
  - pas de recette HA DEV : aucune entité.

Prochaine étape : #59 (vigilance crue et entités, deuxième recette DEV).

Phase 5 (restrictions and flood vigilance): the VigiEau and Vigicrues contracts were qualified on live responses on 17 December 2026 (PR #196 and #197). They have tested offline adapters but no entities yet. Unknown or failed data never means "allowed" or "green". Per-use permissions (#56, PR #205) use four states, keep the order text verbatim and ignore the zone severity. The water-use profile (#54, PR #207) adds a place entry per commune with one subentry per VigiEau profile, without coordinates. Collection and entities (#55, PR #209 and #210) poll every 6 hours, expose one permission per water type and theme, a zone level and diagnostics, and passed the first HA DEV acceptance test on 17 December 2026 (Rennes, created, restarted, removed). Flood-vigilance sections (#58, PR #212 and #213) add one `vigilance` subentry per place with 1 to 10 sections, proposed from the official Sandre section lines within 10 km of the commune's public centre or entered by hand and checked against the Vigicrues reference list; nothing is saved when Vigicrues is down. No entities yet; Vigicrues itself was under maintenance on 17 December 2026, so its section names are not yet confirmed live. Next ticket: #59.
