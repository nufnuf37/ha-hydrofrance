# Vigilance crues / Flood vigilance (#59)

Statut : partie pure (`vigilance_state.py`, PR A de #59), collecte et entités (`vigilance_ha.py`, PR B). Entités : [ENTITY_CATALOG.md](ENTITY_CATALOG.md). Recette HA DEV : à faire avant fusion de la PR B. Le contrat de la source est décrit dans [api/VIGICRUES_EVIDENCE.md](api/VIGICRUES_EVIDENCE.md).

Status: pure part (PR A) and collection and entities (`vigilance_ha.py`, PR B). HA DEV acceptance pending before PR B is merged.

## Règle / Rule

Règle de #9, appliquée de façon asymétrique comme pour les restrictions (#55) :

- **vert** n'est affiché que si la dernière collecte a réussi, si elle date de moins de 3 h et si le bulletin date de moins de 24 h ;
- un niveau **jaune, orange ou rouge** déjà lu reste affiché après un échec de collecte, jusqu'à ce que la collecte (3 h) ou le bulletin (24 h) soit périmé ;
- un tronçon absent du bulletin, un niveau illisible, un bulletin non daté ou daté de plus de 10 min dans le futur (tolérance d'horloge de l'adaptateur) donnent **inconnu**, avec un motif. Aucun niveau n'est inventé.

Green is shown only from a successful, fresh collection (under 3 h) of a fresh bulletin (under 24 h). A known yellow, orange or red level stays shown after a failed attempt until the data is stale. Missing, unreadable, undated or future data is unknown with a reason, never green.

## Seuils / Thresholds

| Seuil | Valeur | Justification |
|---|---|---|
| Bulletin périmé | 24 h après `DtHrInfoVigiCru` | Production « au moins deux fois par jour, à 10h et 16h » : l'écart normal le plus long est la nuit, environ 18 h. |
| Collecte périmée | 3 h après le dernier succès | Polling prévu à 15 min ; 3 h laissent passer plusieurs échecs isolés. |

## Motifs / Reasons

`official`, `not_covered` (tronçon absent du bulletin), `invalid_level`, `bulletin_undated`, `bulletin_in_future`, `bulletin_stale`, `stale` (collecte périmée), `collection_failed`, `no_collection`.

Niveau maximal sur les tronçons suivis : le plus haut niveau connu s'il est jaune ou plus ; vert seulement si **tous** les tronçons sont officiellement verts ; sinon inconnu (`section_unknown`, ou `no_section` sans tronçon).

Highest level over the tracked sections: the highest known level when it is yellow or worse; green only when every section is officially green; otherwise unknown.

## Attributs / Attributes

`reason`, `section_name`, `bulletin` (référence `RefInfoVigiCru`), `published_at`, `retrieved_at`, `official_url` (https://www.vigicrues.gouv.fr/). Le code du tronçon n'est jamais exposé en attribut : il reste dans l'identifiant unique de l'entité ; un nom qui le reprend est omis. Attribution : « Vigicrues — Service central Vigicrues, Licence Ouverte 2.0 ».

The section code is never an attribute; it stays in the entity unique id.
