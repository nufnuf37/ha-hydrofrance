# Stratégie de tests
Statut : plan de validation, aucun résultat de test revendiqué. Voir #17 #19 #29 #73 #94 #95.
## Niveaux
1. Unitaires : modèles, parseurs, conversions, calculs, provenance, tri, fraîcheur et erreurs. Horloge injectée ou figée ; aucune dépendance réseau.
2. Contrats : fixtures réelles datées et anonymisées, schéma source, URL sans secret, licence et version. Capturer aussi réponses vides, partielles et erreurs. Les tests live sont séparés, opt-in, limités en fréquence et jamais nécessaires pour une PR normale.
3. Intégration HA : pytest et support de test adapté à la version cible ; mock HTTP, ConfigFlow/OptionsFlow, config entry setup/retry/unload/migration, registry et coordinators.
4. Recette : instance HA de développement isolée, installation privée, configuration UI, cartes, Recorder, redémarrage, panne et reprise. Aucun déploiement production implicite.
## Matrice minimale
| Domaine | Cas obligatoires |
|---|---|
| Transport | 200, 204, 400, 401/403, 404, 429/Retry-After, 5xx, timeout, DNS, JSON invalide, pagination cyclique, annulation |
| Observations | tableau vide, null, valeur texte, NaN/Inf, négative valide, date ambiguë/future, heure DST, correction et doublon |
| Géographie | limites de rayon, distance, commune multi-UDI, aquifère absent, lien probable, conflit de preuves |
| HA | config interrompue, doublon, aucune station, setup retry, unload, reload, options, renommage, migration, changement station |
| Qualité | seuil censuré, unités mixtes, prélèvement multiparamètre, conclusion officielle absente, seuils millésimés |
| Vigilance | conditionnel, arrêté expiré/futur, zone hors couverture, données obsolètes, transitions unknown/valide |
| Pluie/consommation | reset, compteur remplacé, trous, fenêtres glissantes, fuseau, couverture partielle |
| Historique | chevauchement fenêtres, import relancé, checkpoint, correction, arrêt HA, volume élevé, absence de SQL direct |
| Confidentialité | diagnostics expurgés, URL avec coordonnées/token, logs erreur fournisseur, fixtures publiques |
## CI
Ruff (format et lint), vérification de types selon configuration retenue, pytest, validation manifeste et contrôles HACS/HA réellement applicables. Couverture cible 90 % sur code métier, non substitut à la couverture des branches critiques. Versions Python et HA épinglées en fonction de la matrice vérifiée ; tester version minimale et récente supportée. Permissions CI minimales ; pas de secret dans tests PR.
## Recette de release
Rapport par version : tests exécutés et résultats, versions utilisées, contrats live vérifiés et date, limitations, migrations, régression, sécurité et documentation. Une issue n'est pas terminée si un critère bloquant reste non vérifié. Toute exception documentée et approuvée. Publication publique interdite sans décision explicite.
