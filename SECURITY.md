# Signalement de sécurité / Security reporting

Signaler en privé par [GitHub](https://github.com/nufnuf37/ha-hydrofrance/security/advisories/new) (« Report a vulnerability »), jamais dans un ticket public. Indiquer le commit, la version Home Assistant, le comportement observé et des étapes de reproduction avec des données synthétiques ou publiques. Expurger les secrets, coordonnées privées, URL internes et diagnostics bruts. Attendre la réponse du mainteneur avant toute diffusion. Voir la [politique de confidentialité](docs/PRIVACY.md).

Report privately through [GitHub](https://github.com/nufnuf37/ha-hydrofrance/security/advisories/new) (“Report a vulnerability”), never in a public issue. Include the commit, Home Assistant version, observed behaviour and reproduction steps using synthetic or public data. Remove secrets, private coordinates, internal URLs and raw diagnostics. Wait for the maintainer’s response before sharing the report. See the [privacy policy](docs/PRIVACY.md).

## Mesures en place et risques résiduels / Measures and residual risks

Mesures en place :
- HTTPS seulement, liste fermée d’hôtes par client, pas de redirection suivie ; réponses JSON de taille bornée ([hôtes contactés](docs/PRIVACY.md#hôtes-contactés-filtrage-sortant)).
- Les liens amont montrés dans HA (arrêtés VigiEau) passent par `approved_link` : https, hôte autorisé, longueur bornée (`tests/test_upstream_links.py`) ; règle à suivre pour #59 et #60.
- Le texte amont repris dans une erreur est nettoyé et tronqué (`bounded_text`, `ApiResponseError`, `tests/test_upstream_errors.py`).
- Collecte DIS sérialisée par un verrou global, un réseau à la fois : le pic reste proche de celui d’un seul réseau (environ +40 Mo), contre +94 Mo pour 3 réseaux en parallèle ([mesure](docs/SISE_UPSTREAM.md)).
- Actions épinglées par SHA (mises à jour manuelles, plus de Dependabot depuis le passage sur Gitea) ; jetons du checkout non conservés. Runner Gitea dédié (`ha-dev`), enregistré pour ce seul dépôt : label `hydrofrance` (jobs en conteneur, sans socket Docker) et `ha-dev` (hôte : hassfest et déploiement DEV). Aucun job sur `ubuntu-latest`, servi aussi par le runner global du homelab (test `test_jobs_only_target_the_dedicated_runner`).

Risques résiduels :
- L’image `hassfest` n’est pas figée par empreinte.
- Miroir GitHub public sans CI : la validation HACS officielle se lance à la main à chaque publication (contrôle local en CI) ; la protection de branche est sur Gitea seulement, le miroir devant pouvoir écraser GitHub (#93).
- Mémoire DIS mesurée sur un poste DEV, pas sur Raspberry Pi ni HA Green ; le démarrage de plusieurs entrées DIS est sérialisé, donc plus lent.
- Les causes chaînées d’une erreur restent citées par `repr()` et peuvent contenir du texte amont non nettoyé.
- Pas encore de recherche de secrets (gitleaks) en CI ; règles `ruff S` prévues à #202 ; analyse complète avant la v1.0.0 (#204).

In short: HTTPS with per-client host allowlists, bounded responses, vetted upstream links, sanitised upstream error text, serialised DIS collection and pinned CI actions. Residual risks: unpinned hassfest image, official HACS check run by hand on the public mirror, memory measured on a DEV host only, no secret scanning in CI yet.
