# Recettes HA DEV par module

Procédures de recette sur l’instance HA DEV, reprises telles quelles de l’ancien HANDOVER (dernière mise à jour du 16 décembre 2026). Les règles communes sont dans [HANDOVER.md](HANDOVER.md#recette-ha-dev). Les comptes d’entités, les entrées citées et les mentions « reste à », « pas encore » datent de ces recettes : relever l’état réel de DEV et des tickets avant d’agir. Restaurer des options « par défaut » revient ici à retrouver l’état d’avant la recette.

## Piézométrie (phase 1)

- Validation de décision de la phase 1 : [proposition de recette DEV](PROJECT_STATUS.md#proposition-de-validation-de-la-phase-1) (archive).
- Mesure Recorder en CI : ouvrir les journaux du job natif pour la ligne `ADES_RECORDER_VOLUME` et noter le SHA, la version HA et les limites de la mesure. Identifier séparément la mesure autonome sur DEV et la qualification API réelle.
- Les PR #106 à #109 ont validé sur DEV la découverte et les modes domicile, coordonnées, commune et identifiant BSS. Les métadonnées station sont chargées une fois au démarrage de l’entrée après la première collecte, puis visibles sur le diagnostic de dernière mesure avec un lien ADES sur l’appareil. Vérifier la station existante et son historique après redémarrage.
- Les options de station modifient l’intervalle de collecte et le seuil de fraîcheur sans recharger l’entrée. En recette, vérifier les réglages, restaurer les valeurs initiales et contrôler les identifiants et Recorder. Le test natif `test_two_entries_isolate_failure_and_recover` couvre l’isolation des stations et la reprise avec une panne simulée. La recette avec deux stations réelles sur DEV a réussi avant retrait de la station temporaire. La vérification Recorder après panne simulée a réussi dans une instance éphémère sur le serveur DEV. Les statistiques horaires de l’instance DEV habituelle alimentent les cartes du [guide piézométrie](PIEZOMETRY_DASHBOARD.md). Le #29 est clôturé. Il reste à examiner le rendu des cartes en session DEV, puis à poursuivre les tendances avec la [proposition sur les statistiques externes](adr/HISTORICAL_STATISTICS.md) et les [preuves des chroniques historiques](api/PIEZOMETRY_EVIDENCE.md).
- Icônes et diagnostics piézométriques : contrôler le rendu des cinq entités et télécharger le diagnostic de l’entrée depuis Home Assistant. Vérifier la distinction entre âge et disponibilité, puis comparer les identifiants et quelques points Recorder de BSS999TEST ([pseudonyme](PRIVACY.md#stations-pseudonymisées--pseudonymised-stations)) avant et après le redémarrage DEV. Les horodatages de collecte concernent les appels terminés et sont conservés en mémoire. Pour simuler une panne, employer les tests automatisés ou une instance isolée.
- Données réelles : consulter docs/api/PIEZOMETRY_EVIDENCE.md et les runs dans PROJECT_STATUS.md. Utiliser uniquement des coordonnées de référence publiques et des identifiants publics, jamais les coordonnées du domicile dans les fixtures/logs.
- Recette HA DEV : conserver BSS999TEST et les cinq entités ; vérifier mise à jour, redémarrage, IDs stables, Recorder, états en cas de panne, récupération, nouvelle configuration sans stations inactives. Demander des logs expurgés si nécessaire. Depuis un poste autorisé sur le LAN, vérifier l'accès SSH au LXC DEV et le workflow de déploiement avant toute mise à jour. Le workflow **HA DEV sandbox** redéploie sur les push concernés vers main et dev/**. Pour une installation manuelle, sauvegarder l'intégration, garder le volume de configuration et redémarrer uniquement le conteneur DEV. L'API HA authentifiée permet de vérifier les états, l'historique et les formulaires temporaires de recherche. Annuler les formulaires après le test.

## Import historique ADES

Voir [le guide FR/EN](HISTORICAL_IMPORT.md) pour les actions d’import et d’annulation. Le démarrage et le redémarrage de l’intégration ne déclenchent pas de collecte historique. En recette, relever les cinq identifiants de BSS999TEST et des points Recorder natifs avant et après le déploiement. Pour vérifier le chemin d’import sans toucher à ces séries, utiliser un Recorder de test isolé. Le test natif de reprise recrée le moteur et relit le checkpoint écrit sur disque.

Pour la recette des tendances, utiliser une station de test distincte de BSS999TEST dans une session HA DEV authentifiée. Importer une période ADES qui couvre les heures de comparaison des trois fenêtres. Vérifier le résultat d’import, activer les tendances et comparer les trois capteurs, leurs horodatages et leur couverture aux moyennes horaires ADES. Consigner aussi les états indisponibles lorsque la couverture est insuffisante. Garder l’entrée, les cinq identifiants et les données natives de BSS999TEST.

Pour qualifier les révisions Hub’Eau, conserver un relevé de référence pour une station publique et des fenêtres UTC fixes de sept jours. Comparer les relevés réussis et entièrement paginés par horodatage, valeurs et qualification. Confirmer tout écart par une nouvelle lecture complète. Un timeout, une pagination incomplète ou une seule réponse vide ne prouve pas une suppression. Comparer les lignes brutes avant le filtre de qualification et demander une preuve source avant d’attribuer un retrait de Hub’Eau à une suppression dans ADES. Faire la qualification en lecture seule et suivre le [protocole des preuves API](api/PIEZOMETRY_EVIDENCE.md#révisions-et-suppressions-visibles-dans-hubeau--revisions-and-removals-visible-in-hubeau).

## Phase 2 — origine de l’eau potable

La phase 2 est close le 17 décembre 2026 (#5). Seule suite ouverte : #193, l’attestation SESV/ARS pour Lesges. Ne pas modifier `resource_lesges` sans cette preuve. Le [guide UDI](UDI_HOME_ASSISTANT.md) décrit le parcours, la confirmation BDLISA, la carte Lovelace et la sémantique de la provenance.

Pour toute recette qui touche au parcours UDI :
1. Avant toute action, relever par l’API (jeton DEV dédié, jamais enregistré) les identifiants d’entités et les premiers points Recorder de Paris `075000221`, de Lesges `002001261`, des piézomètres et de K490003010.
2. Paris : reconfigurer sans ressources et vérifier la branche Voulzie–Champigny et ses attributs. Lesges au 13 mars 2026 : l’étape doit rester « ressource inconnue ». Fermer le formulaire sans enregistrer.
3. Confirmation BDLISA : utiliser uniquement des identifiants publics (BSS001HMAP, un candidat ; BSS999TEST, cas ambigu) sur une entrée de test. Ne jamais confirmer de code pour une entrée réelle.
4. Redémarrer uniquement le conteneur DEV, comparer les relevés, puis télécharger le diagnostic et vérifier qu’il ne contient ni code déclaré ni coordonnée.

Après la recette du 17 décembre, l’entrée de test `UDI · 37031` a été supprimée avec l’accord du mainteneur. DEV conserve ses 5 entrées et 28 identifiants d’origine. Voir [le journal de validation](PROJECT_STATUS.md#phase-2--découverte-dans-configflow) (archive).

## Phase 4 — stations de rivière

Les stations de rivière ont leur propre type d’entrée (`entry_type: hydrometry`), leur collecteur et leurs sept entités. Le [guide FR/EN](HYDROMETRY_HOME_ASSISTANT.md) consigne la recette du 16 décembre 2026. L’instance DEV conserve la station publique K490003010 (la Loire à Tours).

Pour une recette qui touche aux rivières :
1. Avant toute action, relever les identifiants d’entités et les premiers points Recorder de BSS999TEST, des UDI de Paris et de K490003010.
2. Pour la recherche, utiliser uniquement un point public, par exemple le centre de Tours de l’API Géo, puis annuler le formulaire.
3. Restaurer les options par défaut (30 min, 6 h) après un essai.
4. Redémarrer uniquement le conteneur DEV, puis comparer les relevés.
5. Télécharger le diagnostic et vérifier qu’il ne contient aucune coordonnée.

La qualification réelle de l’API reste distincte de la recette DEV : voir les [preuves Hub’Eau Hydrométrie](api/HYDROMETRY_EVIDENCE.md). La piézométrie ne réévalue pas encore sa fraîcheur pendant une panne longue.

## Mon domicile (#246, lot D)

Le parcours part de la position du domicile de l’instance. **Avant la recette, vérifier que le domicile de HA DEV est un point public** (par exemple le centre d’une commune publique), jamais un domicile réel. Sinon, demander au mainteneur avant d’agir.
1. Relever l’état d’avant (`snapshot`) : entrées, identifiants d’entités, appareils, réparations et premiers points Recorder.
2. Lancer « Mon domicile » par le vrai flux, tous modules cochés. Vérifier l’étape d’attente, puis le récapitulatif : libellés traduits « Ajouter » et « Ne pas ajouter » à côté des libellés de stations, nappe et rivière présélectionnées, aucun tronçon coché, réseau coché seulement s’il est seul.
3. Valider, puis contrôler les entrées, sous-entrées, entités et données. Les données doivent être identiques à celles des parcours détaillés, sans coordonnée. Lire les journaux.
4. Relancer le parcours : tout ce qui vient d’être créé doit apparaître « déjà configuré ».
5. Supprimer les entrées créées avec l’accord du mainteneur, puis vérifier le retour exact à l’état d’avant (mêmes identifiants d’entités et premiers points).

## Phase 5 — restrictions d’eau

Les restrictions VigiEau passent par une entrée « lieu » (`location:<INSEE>`) et une subentry par profil ([ADR-0007](adr/0007-location-subentries.md), [CONFIG_FLOW.md](CONFIG_FLOW.md#restrictions-deau--water-restrictions)). Après la recette du 17 décembre 2026 (#55), DEV ne garde aucun lieu.

Pour une recette qui touche aux restrictions :
1. Avant toute action, relever par l’API (jeton DEV dédié, jamais affiché ni enregistré) les entrées, les identifiants d’entités, les appareils, les réparations et les premiers points Recorder de BSS999TEST, des UDI de Paris et de K490003010.
2. Créer le lieu par le vrai flux sur une commune publique (Rennes 35238 : une zone AEP sous arrêté ; Tours 37261 : absence confirmée). Ne jamais choisir le domicile ni saisir de coordonnées. Après un 409, prendre le centre public de la commune.
3. Comparer états et attributs (zone, niveau, dates, révision, usages) avec un appel direct en lecture seule à `zones/v2`, en datant la preuve. Une thématique absente de l’arrêté doit rester inconnue (`use_not_listed`).
4. Télécharger le diagnostic et lire les journaux : ni code INSEE, ni coordonnée, ni nom de zone dans le diagnostic.
5. Redémarrer uniquement le conteneur DEV, puis comparer les relevés. Une nouvelle requête VigiEau après le redémarrage est normale, car le cache ne dure que la session.
6. Supprimer le lieu de test avec l’accord du mainteneur, puis vérifier que DEV est revenu exactement au relevé initial.
