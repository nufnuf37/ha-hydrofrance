"""Origin and licence of the public data, for attributions and diagnostics.

Conditions checked against the official pages on 2026-12-27, see
docs/DATA_SOURCES.md. Attributions are shown as is: Home Assistant does not
translate them.
"""
from collections.abc import Iterable

_HUBEAU_TERMS = "https://hubeau.eaufrance.fr/page/conditions-generales"
DIS_PAGE_URL = (
    "https://www.data.gouv.fr/datasets/"
    "resultats-du-controle-sanitaire-de-leau-distribuee-commune-par-commune"
)

PIEZOMETRY_ATTRIBUTION = "Hub’Eau – ADES (BRGM), Licence Ouverte Etalab"
DIS_ATTRIBUTION = "Ministère chargé de la santé – SISE-Eaux (DIS), Licence Ouverte 2.0"
# The two cited documents are not open data: they are credited without a licence.
DOCUMENTED_RESOURCE_ATTRIBUTION = f"Eau de Paris et BRGM (documents cités) ; {DIS_ATTRIBUTION}"
AQUIFER_ATTRIBUTION = "Codes aquifères : BDLISA (BRGM, OFB) via Hub’Eau – ADES, Licence Ouverte Etalab"
METEOFRANCE_ATTRIBUTION = "Météo-France – Données climatologiques, Licence Ouverte 2.0"

_SOURCES = {
    "piezometry": ("Hub’Eau Piézométrie – ADES (BRGM)", "Licence Ouverte Etalab", _HUBEAU_TERMS),
    "hydrometry": (
        "Hub’Eau Hydrométrie – Service central Vigicrues (PHyC)", "Licence Ouverte Etalab", _HUBEAU_TERMS,
    ),
    "dis": ("Ministère chargé de la santé – SISE-Eaux (DIS)", "Licence Ouverte 2.0", DIS_PAGE_URL),
    "bdlisa": (
        "BDLISA – BRGM, OFB", "Licence Ouverte 2.0",
        "https://www.data.gouv.fr/datasets/entites-hydrogeologiques-metropole-1",
    ),
    "communes": (
        "API Géo – Contours administratifs", "ODbL 1.0",
        "https://www.data.gouv.fr/datasets/contours-administratifs",
    ),
    "restrictions": (
        "VigiEau – Ministère de la Transition écologique", "Licence Ouverte 2.0",
        "https://www.data.gouv.fr/datasets/donnee-secheresse-vigieau",
    ),
    "vigilance": (
        "Vigicrues – Service central Vigicrues", "Licence Ouverte 2.0", "https://www.vigicrues.gouv.fr/",
    ),
    "rainfall": (
        "Météo-France – Données climatologiques", "Licence Ouverte 2.0", "https://portail-api.meteofrance.fr/",
    ),
}


def data_sources(keys: Iterable[str]) -> list[dict[str, str]]:
    """Describe the sources of an entry; constants only, nothing from the entry."""
    return [
        dict(zip(("source", "licence", "url"), _SOURCES[key], strict=True)) for key in keys
    ]
