# Preuves — Météo-France, Données Climatologiques (DPClim v1)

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

## Alternative relevée

Le jeu ouvert ci-dessus publie les mêmes pluies quotidiennes sans clé, en un fichier compressé par département (environ 320 Ko pour 2025-2026). Il n'est pas utilisé : la décision du 19 décembre 2026 (#61) porte sur l'API avec clé.
