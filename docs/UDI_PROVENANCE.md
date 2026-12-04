# Provenance des liens entre ressources

Le modèle conserve une source, une version facultative, la date de récupération, la méthode et les bornes de validité par preuve. Le début est inclus et la fin est exclue. Une borne absente reste inconnue, notamment lorsque l’export ne fournit qu’une date de début.

Une preuve peut affirmer un lien, le démentir ou ne rien établir. L’évaluation porte sur un lien à une date donnée. Elle conserve les preuves actives, signale les affirmations contradictoires et renvoie un état inconnu en l’absence de preuve applicable. Une assertion géographique conserve sa qualification. Le statut « supported » indique que les preuves applicables concordent, avec la méthode d’origine.

## English

Each record keeps its source, optional version, retrieval date, evidence kind and validity bounds. The start is inclusive and the end exclusive. Missing bounds remain unspecified. Conflicting active assertions retain both sources. Evidence keeps its original kind, including geographic indications or user declarations. A supported assessment means active assertions agree, and callers must still display their qualification.
