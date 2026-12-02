# ADR-0004 — Historique et Recorder
Statut : proposé, décision d'implémentation suspendue au prototype #66. Issues #67 #68 #73.
## Contexte
Les utilisateurs souhaitent disposer d'un historique dès l'installation ; les chroniques consolidées et les états HA collectés n'ont pas la même granularité.
## Décision proposée
Recorder natif pour les états collectés. Étudier interfaces statistiques externes supportées sur HA cible pour importer des séries historiques distinctes ; jamais d'écriture SQL directe. Import opt-in, borné, annulable, checkpoints et identités stables.
## Alternatives
Injection directe DB : fragile et non retenue. Attendre uniquement le polling : simple mais sans historique initial. Base externe obligatoire : contraire au produit.
## Conséquences
Les graphiques natifs peuvent nécessiter des séries statistiques distinctes ; valider UX avant de promettre une fusion. Corrections, granularité et déduplication doivent être explicites.
## Validation
Prototype sur HA cible, relance idempotente, reprise après arrêt, comparaison agrégats, mémoire et temps de traitement.
