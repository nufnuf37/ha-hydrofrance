# Contribuer à HydroFrance / Contributing to HydroFrance

## Français

Lire [AGENTS.md](AGENTS.md) et les [consignes de reprise](docs/HANDOVER.md). Partir de `main`, créer une branche dédiée et référencer l’issue dans la PR. Donner aux commits un sujet court qui décrit le changement. Dans la PR, indiquer le résultat attendu, les tests exécutés et les limites encore ouvertes.

Exécuter les [contrôles de développement](docs/HA_TEST_ENVIRONMENT.md) adaptés aux fichiers modifiés. Pour les sources, joindre une preuve datée issue d’une station ou d’une commune publique. Pour une recette Home Assistant, préciser l’instance de test, la version, le commit et les identifiants vérifiés. Garder hors du dépôt les coordonnées du domicile, les secrets et les diagnostics bruts. Voir la [politique de confidentialité](docs/PRIVACY.md).

Fermer une issue après fusion et vérification de ses critères. Rattacher la preuve à l’issue. Le dépôt utilise la [licence Apache 2.0](LICENSE). La publication, les releases et tout déploiement en production nécessitent l’accord du mainteneur.

### Où se passe le développement

Le dépôt public [GitHub](https://github.com/nufnuf37/ha-hydrofrance) est un miroir poussé automatiquement depuis le Gitea du mainteneur, où tournent la CI et le suivi de travail. Ouvrez tickets et PR sur GitHub. Une PR acceptée y est reprise sur Gitea, testée puis fusionnée ; elle revient sur GitHub par le miroir et la PR GitHub est alors fermée avec un lien vers le commit. Ne fusionnez rien directement sur GitHub : la synchronisation suivante l'effacerait.

## English

Read [AGENTS.md](AGENTS.md) and the [handover](docs/HANDOVER.md). Start from `main`, use a dedicated branch and reference the issue in the pull request. Use short commit subjects that describe each change. State the expected outcome, completed checks and remaining limitations in the pull request.

Run the relevant [development checks](docs/HA_TEST_ENVIRONMENT.md). For source contracts, include dated evidence using a public station or municipality. For Home Assistant acceptance tests, record the test instance, version, commit and identifiers checked. Keep home coordinates, secrets and raw diagnostics out of the repository. See the [privacy policy](docs/PRIVACY.md).

Close an issue after merging and verifying its acceptance criteria. Link the evidence in the issue. The repository uses the [Apache 2.0 license](LICENSE). Publication, releases and production deployments require maintainer approval.

### Where development happens

The public [GitHub repository](https://github.com/nufnuf37/ha-hydrofrance) is a push mirror of the maintainer's Gitea, which runs CI and the working backlog. Open issues and pull requests on GitHub. An accepted pull request is replayed on Gitea, tested and merged; it comes back to GitHub through the mirror and the GitHub pull request is then closed with a link to the commit. Never merge directly on GitHub: the next sync would overwrite it.
