# ADR-0003 — Disponibilité, fraîcheur et qualité
Statut : proposé. Issues #21 #27 #38 #41.
## Contexte
Une réponse HTTP valide peut contenir des mesures anciennes ; les analyses peuvent être censurées et les conclusions sanitaires ne sont pas des scores calculés.
## Décision proposée
Séparer état de collecte, validité de l'observation et fraîcheur. Mesures live obsolètes indisponibles par défaut, dernière analyse sanitaire conservée avec date/ancienneté et diagnostic. Valeur censurée conserve opérateur et seuil, pas de nombre exact fictif. Dates réelles séparées des dates de récupération. Conclusions officielles restituées sans extrapolation.
## Alternatives
Dernière valeur toujours disponible : risque d'automatisation sur donnée ancienne. Zéro de substitution : historique faux. Score global : interprétation non validée.
## Conséquences
Plusieurs états diagnostiques et règles par module ; UX doit expliciter inconnu et indisponible. Aucune automatisation par défaut déduisant autorisation de l'absence de données.
## Validation
Fixtures vides, anciennes, censurées, négatives, erreurs réseau et conclusions absentes ; tests de transition et de reprise.
