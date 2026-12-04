# Choisir les réseaux d’eau potable dans Home Assistant

Dans HydroFrance, ajouter une entrée et choisir **Configurer les réseaux d’eau potable**. Saisir le code INSEE et le millésime DIS, puis sélectionner explicitement les réseaux. Le formulaire indique les dates de début d’alimentation fournies par DIS. En cas d’indisponibilité de l’index, le mode manuel accepte des codes UDI à neuf chiffres et les identifie comme des déclarations utilisateur.

Utiliser **Reconfigurer** sur l’entrée UDI pour changer le millésime ou la sélection. Les identifiants des entités associent le code commune au code réseau ; réajouter un réseau retrouve la même identité. Une entrée UDI est indépendante des entrées piézométriques. Elle expose une entité descriptive par réseau, avec source, millésime et dates de début. La proximité géographique ne détermine pas les réseaux proposés.

## English

Add a HydroFrance entry and choose **Set up drinking water networks**. Enter an INSEE code and edition year, then explicitly select the networks to add. Manual nine-digit codes are stored as user declarations. **Reconfigure** updates the edition and selection. Entity identity uses both commune and network codes.
