# HydroFrance for Home Assistant

French public water data in Home Assistant: groundwater levels, rivers, drinking water quality, drought restrictions and flood vigilance. Everything comes from official open data ([Hub'Eau](https://hubeau.eaufrance.fr), [Vigicrues](https://www.vigicrues.gouv.fr), [VigiEau](https://vigieau.gouv.fr)); no account, no API key (except for the optional Météo-France rainfall), no cloud of ours.

*Les données publiques de l'eau en France dans Home Assistant : nappes, rivières, qualité de l'eau du robinet, restrictions sécheresse et vigilance crues. Voir [le résumé en français](#en-français).*

[![Open in HACS](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=nufnuf37&repository=ha-hydrofrance&category=integration)

| River station | Groundwater |
|---|---|
| ![River station: height, flow, 24 h and 7-day variations, diagnostics](docs/images/river.png) | ![Piezometer: water table depth and altitude, diagnostics](docs/images/groundwater.png) |

| Drought restrictions | Setup menu | Water use profile |
|---|---|---|
| <img src="docs/images/restrictions.png" alt="Restrictions per theme and water type" width="300"> | <img src="docs/images/setup_menu.png" alt="Setup menu: My home (recommended), Home Assistant home, coordinates, municipality, BSS code, drinking water, river, place" width="300"> | <img src="docs/images/setup_restrictions.png" alt="Water use profile: individual, business, community, farm; tap, surface or ground water" width="300"> |

*Screenshots from a French-language Home Assistant; station names are hidden.*

## What you get

| Source | Entities |
|---|---|
| Groundwater (ADES piezometers) | Water table depth and altitude (NGF), 24 h / 7 d / 30 d trends, long-term statistics for history graphs |
| Rivers (Hub'Eau hydrometry) | Water height and flow, 24 h and 7-day variations, seasonal discharge level (very low to very high for the time of year), gauge zero altitude |
| Drinking water (SISE-Eaux) | Official ARS conclusion of the latest sanitary checks, microbiological and physico-chemical compliance of your distribution network |
| Drought restrictions (VigiEau) | Whether watering, washing, filling a pool… is allowed, and the restriction level, for tap, surface and ground water |
| Rainfall (your rain gauge, or Météo-France with your own free key) | Totals over 24 h, 7, 30 and 90 days, with the share of the period actually covered |
| Flood vigilance (Vigicrues) | Official vigilance level (green to red) of followed river sections |

All setup is done in the UI (Settings › Devices & services › Add integration › HydroFrance). The first choice, *My home (recommended)*, sets up the usual modules around the Home Assistant home in one go: tick the modules, check one summary, and the same entries are created as with the detailed choices (pick a municipality, a station or a network), which stay available. Values are those published by the sources, rounded to their resolution, never estimated. Diagnostic entities (*Source unavailable*, *Stale data*, last collection) show when a source fails or stops updating.

## Installation

**HACS (recommended).** HACS › ⋮ › Custom repositories › add `https://github.com/nufnuf37/ha-hydrofrance` with category *Integration*, or use the button above. Install *HydroFrance*, then restart Home Assistant.

**Manual.** Copy `custom_components/hydrofrance` into your `config/custom_components/` folder and restart.

Requires Home Assistant 2026.10.3 or newer.

## Blueprints

Opt-in notification blueprints; nothing is sent unless you create an automation from them. They are written so that a transition from or to *unknown* or *unavailable* does not notify (covered by tests).

| Blueprint | Import |
|---|---|
| Flood vigilance change | [![Import](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2Fnufnuf37%2Fha-hydrofrance%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Fhydrofrance%2Fvigilance_crues.yaml) |
| Notify me for this place (several entities, thresholds for rivers and groundwater) | [![Import](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2Fnufnuf37%2Fha-hydrofrance%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Fhydrofrance%2Fme_prevenir_lieu.yaml) |
| Drought restriction change | [![Import](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2Fnufnuf37%2Fha-hydrofrance%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Fhydrofrance%2Frestrictions_usage.yaml) |

## Documentation

[Entity catalogue](docs/ENTITY_CATALOG.md) · [Configuration flow](docs/CONFIG_FLOW.md) · [Restrictions](docs/RESTRICTIONS.md) · [Flood vigilance](docs/VIGILANCE.md) · [Rainfall](docs/RAINFALL.md) · [Privacy](docs/PRIVACY.md) · [Changelog](CHANGELOG.md)

## Contributing and support

Issues and pull requests are welcome here; see [CONTRIBUTING.md](CONTRIBUTING.md). Security issues: [report privately](https://github.com/nufnuf37/ha-hydrofrance/security/advisories/new).

Licensed under [Apache 2.0](LICENSE). Not affiliated with OFB, BRGM, SCHAPI or the French ministries publishing these data.

The data keep their own licences: Licence Ouverte (Etalab) for Hub'Eau, SISE-Eaux, VigiEau and Vigicrues, ODbL for municipality names and centres. Entities show their source in the `attribution` attribute; details in [Data sources](docs/DATA_SOURCES.md).

## En français

HydroFrance affiche dans Home Assistant les données publiques de l'eau : profondeur des nappes et tendances, hauteur et débit des rivières, contrôles sanitaires de l'eau du robinet, restrictions sécheresse (arroser, laver, remplir une piscine…) et vigilance crues. Tout se règle depuis l'interface. Le premier choix, « Mon domicile (recommandé) », configure les modules habituels autour du domicile Home Assistant en un seul parcours : on coche les modules, on vérifie un récapitulatif, et les entrées créées sont les mêmes qu'avec les choix détaillés (commune, station ou réseau), toujours disponibles. Les valeurs sont celles des sources, jamais estimées ; des diagnostics signalent une source en panne ou des données qui ne se mettent plus à jour. Chaque entité issue d'une source publique indique son origine et sa licence (attribut `attribution`).

Installation par HACS (dépôt personnalisé `https://github.com/nufnuf37/ha-hydrofrance`, catégorie *Intégration*) ou par copie de `custom_components/hydrofrance`. Home Assistant 2026.10.3 minimum. Tickets et PR bienvenus ici, voir [CONTRIBUTING.md](CONTRIBUTING.md).
