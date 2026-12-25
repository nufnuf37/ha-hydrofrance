# Développement
Procédure de reprise et de recette : [HANDOVER.md](HANDOVER.md). Environnements de test HA et CI : [HA_TEST_ENVIRONMENT.md](HA_TEST_ENVIRONMENT.md).

## Vérifications initiales sans Home Assistant
Depuis la racine, Python 3.14, sans Home Assistant (contrôles hors ligne) :
```sh
python -m unittest discover -s tests -v
python -m compileall -q custom_components
```
Ces commandes ne prouvent pas la compatibilité runtime HA : les tests natifs HA, Ruff et mypy tournent en CI. Ne pas changer la licence existante sans accord.
