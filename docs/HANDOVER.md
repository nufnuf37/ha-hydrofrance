# Reprise du développement HydroFrance

Dernière mise à jour : 16 décembre 2026. Pour tout agent IA ou développeur reprenant le projet.

## Démarrage
1. Lire AGENTS.md puis docs/PROJECT_STATUS.md, docs/ROADMAP.md, docs/BACKLOG.md, docs/ARCHITECTURE.md, docs/DATA_MODEL.md, docs/CONFIG_FLOW.md et docs/API_CONTRACTS.md. Lire les ADR et documents de module pertinents.
2. Vérifier le dépôt réel jeremy/ha-hydrofrance sur Gitea (https://gitea.nufnuf.net/jeremy/ha-hydrofrance ; depuis le 18 décembre 2026, GitHub nufnuf37/ha-hydrofrance est un miroir public poussé par Gitea, sans CI ; ses tickets servent aux utilisateurs), branche main. Ne jamais fusionner sur GitHub : le miroir l'écrase. Vérifier les PR ouvertes, leur head SHA, diff, tests et issues associées. Ne pas supposer que cet instantané est à jour.
3. Les PR #106 à #109 ont validé sur DEV la découverte et les modes domicile, coordonnées, commune et identifiant BSS. Les métadonnées station sont chargées une fois au démarrage de l’entrée après la première collecte, puis visibles sur le diagnostic de dernière mesure avec un lien ADES sur l’appareil. Vérifier la station existante et son historique après redémarrage.
4. Les options de station modifient l’intervalle de collecte et le seuil de fraîcheur sans recharger l’entrée. En recette, vérifier les réglages, restaurer les valeurs initiales et contrôler les identifiants et Recorder. Le test natif `test_two_entries_isolate_failure_and_recover` couvre l’isolation des stations et la reprise avec une panne simulée. La recette avec deux stations réelles sur DEV a réussi avant retrait de la station temporaire. La vérification Recorder après panne simulée a réussi dans une instance éphémère sur le serveur DEV. Les statistiques horaires de l’instance DEV habituelle alimentent les cartes du [guide piézométrie](PIEZOMETRY_DASHBOARD.md). Le #29 est clôturé. Il reste à examiner le rendu des cartes en session DEV, puis à poursuivre les tendances avec la [proposition sur les statistiques externes](adr/HISTORICAL_STATISTICS.md) et les [preuves des chroniques historiques](api/PIEZOMETRY_EVIDENCE.md).

## Méthode de collaboration
L'utilisateur souhaite que l'agent effectue lui-même les recherches, modifications Gitea et tests accessibles, plutôt que de transmettre du code à intégrer manuellement. Il a autorisé les fusions progressives des PR suffisamment relues et validées ; utiliser squash merge avec head SHA attendu lorsque possible, sans contourner les protections. Les modifications significatives doivent être testées et documentées. En cas de CI rouge, examiner les logs, corriger, relancer et vérifier. Ne jamais inventer un résultat ni promettre une action en arrière-plan.
La visibilité privée, l'absence de release externe et la séparation de la production restent impératives. Ne pas fusionner une fonctionnalité présentée comme stable si ses critères sont incomplets ; une brique partielle explicitement documentée peut être fusionnée si ses tests et sa revue sont satisfaisants. Ne fermer les issues que sur critères remplis.

## Validation
- Phase 1 : les critères de développement sont clôturés. Suivre la [proposition de recette DEV](PROJECT_STATUS.md#proposition-de-validation-de-la-phase-1) pour la validation de décision.
- Hors ligne : python -m unittest discover -s tests -v ; python -m compileall -q custom_components.
- HA natif : Python 3.14, environnement virtuel dédié, python -m pip install -r requirements-test-ha.txt ; python -m pip check ; python -m pytest -v tests/ha.
- CI Gitea Actions (runner `ha-dev` du LXC 362 : tests en conteneur sous le label `hydrofrance`, hassfest et déploiement DEV sur l'hôte sous `ha-dev` ; jamais `ubuntu-latest`, pris aussi par le runner global) : .gitea/workflows/scaffold.yml, ha-tests.yml et validate.yml (hassfest, #200) ; laboratoire API séparé. `hacs/action` refuse les dépôts privés : le test scaffold `test_hacs_local_validation` le remplace jusqu’à la publication, et les checks requis par la protection de branche attendent eux aussi la publication, à revoir sur Gitea (#93). Sur un commit de fusion, chercher les runs avec l’événement `push` et le SHA complet. Scaffold et HA natif couvrent les PR vers `main` ainsi que les push sur `main` et `dev/**`. Ouvrir les logs du job natif pour la ligne `ADES_RECORDER_VOLUME` et noter le SHA, la version HA et les limites de la mesure. Identifier séparément la mesure autonome sur DEV et la qualification API réelle. Les réponses API vides, erreurs et timeouts sont des résultats de qualification, même si le workflow est vert.
- Icônes et diagnostics piézométriques : contrôler le rendu des cinq entités et télécharger le diagnostic de l’entrée depuis Home Assistant. Vérifier la distinction entre âge et disponibilité, puis comparer les identifiants et quelques points Recorder de BSS999TEST ([pseudonyme](PRIVACY.md#stations-pseudonymisées--pseudonymised-stations)) avant et après le redémarrage DEV. Les horodatages de collecte concernent les appels terminés et sont conservés en mémoire. Pour simuler une panne, employer les tests automatisés ou une instance isolée.
- Données réelles : consulter docs/api/PIEZOMETRY_EVIDENCE.md et les runs dans PROJECT_STATUS.md. Utiliser uniquement des coordonnées de référence publiques et des identifiants publics, jamais les coordonnées du domicile dans les fixtures/logs.
- Recette HA DEV : conserver BSS999TEST et les cinq entités ; vérifier mise à jour, redémarrage, IDs stables, Recorder, états en cas de panne, récupération, nouvelle configuration sans stations inactives. Demander des logs expurgés si nécessaire. Depuis un poste autorisé sur le LAN, vérifier l'accès SSH au LXC DEV et le workflow de déploiement avant toute mise à jour. Le workflow **HA DEV sandbox** redéploie sur les push concernés vers main et dev/**. Pour une installation manuelle, sauvegarder l'intégration, garder le volume de configuration et redémarrer uniquement le conteneur DEV. L'API HA authentifiée permet de vérifier les états, l'historique et les formulaires temporaires de recherche. Annuler les formulaires après le test.

## Import historique ADES

Voir [le guide FR/EN](HISTORICAL_IMPORT.md) pour les actions d’import et d’annulation. Le démarrage et le redémarrage de l’intégration ne déclenchent pas de collecte historique. En recette, relever les cinq identifiants de BSS999TEST et des points Recorder natifs avant et après le déploiement. Pour vérifier le chemin d’import sans toucher à ces séries, utiliser un Recorder de test isolé. Le test natif de reprise recrée le moteur et relit le checkpoint écrit sur disque.

Pour la recette des tendances, utiliser une station de test distincte de BSS999TEST dans une session HA DEV authentifiée. Importer une période ADES qui couvre les heures de comparaison des trois fenêtres. Vérifier le résultat d’import, activer les tendances et comparer les trois capteurs, leurs horodatages et leur couverture aux moyennes horaires ADES. Consigner aussi les états indisponibles lorsque la couverture est insuffisante. Garder l’entrée, les cinq identifiants et les données natives de BSS999TEST.

Pour qualifier les révisions Hub’Eau, conserver un relevé de référence pour une station publique et des fenêtres UTC fixes de sept jours. Comparer les relevés réussis et entièrement paginés par horodatage, valeurs et qualification. Confirmer tout écart par une nouvelle lecture complète. Un timeout, une pagination incomplète ou une seule réponse vide ne prouve pas une suppression. Comparer les lignes brutes avant le filtre de qualification et demander une preuve source avant d’attribuer un retrait de Hub’Eau à une suppression dans ADES. Faire la qualification en lecture seule et suivre le [protocole des preuves API](api/PIEZOMETRY_EVIDENCE.md#révisions-et-suppressions-visibles-dans-hubeau--revisions-and-removals-visible-in-hubeau).

## Contrats de sécurité et de données
Voir AGENTS.md. L'intégration utilise la session HA partagée, async I/O, HTTPS vérifié, limites de réponse, cache borné, Retry-After. Aucune valeur fictive à zéro, aucun accès SQL Recorder direct. Distinguer profondeur de la nappe, altitude NGF, profondeur du forage, date de mesure, date de collecte et fraîcheur. Une proximité géographique n'établit pas l'origine de l'eau distribuée. Ne jamais remplacer automatiquement une station et fusionner ses séries. Les capteurs distants ne suffisent pas à établir une décision de santé ou de sécurité.

## Mise à jour des documents
Actualiser PROJECT_STATUS.md à chaque jalon, fusion importante, qualification API ou recette réelle, avec SHA/run/PR, limites et prochaine action. Actualiser HANDOVER.md lorsque la procédure de reprise change. Garder les détails techniques dans les documents spécialisés et les décisions dans les ADR. Ne pas y copier d'informations privées, secrets, adresses LAN ou coordonnées personnelles. Les issues et PR restent le journal du travail.

## Phase 2 — origine de l’eau potable

La phase 2 est close le 17 décembre 2026 (#5). Seule suite ouverte : #193, l’attestation SESV/ARS pour Lesges. Ne pas modifier `resource_lesges` sans cette preuve. Le [guide UDI](UDI_HOME_ASSISTANT.md) décrit le parcours, la confirmation BDLISA, la carte Lovelace et la sémantique de la provenance.

Pour toute recette qui touche au parcours UDI :
1. Avant toute action, relever par l’API (jeton DEV dédié, jamais enregistré) les identifiants d’entités et les premiers points Recorder de Paris `075000221`, de Lesges `002001261`, des piézomètres et de K490003010.
2. Paris : reconfigurer sans ressources et vérifier la branche Voulzie–Champigny et ses attributs. Lesges au 13 mars 2026 : l’étape doit rester « ressource inconnue ». Fermer le formulaire sans enregistrer.
3. Confirmation BDLISA : utiliser uniquement des identifiants publics (BSS001HMAP, un candidat ; BSS999TEST, cas ambigu) sur une entrée de test. Ne jamais confirmer de code pour une entrée réelle.
4. Redémarrer uniquement le conteneur DEV, comparer les relevés, puis télécharger le diagnostic et vérifier qu’il ne contient ni code déclaré ni coordonnée.

Après la recette du 17 décembre, l’entrée de test `UDI · 37031` a été supprimée avec l’accord du mainteneur. DEV conserve ses 5 entrées et 28 identifiants d’origine. Voir [le journal de validation](PROJECT_STATUS.md#phase-2--découverte-dans-configflow).

## Phase 4 — stations de rivière

Les stations de rivière ont leur propre type d’entrée (`entry_type: hydrometry`), leur collecteur et leurs sept entités. Le [guide FR/EN](HYDROMETRY_HOME_ASSISTANT.md) consigne la recette du 16 décembre 2026. L’instance DEV conserve la station publique K490003010 (la Loire à Tours).

Pour une recette qui touche aux rivières :
1. Avant toute action, relever les identifiants d’entités et les premiers points Recorder de BSS999TEST, des UDI de Paris et de K490003010.
2. Pour la recherche, utiliser uniquement un point public, par exemple le centre de Tours de l’API Géo, puis annuler le formulaire.
3. Restaurer les options par défaut (30 min, 6 h) après un essai.
4. Redémarrer uniquement le conteneur DEV, puis comparer les relevés.
5. Télécharger le diagnostic et vérifier qu’il ne contient aucune coordonnée.

La qualification réelle de l’API reste distincte de la recette DEV : voir les [preuves Hub’Eau Hydrométrie](api/HYDROMETRY_EVIDENCE.md). La piézométrie ne réévalue pas encore sa fraîcheur pendant une panne longue.

## Phase 5 — restrictions d’eau

Les restrictions VigiEau passent par une entrée « lieu » (`location:<INSEE>`) et une subentry par profil ([ADR-0007](adr/0007-location-subentries.md), [CONFIG_FLOW.md](CONFIG_FLOW.md#restrictions-deau--water-restrictions)). Après la recette du 17 décembre 2026 (#55), DEV ne garde aucun lieu.

Pour une recette qui touche aux restrictions :
1. Avant toute action, relever par l’API (jeton DEV dédié, jamais affiché ni enregistré) les entrées, les identifiants d’entités, les appareils, les réparations et les premiers points Recorder de BSS999TEST, des UDI de Paris et de K490003010.
2. Créer le lieu par le vrai flux sur une commune publique (Rennes 35238 : une zone AEP sous arrêté ; Tours 37261 : absence confirmée). Ne jamais choisir le domicile ni saisir de coordonnées. Après un 409, prendre le centre public de la commune.
3. Comparer états et attributs (zone, niveau, dates, révision, usages) avec un appel direct en lecture seule à `zones/v2`, en datant la preuve. Une thématique absente de l’arrêté doit rester inconnue (`use_not_listed`).
4. Télécharger le diagnostic et lire les journaux : ni code INSEE, ni coordonnée, ni nom de zone dans le diagnostic.
5. Redémarrer uniquement le conteneur DEV, puis comparer les relevés. Une nouvelle requête VigiEau après le redémarrage est normale, car le cache ne dure que la session.
6. Supprimer le lieu de test avec l’accord du mainteneur, puis vérifier que DEV est revenu exactement au relevé initial.
