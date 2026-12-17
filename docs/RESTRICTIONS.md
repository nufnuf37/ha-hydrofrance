# Permissions par usage / Per-use permissions

Statut : modèle pur, testé hors ligne sur des réponses réelles de VigiEau (#56), branché sur les entités de restrictions depuis #55 ([collecte et entités](CONFIG_FLOW.md#collecte-et-entités--collection-and-entities)). Le profil, les types d'eau et les thématiques suivies se configurent depuis #54 ([parcours](CONFIG_FLOW.md#restrictions-deau--water-restrictions)).

Status: pure model, tested offline on live VigiEau responses (#56), used by the restrictions entities since #55. Profile, water types and themes are configured since #54.

## États / States

Le module `custom_components/hydrofrance/restrictions.py` donne, pour un type d'eau (AEP, SUP ou SOU) et une sélection d'usages (une thématique VigiEau comme « Arroser », ou un usage précis), l'un de ces quatre états :

| État | Sens | Quand |
|---|---|---|
| `allowed` | autorisé | absence de restriction confirmée par la source (`confirmed_none` daté), ou texte exact « Pas de limitation sauf arrêté spécifique » (ou « …arrêté municipal spécifique ») |
| `prohibited` | interdit | texte réduit à « Interdit », « Interdiction » ou « Interdiction totale », sans rien d'autre |
| `conditional` | conditionnel | interdiction suivie d'horaires, d'exceptions ou d'une portée ; autorisation, réduction, restriction ou limitation |
| `unknown` | inconnu | tout le reste |

The four states are `allowed`, `prohibited`, `conditional` and `unknown`. Only a dated `confirmed_none` or the exact phrase "Pas de limitation sauf arrêté (municipal) spécifique" gives `allowed`.

Chaque résultat garde le texte de l'arrêté **tel quel** (horaires, exceptions, sauts de ligne), la thématique, le nom de l'usage, les profils concernés, la zone (nom, code, niveau), l'arrêté (dates, fin ouverte, liens vers le PDF et l'arrêté cadre), `asOf` et `sourceRevision`. Un état `conditional` n'est jamais réduit à vrai ou faux : les états et les objets de résultat refusent même un test booléen implicite (`TypeError`), il faut les comparer explicitement.

Every result keeps the order text verbatim, with the theme, use name, profiles, zone, order dates and links, `asOf` and `sourceRevision`. A conditional state is never reduced to a boolean: states and result objects refuse implicit truth tests and must be compared explicitly.

## Règle de décision / Decision rule

1. Type d'eau inconnu pour l'adaptateur (`unavailable`, 409, disponibilité absente, zone invalide…) → `unknown`, motif `lookup_<raison>`. Type d'eau non demandé → `unknown`.
2. `no_restriction_confirmed` → `allowed`, si la confirmation est datée et sans zone (sinon `unknown`, `invalid_confirmation`).
3. Zone restreinte :
   - liste d'usages incomplète (`uses_complete=False`) → `unknown` (`uses_incomplete`), même si des usages de la sélection sont lisibles ;
   - sélection par thématique et usage sans thématique dans la zone → `unknown` (`theme_missing`) : il pourrait en faire partie ;
   - aucun usage sélectionné dans une liste complète → `unknown` (`use_not_listed`) ;
   - sinon, classement du texte de chaque usage.
4. Classement du texte : comparaison sur une forme normalisée (NFC sans équivalences de compatibilité, espace de largeur nulle lue comme une espace, caractères de jointure retirés, espaces fusionnés, minuscules, accents français retirés sur une voyelle ou un c, un seul point final ignoré), **ancrée au début du texte**. Une autre marque combinante (texte barré…) donne `unknown` (`unexpected_mark`) ; des points de suspension ou deux-points finaux empêchent toute phrase exacte. Le texte d'origine n'est jamais modifié.
   - texte entier « interdit(e)(s) », « interdiction », « interdiction totale » → `prohibited` (`explicit_prohibition`) ;
   - texte entier « pas de limitation sauf arrêté (municipal) spécifique » → `allowed` (`no_limitation_text`) ;
   - commence par interdit / interdiction + autre texte → `conditional` (`prohibition_with_conditions`) ;
   - commence par autorisé / autorisation / réduction / restriction / limitation → `conditional` (`conditions_in_text`) ;
   - texte absent ou vide → `unknown` (`text_missing`) ; tout autre texte → `unknown` (`unrecognised_text`).
5. Synthèse d'une sélection : un seul état → cet état ; un `unknown` parmi d'autres → `unknown` (`contains_unknown`) ; sinon `conditional` (`mixed`), qui signale une sélection hétérogène : il faut lire `items`. La synthèse ne vaut `allowed` que si tous les usages sélectionnés le sont, et le détail reste dans `items`.

**Le niveau de la zone n'entre jamais dans le classement.** En zone de crise (centre d'Auch, 17 décembre 2026), « Abreuvement des animaux » affiche « Pas de limitation sauf arrêté spécifique ».

Rule of #9: unknown, missing, incomplete, contradictory or failed data is never an authorisation. The zone severity never qualifies a use. Unknown water type, 409, incomplete use list, unlisted use, missing or unrecognised text all give `unknown`; a selection is `allowed` only when every selected use is; a mixed selection is `conditional` and its `items` must be read.

## Validité de l'arrêté et fraîcheur / Order validity and freshness (#55)

Le module pur `custom_components/hydrofrance/restrictions_state.py` ajoute ce que seule la collecte connaît. Les dates de l'arrêté sont comparées à la **date locale** de Home Assistant ; la date de fin est incluse.

| Validité | Quand | Effet sur l'état |
|---|---|---|
| `in_force` | début ≤ aujourd'hui et (fin explicitement nulle ou aujourd'hui ≤ fin) | aucun |
| `expired` | aujourd'hui > fin | `unknown` (`order_expired`), quel que soit le texte |
| `not_yet_valid` | début > aujourd'hui | `unknown` (`order_not_yet_valid`), quel que soit le texte |
| `dates_unknown` | arrêté absent, début illisible, ou fin illisible sans fin nulle explicite | `allowed` devient `unknown` (`order_dates_unknown`) ; `prohibited` et `conditional` restent |
| `no_order` | absence confirmée (`confirmed_none`) ou aucune zone lue | aucun |

Collecte :
- après une collecte en échec, un `allowed` gardé en mémoire devient `unknown` (`collection_failed`) ; `prohibited` et `conditional` restent affichés. Une erreur inattendue est un échec, tout comme une réponse où la source dit ne pas savoir (`unavailable`, disponibilité absente, statut inconnu) succédant à une réponse exploitable : elle n’efface pas la restriction connue ;
- sans collecte réussie depuis 24 h, tout devient `unknown` (`stale`) ;
- une collecte bloquée (domicile déplacé : `home_changed`, configuration invalide) donne `unknown`.

La règle est asymétrique : une donnée expirée, future, non datée, en échec ou périmée n'est jamais une autorisation, mais une restriction connue reste visible jusqu'à ce que la donnée soit périmée, avec sa validité affichée. Le niveau de zone suit la même règle (`none` exige une absence confirmée par une collecte réussie et récente) et ne qualifie jamais un usage.

L'âge de la dernière collecte se mesure en UTC ; elle est périmée à 24 h exactement. Le niveau `none` exige aussi une confirmation datée et sans zone, comme `allowed`.

Les états par usage des attributs (`items[].permission`) suivent la même règle que l'état de l'entité : tous inconnus si l'arrêté est expiré, futur ou si la donnée est périmée ; `allowed` inconnu si les dates sont illisibles ou si la dernière collecte a échoué. Les textes restent affichés. Une thématique sans clé (`invalid_theme`) est inconnue, même en cas d'absence confirmée.

Attributs : chaque usage garde son texte entier, ou l'omet entièrement (`text_omitted`) au-delà de 1 000 caractères ; au plus 30 usages et 8 Kio, le reste compté dans `items_omitted`. Le texte n'est jamais coupé ni réécrit.

Les thématiques se comparent par `theme_key` (deux graphies d'une même thématique, apostrophe droite ou courbe, sont une seule thématique). Un libellé sans clé ne correspond à rien, et un usage de la zone dont la thématique n'a pas de clé rend la sélection inconnue (`theme_missing`).

Order dates are compared with the local Home Assistant date, end date included. An expired or not-yet-valid order makes every state `unknown`; unreadable dates turn `allowed` into `unknown` but keep restrictions. After a failed collection, a cached `allowed` becomes `unknown`; after 24 h without success everything is `unknown` (`stale`). Texts are kept whole or omitted, never cut (30 uses, 8 KiB). Themes match by `theme_key`.

## Motifs ambigus / Ambiguous patterns

Relevés sur les réponses réelles du 17 décembre 2026 (Rennes, centre d'Auch, Saint-Denis de La Réunion) :
- « Pas de limitation sauf arrêté spécifique » : autorisé par l'arrêté sécheresse, mais un autre arrêté (municipal, spécifique) peut restreindre l'usage. Décision du mainteneur (17 décembre 2026) : `allowed`, avec cette réserve.
- « Interdiction totale. Voir arrêté préfectoral. », « Interdiction totale sauf impératif sanitaire » : interdiction de fait, classée `conditional` parce qu'un texte suit. Décision du mainteneur : on ne cherche pas à savoir si ce texte est une exception.
- « Interdiction / A titre privé à domicile » (lavage) et « interdit à partir d'eau potable » (golf) : une portée plutôt qu'une exception → `conditional`.
- Phrases qui ne commencent pas par un verbe de décision (« Le fonctionnement par éclusées… est interdit du 1er juin au 31 octobre… », « Voir arrêtés départementaux… », « L'éleveur est invité… ») → `unknown`. Le mot « interdit » n'est pas cherché au milieu d'une phrase.
- Les horaires ne sont pas analysés : leur forme varie (« de 8h à 20h », « entre 6 h et 20 h », « de 20h00 à 8h00 », « 2 fois par semaine »). Ils restent dans le texte.

Ambiguous live patterns: "no limitation unless a specific order" is allowed with that caveat; a total prohibition followed by any text is conditional; scope qualifiers are conditional; sentences that do not start with a decision verb are unknown; hours are never parsed.

## Limites / Limits

- Un arrêté futur ou expiré n'est pas jugé par `restrictions.py` : `restrictions_state.py` applique la règle ci-dessus (#55).
- Le type d'eau qui alimente le lieu est déclaré par l'utilisateur (#54). Le parcours ne propose que des thématiques : les noms de sous-usages (pelouse ou potager, piscine familiale ou plan d'eau) changent d'un arrêté à l'autre, et leur détail reste dans `items`.
- Une thématique suivie absente d'un arrêté ultérieur donne `unknown` (`use_not_listed`), jamais `allowed`.
- Aucune commande automatique n'est déduite de ces états (#9).
- Preuves : [VIGIEAU_EVIDENCE.md](api/VIGIEAU_EVIDENCE.md). Tests : `tests/test_restrictions.py` et `tests/test_restrictions_state.py`.
