# Développement privé
Le squelette 0.0.1 ne contient pas encore de ConfigFlow, d'entités ni de collecte. Ne pas installer en production. La version minimale HA et les dépendances de test HA restent à qualifier. Le fichier hacs.json est préparatoire, pas une certification HACS.

## Vérifications initiales sans Home Assistant
Depuis la racine, Python 3.12+ pour les outils de contrôle statique uniquement :
```sh
python -m unittest discover -s tests -v
python -m compileall -q custom_components
```
Ces commandes ne prouvent pas la compatibilité runtime HA. L'environnement HA, Ruff/mypy et la matrice pytest seront ajoutés après validation #17 #93. Ne pas changer la licence existante sans accord.
