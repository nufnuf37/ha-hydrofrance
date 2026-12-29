# Cumuls de pluie / Rainfall totals

Depuis 0.8.0 (#61 à #65). Deux sources au choix, une entrée par source, jamais fusionnées ni comparées automatiquement.

## Pluviomètre de Home Assistant

Le capteur doit dire ce qu'il mesure :

| Classe d'état | Unité | Lecture |
|---|---|---|
| `total` ou `total_increasing` | mm, cm, in | compteur : on additionne les hausses, remises à zéro comprises |
| `measurement` | mm/h, mm/j, in/h, in/j | intensité : la moyenne d'une heure en mm/h est la pluie de cette heure en mm |
| `measurement` | mm, cm, in | **refusé** : cumul du jour, fenêtre glissante ou basculement d'auget, rien ne le dit |

- Les cumuls (24 h, 7, 30 et 90 jours) viennent des statistiques horaires du Recorder. Remises à zéro, unités et redémarrages sont donc traités par Home Assistant, et l'historique du capteur sert dès l'ajout.
- Choix d'architecture : pas d'abonnement aux changements d'état ni de stockage propre, comme l'envisageait #62. Les statistiques donnent le même résultat sans état à conserver. Contrepartie : la fenêtre s'arrête à la dernière heure pleine.
- Le capteur est suivi par son identifiant de registre : le renommer ne casse rien. S'il est supprimé, les cumuls deviennent indisponibles.
- Une variation horaire négative est une correction : l'heure est comptée comme non documentée.

## Station Météo-France (facultatif)

| | Sans clé | Avec clé |
|---|---|---|
| Inscription | aucune | compte gratuit Météo-France |
| Chemin | données ouvertes, via data.gouv.fr | Météo-France directement |
| Dernier jour | en général 2 à 3 jours plus tôt | peut arriver plus tôt (à mesurer) |
| Valeurs | paramètre `RR` de la base climatologique | le même |
| État | vérifié sur les données réelles | à vérifier avec une vraie clé |

**À quoi sert la clé ?** À obtenir les derniers jours plus tôt et à ne pas dépendre de data.gouv.fr. Pour des cumuls sur 7, 30 ou 90 jours, l'accès sans clé suffit.

Obtenir une clé :
1. Créer un compte sur [portail-api.meteofrance.fr](https://portail-api.meteofrance.fr/).
2. S'abonner à l'API « Données Climatologiques ».
3. Générer une clé de type « API Key » (pas un jeton OAuth2, qui expire au bout d'une heure).

La clé n'est demandée qu'une fois pour toutes les stations. Menu « Reconfigurer » de l'entrée : ajouter une clé, la changer, ou laisser le champ vide pour revenir à l'accès sans clé. L'entrée, ses entités et leur historique restent. Les stations qui partageaient la clé suivent.

- La liste propose les 15 stations les plus proches du centre public de la commune, **dans son département seulement**.
- Pluie quotidienne : paramètre `RR`, de 6 h UTC à 6 h UTC le lendemain.
- Lecture toutes les 6 heures sur 95 jours, pour prendre en compte les corrections. Au-delà de 7 jours sans nouvelle valeur, les cumuls sont inconnus.

## États et attributs

- `coverage_percent` : part de la période documentée. Sous 90 %, l'état est inconnu et `partial_total_mm` donne la somme connue.
- `reason` : `no_data`, `insufficient_coverage` ou `outdated`.
- `window_start`, `window_end` : la période. Pour Météo-France, `window_end` est le dernier jour compris.
- Classe d'état `measurement` : un cumul glissant monte et descend, ce n'est pas un compteur.

Une station proche ne mesure pas la pluie tombée chez vous, surtout en cas d'orage.

**English.** Rainfall totals come either from a local rain sensor (Recorder hourly statistics: 24 h, 7, 30 and 90 days) or from a Météo-France station (daily values; open data without a key, or directly with your own free API key, which may bring the latest days earlier). The two are never merged. A total needs 90% of its window; otherwise it is unknown, with the coverage and the partial sum. Sensors whose meaning is ambiguous are refused.
