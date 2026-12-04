# Recherche des réseaux dans l’index public DIS

Ce client interroge la ressource COM_UDI de data.gouv.fr avec un code INSEE et un millésime explicites. Il conserve les codes en chaînes, ainsi que la date de début d’alimentation si elle est renseignée. L’absence de lien dans un millésime ne suffit pas à dater une fin d’alimentation. La découverte retourne les candidats, sans sélection automatique.

Les requêtes reconstruisent les paramètres de page sur la même URL. Le client contrôle le total, les identifiants de lignes et la continuité, avec un maximum de dix pages. Une réponse incomplète provoque une erreur. Les identifiants de lignes propres à l’API servent uniquement à détecter les répétitions pendant une recherche.

Vérifié en lecture réelle le 5 décembre 2026 : Paris, quatre réseaux sur quatre pages ; L’Abergement-Clémenciat, un réseau ; Lesges, deux codes distincts entre 2025 et 2026 ; 00000, réponse vide. Les [réponses publiques](../tests/fixtures/udi_tabular.json) sont issues de la [ressource officielle COM_UDI](https://www.data.gouv.fr/datasets/agregation-des-resultats-du-controle-sanitaire-de-leau-distribuee) sous Licence Ouverte 2.0. Ce contrat concerne l’API tabulaire, dont le service est en bêta. Le contrat JSON Hub’Eau reste suivi au #30. Le client de cette PR n’est pas encore raccordé au formulaire Home Assistant.

## English

The DIS lookup takes an explicit INSEE municipality code and edition year and returns every candidate record. Codes remain strings and source start dates are preserved. Requests are bounded and incomplete results fail. The fixture contains captures from the official data.gouv.fr Tabular API.
