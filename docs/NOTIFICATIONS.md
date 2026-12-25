# Notifications (blueprints opt-in) — #60

HydroFrance ne notifie rien par défaut. Trois blueprints d'automatisation sont fournis dans `blueprints/automation/hydrofrance/`. Pour les utiliser, importez-les (Paramètres → Automatisations → Blueprints → Importer, ou copie dans `config/blueprints/automation/hydrofrance/`), puis créez une automatisation par entité suivie, ou une seule pour plusieurs entités d'un même lieu avec `me_prevenir_lieu.yaml`.

Seule l'entité est à choisir. L'action vaut par défaut une notification dans Home Assistant (cloche), en français, remplacée à chaque changement de la même entité (`notification_id` = `hydrofrance_<entity_id>`). Pour être prévenu sur le téléphone, remplacez-la par votre action de notification ; les variables listées ci-dessous restent disponibles. Sans valeur par défaut, l'éditeur refusait d'enregistrer (« Missing input notify_action », constaté le 19/12/2026).

HydroFrance sends no notification by default. Three opt-in automation blueprints are provided; import them and create one automation per tracked entity, or one automation for a whole place with `me_prevenir_lieu.yaml`. Only the entity is required: the action defaults to a French persistent notification, replaced on each change of the same entity.

| Blueprint | Entité | Notifie | Ne notifie jamais |
|---|---|---|---|
| `vigilance_crues.yaml` | niveau d'un tronçon ou niveau maximal (#59) | changement entre deux niveaux connus (vert, jaune, orange, rouge), au-dessus d'un seuil (jaune par défaut) | un passage par « inconnu » ou « indisponible » : ni panne, ni bulletin périmé, ni « retour au vert » inventé |
| `me_prevenir_lieu.yaml` | plusieurs entités d'un lieu, en une automatisation (#246) : usages, niveau de restriction, vigilance, rivière, nappe | usages et niveau de restriction : changement entre deux états connus ; vigilance : mêmes règles que `vigilance_crues.yaml` ; rivière et nappe : franchissement d'un seuil « au-dessus de » ou « en dessous de », dans les deux sens | un passage par « inconnu » ou « indisponible » ; une valeur de rivière ou de nappe sans seuil saisi ; une date |
| `restrictions_usage.yaml` | autorisation d'un usage (#55) | changement entre deux états connus (autorisé, interdit, sous conditions) | une fin de restriction déduite d'un état inconnu (arrêté expiré, donnée périmée, panne) |

- **Déclenchement sur changement réel** : le déclencheur d'état réagit aussi aux changements d'attributs, mais la condition exige un état connu des deux côtés et différent, ce qui les écarte. Au démarrage de Home Assistant, un passage de « inconnu » ou « indisponible » à un état connu ne notifie pas ; un vrai changement entre deux états connus, lui, notifie, même juste après le démarrage. Une entité ajoutée ou supprimée ne notifie pas.
- **Dédoublonnage** : un seul message par transition ; le mode `queued` (10 au plus) garde l'ordre des transitions rapprochées.
- **Lien officiel** : `url` (Vigicrues) et `document_url` (arrêté VigiEau) sont disponibles dans le modèle du message.
- **Aucune commande automatique** : l'action est entièrement la vôtre (notification, le plus souvent). Aucun arrosage ni aucune pompe n'est piloté par défaut.

Tests : `tests/ha/test_blueprints.py` rend les conditions pour toutes les transitions possibles.

Only transitions between two known states notify; nothing is inferred from unknown or unavailable (no invented end of restriction or return to green). No automatic command.
