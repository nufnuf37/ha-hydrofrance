# Choisir les réseaux d’eau potable dans Home Assistant

Dans HydroFrance, ajouter une entrée et choisir **Configurer les réseaux d’eau potable**. Saisir le code INSEE et le millésime DIS, puis sélectionner explicitement les réseaux. Le formulaire indique les dates de début d’alimentation fournies par DIS. En cas d’indisponibilité de l’index, le mode manuel accepte des codes UDI à neuf chiffres et les identifie comme des déclarations utilisateur.

Utiliser **Reconfigurer** sur l’entrée UDI pour changer le millésime ou la sélection. Les identifiants des entités associent le code commune au code réseau ; réajouter un réseau retrouve la même identité. Une entrée UDI est indépendante des entrées piézométriques. Elle expose une entité descriptive par réseau, avec source, millésime et dates de début. La proximité géographique ne détermine pas les réseaux proposés.

## English

Add a HydroFrance entry and choose **Set up drinking water networks**. Enter an INSEE code and edition year, then explicitly select the networks to add. Manual nine-digit codes are stored as user declarations. **Reconfigure** updates the edition and selection. Entity identity uses both commune and network codes.


## Consulter les installations amont

Ouvrir **Configurer** sur l’entrée UDI, choisir un réseau configuré et renseigner la date du prélèvement. Le résultat affiche le code de l’installation amont, la contribution déclarée en pourcentage lorsqu’elle est renseignée, la date et la source DIS. Un résultat vide est indiqué séparément d’une réponse incomplète ou indisponible. La consultation se termine sans modifier la configuration.

**English.** Open **Configure** on a UDI entry, choose a configured network, and enter a sampling date. The result shows upstream installation codes, reported sample contributions, the date and source. Empty results and retrieval errors have separate messages. No options are saved.


## Découvrir et choisir les ressources

Pendant la configuration ou la reconfiguration UDI, cocher **Choisir les ressources à décrire**. Après la sélection des UDI, choisir le contexte. Aquifère local, puits personnel et cours d’eau acceptent une liste de codes publics ou d’alias anonymes et sont enregistrés comme déclarations utilisateur. Le contexte réseau consulte le prélèvement DIS pour une UDI sélectionnée et une date. Sélectionner explicitement les branches proposées ou conserver l’état inconnu. Une erreur de collecte permet de réessayer. Sans changement demandé, la reconfiguration conserve le choix tant que l’UDI concernée reste configurée.

La sélection décrit un seul contexte à la fois et accepte plusieurs ressources dans ce contexte. La recherche piézométrique locale reste accessible par son propre parcours. Aucune station n’est recommandée pour un réseau à partir de la proximité. Pour Paris Centre, le 27 janvier 2026, DIS identifie Montsouris et la documentation étaye la branche Voulzie–calcaires de Champigny. Les captages actifs et les parts des aquifères restent inconnus. Pour Lesges, le rattachement daté de l’installation de traitement aux ouvrages BNPE actifs reste à établir. Voir [les preuves SISE-Eaux](SISE_UPSTREAM.md).

**English.** Enable **Choose resources to describe** during UDI setup or reconfiguration. Select one context and explicitly choose the resources to keep. Local aquifers, personal wells and watercourses accept public codes or anonymous aliases as user declarations. Network lookup uses a selected UDI and a DIS sampling date. Empty evidence keeps the resource unknown, and failed requests can be retried. The 27 January 2026 Paris Centre sample identifies Montsouris. The Voulzie–Champigny limestone branch is documented, while active abstractions and aquifer proportions remain unknown. Lesges still lacks a dated treatment-to-active-abstraction link. No station is recommended based on proximity.
