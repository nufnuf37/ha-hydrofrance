# Choisir les réseaux d’eau potable dans Home Assistant

Dans HydroFrance, ajouter une entrée et choisir **Configurer les réseaux d’eau potable**. Saisir le code INSEE et l’**année des contrôles sanitaires** (le millésime du fichier DIS), puis sélectionner explicitement les réseaux. Le formulaire indique les dates de début d’alimentation fournies par DIS. En cas d’indisponibilité de l’index, le mode manuel accepte des codes de réseau d’eau potable (codes UDI) à neuf chiffres et les identifie comme des déclarations utilisateur.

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

### Confirmer un aquifère BDLISA

Pour un aquifère local ou un puits personnel, chaque identifiant BSS moderne déclaré (`BSS` suivi de sept caractères, par exemple `BSS001HMAP`) est recherché à l’identique dans le référentiel des stations Hub’Eau Piézométrie. Les codes BDLISA de la fiche trouvée sont des **candidats** et ne sont jamais enregistrés d’office. Une étape de confirmation les affiche sans présélection, même s’il n’y en a qu’un. Elle signale un **cas ambigu** quand plusieurs fiches ou plusieurs codes sont proposés. Seuls les codes cochés sont enregistrés, avec le statut `user_confirmed`, la fiche source et la date de vérification. Si rien n’est coché ou si aucune fiche n’existe, l’aquifère reste inconnu. Si Hub’Eau ne répond pas ou renvoie une réponse non conforme pour un identifiant, la déclaration n’est pas bloquée et aucun candidat n’est déduit pour cet identifiant ; les autres restent proposés. En reconfiguration, une confirmation antérieure n’est alors conservée que pour cet identifiant et dans le même contexte. Les cours d’eau et les alias ne déclenchent aucune recherche ; la saisie refuse le `/` des identifiants BSS anciens. Le parcours réseau, dont Lesges, n’est pas concerné : la ressource de Lesges reste inconnue.

**English.** For a local aquifer or personal well, each declared modern BSS identifier is looked up exactly in the Hub’Eau Piezometry station reference. BDLISA codes from the matching record are candidates only. A confirmation step lists them with nothing preselected, even for a single candidate, and flags ambiguous cases (several records or codes). Only ticked codes are stored, as `user_confirmed`, with the source record and check date. Nothing ticked or no record keeps the aquifer unknown. When Hub’Eau fails for an identifier, the declaration is not blocked and no candidate is inferred for it, while other identifiers are still offered; a reconfiguration keeps an earlier confirmation only for that identifier and the same context. Watercourses and aliases trigger no lookup; input rejects the `/` of legacy BSS codes. The network path, including Lesges, is unchanged.


## Appareils, provenance et tableau de bord

Une branche documentée apparaît sous l’appareil de l’UDI, en plus du capteur réseau existant. Les déclarations sont des appareils descriptifs indépendants, avec un capteur par identifiant. Les identifiants des entités dépendent de la commune, du contexte ou de l’UDI et du code de ressource. La date n’entre pas dans l’identifiant. Une sélection explicitement inconnue affiche un état inconnu. Les anciennes entrées UDI restent lisibles avant d’avoir configuré les ressources.

Le capteur du réseau conserve son code et son historique. Le capteur de ressource distingue la date du prélèvement DIS, la provenance documentaire et la confiance de l’attribution. Les sources et limites ne couvrent que la branche documentée. Une déclaration utilisateur reste de confiance inconnue. Pour un aquifère local ou un puits personnel, le capteur ajoute `aquifer_status` (`user_confirmed` ou `unknown`) et, après confirmation, `aquifer_codes` et `aquifer_source_station`. Les diagnostics donnent le contexte, le statut, le nombre de ressources, la date DIS, le nombre et les codes BDLISA confirmés (sauf un code identique à un alias déclaré), sans reproduire les alias, les identifiants de fiche ni les réponses sources. Aucune coordonnée n’est stockée ni exposée.

**English.** Documented branches appear on the existing UDI device. Declared identifiers have their own descriptive devices. Entity identity uses the municipality, scope and resource identifier, independently of date. Explicit unknown selections appear as unknown. The UDI sensor keeps its identity and history. Resource entities distinguish the DIS sample date, documentary sources and confidence. Local aquifer and personal well sensors add `aquifer_status`, and after confirmation `aquifer_codes` and `aquifer_source_station`. Diagnostics list confirmed BDLISA codes but omit user aliases, record identifiers, source payloads and coordinates.

Exemple de carte Lovelace / Lovelace card example. Remplacer les deux identifiants par ceux du registre d’entités / Replace both IDs with the IDs shown in the entity registry.

```yaml
type: entities
title: Paris Centre
entities:
  - sensor.centre_reseau_deau_potable
  - sensor.centre_ressource_en_eau
  - type: attribute
    entity: sensor.centre_ressource_en_eau
    attribute: dis_sample_date
    name: Prélèvement DIS
  - type: attribute
    entity: sensor.centre_ressource_en_eau
    attribute: confidence
    name: Confiance
  - type: attribute
    entity: sensor.centre_ressource_en_eau
    attribute: source
    name: Source
```
