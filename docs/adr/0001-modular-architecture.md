# ADR-0001 — Architecture modulaire et collecte asynchrone
Statut : proposé. Issues #20 #22.
## Contexte
Plusieurs fournisseurs ont des cadences, erreurs et schémas différents. Un capteur REST par valeur multiplierait les appels ; une panne unique ne doit pas immobiliser le produit.
## Décision proposée
Clients API asynchrones indépendants de HA pour parsing métier, session HTTP HA injectée ; coordinators par source et périmètre de collecte ; plateformes HA limitées à l'adaptation des modèles et à la présentation. Modules facultatifs. Dépendances orientées API → modèle → coordinator → entité, sans import inverse. Tâches annulées au unload.
## Alternatives
REST YAML : simple mais configuration et partage limités. Coordinator global : couplage des pannes et cadences. Bibliothèque Python externe immédiate : charge de publication prématurée.
## Conséquences
Tests isolés, partage des requêtes, gestion du cycle de vie nécessaire. Définir clé de cache et stratégie de partage multi-lieux ; pas de singleton mutable non borné.
## Validation
Tests de fréquence, panne isolée, annulation et absence d'I/O bloquante ; validation version HA cible.
