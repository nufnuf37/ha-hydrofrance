# Signalement de sécurité / Security reporting

Contacter le mainteneur par un canal privé déjà établi. Indiquer le commit, la version Home Assistant, le comportement observé et des étapes de reproduction avec des données synthétiques ou publiques. Expurger les secrets, coordonnées privées, URL internes et diagnostics bruts. Attendre la réponse du mainteneur avant toute diffusion. Voir la [politique de confidentialité](docs/PRIVACY.md).

Use an established private channel to contact the maintainer. Include the commit, Home Assistant version, observed behaviour and reproduction steps using synthetic or public data. Remove secrets, private coordinates, internal URLs and raw diagnostics. Wait for the maintainer’s response before sharing the report. See the [privacy policy](docs/PRIVACY.md).

## Mesures en place et risques résiduels / Measures and residual risks

Mesures en place :
- HTTPS seulement et liste fermée d’hôtes par client ; réponses JSON de taille bornée ([hôtes contactés](docs/PRIVACY.md#hôtes-contactés-filtrage-sortant)).
- Tout lien venu d’un service amont et montré dans HA passe par `approved_link` (https, hôte autorisé, longueur bornée) ; règle à suivre pour #59 et #60.
- Le texte amont repris dans une erreur est nettoyé et tronqué (`bounded_text`, `ApiResponseError`).
- Collecte DIS sérialisée par un verrou global, un réseau à la fois : environ +40 Mo par réseau au lieu de +94 Mo pour 3 réseaux en parallèle ([mesure](docs/SISE_UPSTREAM.md)).
- Actions GitHub épinglées par SHA et suivies par Dependabot ; jetons du checkout non conservés.

Risques résiduels :
- L’image `hassfest` n’est pas figée par empreinte.
- Dépôt privé : validation HACS officielle impossible (contrôle local à la place) et pas de protection de branche (#93).
- Mémoire DIS mesurée sur un poste DEV, pas sur Raspberry Pi ni HA Green ; le démarrage de plusieurs entrées DIS est sérialisé, donc plus lent.
- Les causes chaînées d’une erreur restent citées par `repr()`.
- Pas encore de recherche de secrets (gitleaks) en CI ; règles `ruff S` prévues à #202 ; analyse complète avant la v1.0.0 (#204).

In short: HTTPS with per-client host allowlists, bounded responses, vetted upstream links, sanitised upstream error text, serialised DIS collection and pinned CI actions. Residual risks: unpinned hassfest image, no official HACS check or branch protection while private, memory measured on a DEV host only, no secret scanning in CI yet.
