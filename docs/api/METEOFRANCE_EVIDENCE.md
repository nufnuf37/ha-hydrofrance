# Preuves — Météo-France, pluie quotidienne

# Accès avec clé (DPClim v1)

Statut : `documentation_reviewed`. **Aucune réponse réelle de l'API n'a été lue : aucune clé n'était disponible le 29 décembre 2026.** Les tests utilisent des réponses simulées.

## Sources consultées le 29 décembre 2026

- Document OpenAPI du portail, « DonneesPubliquesClimatologie » v1, lu sans authentification.
- Sans clé, `liste-stations/quotidienne` répond HTTP 401, JSON, code `900902`. L'en-tête `apikey` figure parmi ceux que le service autorise.
- Jeu ouvert [Données climatologiques de base quotidiennes](https://www.data.gouv.fr/datasets/donnees-climatologiques-de-base-quotidiennes) : Licence Ouverte 2.0, mis à jour le jour même. Le fichier d'Indre-et-Loire contient la valeur du 27 décembre 2026 dans les colonnes `RR` et `QRR`.

## Opérations utilisées

Base : `https://public-api.meteofrance.fr/public/DPClim/v1`.

| Opération | Paramètres | Réponses documentées |
|---|---|---|
| `/liste-stations/quotidienne` | `id-departement` (entier ; 20 pour la Corse, 985 pour Mayotte), `parametre=precipitation` | 200, 401, 403, 404, 429 |
| `/commande-station/quotidienne` | `id-station` (8 chiffres), `date-deb-periode`, `date-fin-periode` (ISO 8601 UTC) | 202 acceptée, 400, 401, 403, 404, 429 |
| `/commande/fichier` | `id-cmde` | 201 fichier, 204 en attente, 404, 410 déjà livré, 500, 507 trop volumineux |

## À vérifier avec une clé

- [ ] Champs de la liste des stations : `id`, `nom`, `posteOuvert`, `lat`, `lon`. Ils ne sont pas décrits par le document OpenAPI.
- [ ] Numéro de commande dans `elaboreProduitAvecDemandeResponse.return`. Lu dans un client tiers public, pas dans le document officiel.
- [ ] Type `text/csv`, séparateur `;`, colonnes `POSTE`, `DATE` (AAAAMMJJ) et `RR`. L'adaptateur accepte la virgule et le point décimal.
- [ ] Délai de préparation du fichier (60 s au plus sont attendues) et heure de publication de la veille.
- [ ] Quota réel par minute.

Toute différence donne une erreur explicite, jamais une valeur fausse.

# Accès sans clé (données ouvertes)

Statut : `live_verified`, lecture seule le 29 décembre 2026 vers 12 h 20 UTC. Jeu [Données climatologiques de base quotidiennes](https://www.data.gouv.fr/datasets/donnees-climatologiques-de-base-quotidiennes), Licence Ouverte 2.0.

| Requête | Résultat |
|---|---|
| `www.data.gouv.fr/api/2/datasets/6569b51ae64326786e4e8e1a/resources/?q=QUOT_departement_37_periode` | 200, 15 Ko, 6 fichiers ; celui en cours est `…_periode_2025-2026_RR-T-Vent` |
| `tabular-api.data.gouv.fr/api/resources/<id>/data/` avec `NUM_POSTE__exact`, `AAAAMMJJ__greater`, `AAAAMMJJ__less`, `columns` | 200, 96 jours en 7 Ko et 0,13 s ; les deux bornes sont incluses |
| Même opération avec `AAAAMMJJ__exact=2026-12-20` | 16 stations du département avec nom, position et pluie |
| `page_size=500` | 400 : 200 lignes au plus |
| Station inconnue | 200, 0 ligne |

- `RR` est en mm, `0` est un jour sec, `null` une valeur absente.
- `NUM_POSTE` est un nombre, sauf pour les départements 01 à 09 où c'est un texte qui garde son zéro initial (vérifié sur 01, 02, 05 et 09). Le filtre attend ce zéro. L'adaptateur accepte les deux formes.
- Mêmes requêtes lues pour 14 départements, dont la Corse, la Guadeloupe, la Guyane, La Réunion, Saint-Pierre-et-Miquelon, Mayotte et la Nouvelle-Calédonie.
- Le nom du fichier porte ses deux années et changera chaque janvier : l'adaptateur cherche le fichier à chaque lecture. Changement réel non observé.
- **Retard** : le 29 décembre, la table s'arrêtait au 26, le fichier source au 27. Une seule mesure.
- Fichiers présents pour 01 à 95, 971 à 975 et 984 à 988 (985 pour Mayotte, 20 pour la Corse).

## Choix entre les deux accès

Décision du mainteneur du 29 décembre 2026 : proposer les deux et expliquer l'intérêt de la clé. À mesurer dès qu'une clé est disponible : l'avance réelle de l'accès direct.
