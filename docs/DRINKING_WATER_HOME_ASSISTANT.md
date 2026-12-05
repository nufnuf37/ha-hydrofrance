# Analyses de l’eau potable / Drinking water analyses

Dans les options d’une entrée UDI, choisissez **Analyses de l’eau potable**, puis des groupes ou des codes SISE-Eaux séparés par des virgules. Pour désactiver la collecte, videz les deux sélections. La fréquence par défaut est de 24 heures et le seuil d’ancienneté de 90 jours. Un seuil propre à un paramètre s’écrit, par exemple, `NO3=60, PFOS=180`. Les capteurs conservent leurs identifiants si les mêmes paramètres sont réactivés.

Le rapport ARS et les deux codes de conformité sont issus du prélèvement publié. Les capteurs de paramètres affichent le dernier résultat du réseau, sa date et son unité source. Un résultat censuré garde son texte et sa borne. Un paramètre absent reste inconnu. Le calcul descriptif couvre les résultats publiés dans une fenêtre glissante de 365 jours. Il affiche la période effectivement observée et l’effectif quantifié. Il exclut les prélèvements dont les mesures divergent et convertit uniquement mg/L et µg/L lorsque les deux unités coexistent.

Les contrôles concernent l’eau distribuée sur le réseau et peuvent inclure des prélèvements en amont. L’état d’un robinet particulier dépend aussi de l’installation intérieure. Il n’existe pas de score local de potabilité.

**English.** Open a UDI entry’s options and choose **Drinking water analyses**. Select groups or enter comma-separated SISE-Eaux parameter codes. Clear both selections to disable collection. Sensors report the published sample date, source result and units. Censored values keep their original text and bound. Official ARS conclusions and compliance codes are shown separately. The descriptive mean uses distinct quantified samples in the rolling 365-day window and displays the actual observed dates and count.

Dans Lovelace, ajoutez une carte **Entités** et sélectionnez les capteurs de l’UDI. Pour une notification, déclenchez une automation sur la modification de l’attribut `sample_reference` du capteur **Conclusion officielle ARS**, filtrez les états inconnus ou indisponibles et reproduisez le texte de l’attribut `conclusion`. La notification signale une publication officielle et conserve sa date. / In Lovelace, add an **Entities** card and choose the UDI sensors. An optional automation can notify when the official conclusion sensor’s `sample_reference` changes to a known value. Include the published `conclusion` and `sample_date`.

Remplacez l’identifiant d’entité par celui de votre capteur. / Replace the entity ID with your own.

```yaml
alias: Nouveau prélèvement publié par l’ARS
triggers:
  - trigger: state
    entity_id: sensor.centre_conclusion_officielle_ars
    attribute: sample_reference
conditions:
  - condition: template
    value_template: >-
      {{ trigger.from_state is not none and trigger.to_state is not none
         and trigger.from_state.attributes.get('sample_reference')
         and trigger.to_state.attributes.get('sample_reference')
         and trigger.to_state.attributes.get('conclusion')
         and trigger.to_state.state not in ['unknown', 'unavailable'] }}
actions:
  - action: persistent_notification.create
    data:
      title: Conclusion officielle ARS
      message: >-
        Prélèvement du {{ trigger.to_state.attributes.sample_date }}.
        {{ trigger.to_state.attributes.conclusion }}
mode: single
```

## Recette / Acceptance

Le 5 décembre 2026, dans un conteneur isolé HA 2026.10.4, le coordinateur a interrogé les archives ministérielles avec une vraie session aiohttp et a produit six capteurs de recette Paris Centre. Le PFOS était censuré à `<0,001` le 25 juin, le calcium était publié à `106 mg/L` le 30 juin et la conclusion et les deux codes ARS provenaient du prélèvement du 30 juin. La matrice native couvre la création des entités et leur indisponibilité puis leur rétablissement sur incidents simulés.
