"""Offline tests of the water-use profile (#54).

Real responses: tests/fixtures/vigieau (17 December 2026, public communes or
the public API Géo centre of Auch only). ``themes_catalogue_20261217.json``
aggregates every zone under order in France at 10:14 UTC that day, without any
geographic data. Cases built here are marked "synthetic".
"""
import json
import unittest
from datetime import UTC, datetime
from pathlib import Path

from custom_components.hydrofrance.api.vigieau import (
    PROFILES,
    WATER_TYPES,
    RestrictionLookup,
    RestrictionStatus,
    WaterTypeRestriction,
    evaluate,
)
from custom_components.hydrofrance.restrictions_profile import (
    CATALOGUE_OBSERVED_ON,
    THEME_CATALOGUE,
    LookupOutcome,
    OfferedTheme,
    PointSource,
    home_fingerprint,
    in_force_themes,
    lookup_outcome,
    offered_themes,
    restrictions_data,
    selected_offered,
    theme_key,
    type_statuses,
    validate_profile,
    validate_water_types,
)

FIXTURES = Path(__file__).parent / "fixtures" / "vigieau"
NOW = datetime(2026, 12, 17, 9, 40, tzinfo=UTC)


def lookup(name, profile="particulier"):
    data = json.loads((FIXTURES / name).read_text(encoding="utf-8"))
    assert data["status"] == 200
    payload = data["response"]
    return RestrictionLookup(profile, NOW, tuple(evaluate(payload, kind, NOW) for kind in WATER_TYPES))


def restricted_lookup(themes):
    """synthetic: one restricted AEP zone whose uses carry the given themes."""
    payload = {
        "zones": [{
            "id": 1, "type": "AEP", "niveauGravite": "alerte", "nom": "Zone",
            "usages": [{"nom": f"Usage {i}", "thematique": theme, "concerneParticulier": True}
                       for i, theme in enumerate(themes)],
        }],
        "availability": {kind: {"status": "available" if kind == "AEP" else "unavailable",
                                "asOf": "2026-12-17T09:00:00Z", "sourceRevision": "1"}
                         for kind in WATER_TYPES},
    }
    return RestrictionLookup("particulier", NOW, tuple(evaluate(payload, kind, NOW) for kind in WATER_TYPES))


def synthetic_lookup(reasons):
    """synthetic: one unknown result per water type with the given reason."""
    return RestrictionLookup("particulier", NOW, tuple(
        WaterTypeRestriction(kind, RestrictionStatus.UNKNOWN, reasons[kind]) for kind in WATER_TYPES))


class CatalogueTest(unittest.TestCase):
    def test_catalogue_matches_the_dated_live_survey(self):
        survey = json.loads((FIXTURES / "themes_catalogue_20261217.json").read_text(encoding="utf-8"))
        self.assertEqual(set(THEME_CATALOGUE), set(survey["themes"]))
        self.assertEqual(len(THEME_CATALOGUE), len(set(THEME_CATALOGUE)))
        self.assertEqual(survey["uses_without_theme"], 0)
        self.assertTrue(survey["_source"]["retrieved_from"].startswith(CATALOGUE_OBSERVED_ON.isoformat()))
        self.assertTrue(all(status == 200 for status in survey["http_status"].values()))
        # Every theme concerned every profile: no profile filter is needed.
        for theme, counts in survey["themes"].items():
            self.assertEqual(set(counts["profiles"]), set(PROFILES), theme)
            self.assertEqual(set(counts["water_types"]), set(WATER_TYPES), theme)

    def test_survey_holds_no_geography(self):
        survey = json.loads((FIXTURES / "themes_catalogue_20261217.json").read_text(encoding="utf-8"))
        self.assertEqual(set(survey), {"_source", "http_status", "zones", "uses", "uses_without_theme", "themes"})
        self.assertEqual(set(survey["_source"]), {"method", "host", "retrieved_from", "retrieved_to", "note"})
        for counts in survey["themes"].values():
            self.assertEqual(set(counts), {"uses", "departments", "water_types", "profiles"})
            self.assertIsInstance(counts["departments"], int)

    def test_theme_keys_are_stable_and_unique(self):
        keys = {theme_key(theme) for theme in THEME_CATALOGUE}
        self.assertEqual(len(keys), len(THEME_CATALOGUE))
        self.assertEqual(theme_key("Installations de production d'électricité"),
                         "installations_de_production_d_electricite")
        self.assertEqual(theme_key("Sécurité incendie"), "securite_incendie")
        self.assertEqual(theme_key("ICPE"), "icpe")
        # synthetic: joiner, curly apostrophe and spacing do not change the key.
        self.assertEqual(theme_key("‍Travaux et activités en cours d’eau "),
                         theme_key("Travaux et activités en cours d'eau"))
        for invalid in ("", "   ", "‍", "€€", None, 3, "x" * 201):
            with self.assertRaises(ValueError, msg=repr(invalid)):
                theme_key(invalid)


class ValidationTest(unittest.TestCase):
    def test_profiles(self):
        for profile in ("particulier", "entreprise", "collectivite", "exploitation"):
            self.assertEqual(validate_profile(profile), profile)
        # The live API silently empties the uses of an unknown profile.
        for invalid in ("foo", "Particulier", "", None, 1):
            with self.assertRaises(ValueError):
                validate_profile(invalid)

    def test_water_types(self):
        self.assertEqual(validate_water_types(["SOU", "AEP"]), ["AEP", "SOU"])
        self.assertEqual(validate_water_types(("SUP", "SUP")), ["SUP"])
        for invalid in ([], ["XXX"], ["AEP", "aep"], "AEP", None):
            with self.assertRaises(ValueError, msg=repr(invalid)):
                validate_water_types(invalid)


class LookupTest(unittest.TestCase):
    def test_confirmed_none_offers_the_catalogue_only(self):
        tours = lookup("zones_v2_tours_confirmed_none.json")
        self.assertEqual(lookup_outcome(tours, ["AEP"]), LookupOutcome.USABLE)
        self.assertEqual(in_force_themes(tours, list(WATER_TYPES)), frozenset())
        offered = offered_themes(tours, ["AEP"])
        self.assertEqual({item.theme for item in offered}, set(THEME_CATALOGUE))
        self.assertFalse(any(item.in_force for item in offered))

    def test_themes_in_force_are_marked(self):
        rennes = lookup("zones_v2_rennes_particulier_full.json")
        self.assertEqual(in_force_themes(rennes, ["AEP"]), {"Arroser", "Nettoyer", "Remplir ou vidanger"})
        self.assertEqual(in_force_themes(rennes, ["SUP"]),
                         {"Arroser", "Nettoyer", "Remplir ou vidanger", "Ouvrages hydrauliques"})
        offered = {item.theme: item.in_force for item in offered_themes(rennes, ["AEP"])}
        self.assertTrue(offered["Arroser"])
        self.assertFalse(offered["Irriguer"])
        self.assertFalse(offered["Ouvrages hydrauliques"])

    def test_sources_differ_by_water_type(self):
        auch = lookup("zones_v2_auch_centre_point_full.json")
        self.assertEqual(lookup_outcome(auch, ["AEP", "SUP"]), LookupOutcome.USABLE)
        # SOU is "unavailable" at the centre of Auch: alone, it is not covered.
        self.assertEqual(lookup_outcome(auch, ["SOU"]), LookupOutcome.UNSUPPORTED)
        self.assertEqual(lookup_outcome(auch, ["SOU", "AEP"]), LookupOutcome.USABLE)
        self.assertIn("Travaux et activités en cours d'eau", in_force_themes(auch, ["SUP"]))
        self.assertNotIn("Travaux et activités en cours d'eau", in_force_themes(auch, ["AEP"]))
        self.assertEqual(in_force_themes(auch, ["SOU"]), frozenset())

    def test_overseas_themes_are_in_the_catalogue(self):
        reunion = lookup("zones_v2_saint_denis_reunion_full.json")
        self.assertLessEqual(in_force_themes(reunion, list(WATER_TYPES)), set(THEME_CATALOGUE))

    def test_unknown_commune_is_unsupported(self):
        unknown = lookup("zones_v2_unknown_commune.json")
        self.assertEqual(lookup_outcome(unknown, list(WATER_TYPES)), LookupOutcome.UNSUPPORTED)

    def test_ambiguous_location_needs_a_point(self):
        ambiguous = synthetic_lookup(dict.fromkeys(WATER_TYPES, "ambiguous_location"))
        self.assertEqual(lookup_outcome(ambiguous, ["AEP"]), LookupOutcome.AMBIGUOUS)
        self.assertEqual(in_force_themes(ambiguous, ["AEP"]), frozenset())

    def test_other_unknown_states_stay_usable_but_offer_nothing_in_force(self):
        # synthetic: "unknown" is kept for collection time, never an authorisation.
        degraded = synthetic_lookup({"AEP": "multiple_zones", "SUP": "unavailable", "SOU": "unavailable"})
        self.assertEqual(lookup_outcome(degraded, ["AEP", "SUP"]), LookupOutcome.USABLE)
        self.assertEqual(in_force_themes(degraded, ["AEP"]), frozenset())

    def test_selected_theme_is_kept_even_outside_catalogue(self):
        # synthetic: a theme that disappeared from every order stays offered.
        offered = offered_themes(None, ["AEP"], ("Ancienne thématique",))
        self.assertIn(OfferedTheme("Ancienne thématique", False), offered)
        self.assertEqual(len(offered), len(THEME_CATALOGUE) + 1)


class KeyCollisionTest(unittest.TestCase):
    def test_one_label_per_key_preferring_the_order_in_force(self):
        curly = "Travaux et activités en cours d’eau"
        lookup = restricted_lookup([curly, "Arroser"])
        offered = offered_themes(lookup, ["AEP"], ("Travaux et activités en cours d'eau",))
        labels = [item.theme for item in offered]
        self.assertIn(curly, labels)
        self.assertNotIn("Travaux et activités en cours d'eau", labels)
        self.assertEqual(len(labels), len({theme_key(label) for label in labels}))
        self.assertEqual(len(labels), len(THEME_CATALOGUE))
        # A stored label prefills the offered variant with the same key.
        self.assertEqual(selected_offered(offered, ("Travaux et activités en cours d'eau", "Arroser")),
                         ["Arroser", curly])

    def test_two_labels_with_one_key_are_refused(self):
        with self.assertRaises(ValueError):
            restrictions_data("particulier", ["AEP"], [
                "Travaux et activités en cours d'eau", "Travaux et activités en cours d’eau"], "commune")

    def test_unreadable_provider_theme_is_left_out(self):
        lookup = restricted_lookup(["€€", "\u200d", "x" * 201, "Arroser"])
        self.assertEqual(in_force_themes(lookup, ["AEP"]), {"Arroser"})
        self.assertEqual(len(offered_themes(lookup, ["AEP"], ("€€",))), len(THEME_CATALOGUE))


class StatusTest(unittest.TestCase):
    def test_confirmed_absence_is_told_from_unknown(self):
        self.assertEqual(type_statuses(lookup("zones_v2_tours_confirmed_none.json"), ["AEP", "SOU"]),
                         {"none": ["AEP", "SOU"], "restricted": [], "unknown": []})
        auch = lookup("zones_v2_auch_centre_point_full.json")
        self.assertEqual(type_statuses(auch, ["AEP", "SUP", "SOU"]),
                         {"none": [], "restricted": ["AEP", "SUP"], "unknown": ["SOU"]})


class DataTest(unittest.TestCase):
    def test_commune_profile_stores_no_coordinate(self):
        data = restrictions_data("particulier", ["SOU", "AEP"], ["Nettoyer", "Arroser", "Arroser"], "commune")
        self.assertEqual(data, {
            "profile": "particulier", "water_types": ["AEP", "SOU"],
            "themes": ["Arroser", "Nettoyer"], "point_source": "commune",
        })

    def test_home_point_stores_no_coordinate(self):
        data = restrictions_data("exploitation", ["SUP"], ["Irriguer"], PointSource.HOME)
        self.assertEqual(data["point_source"], "home")
        self.assertNotIn("centre", data)
        with self.assertRaises(ValueError):
            restrictions_data("exploitation", ["SUP"], ["Irriguer"], "home", centre=[43.66, 0.57])

    def test_home_point_stores_a_digest_of_the_checked_position(self):
        # synthetic positions.
        data = restrictions_data("particulier", ["AEP"], ["Arroser"], "home", home=(43.6481, 0.5852))
        self.assertEqual(data["home_fingerprint"], home_fingerprint(43.6481, 0.5852))
        self.assertNotIn("43.64", str(data))
        self.assertEqual(len(data["home_fingerprint"]), 32)
        self.assertEqual(home_fingerprint(43.648100001, 0.5852), home_fingerprint(43.6481, 0.5852))
        self.assertNotEqual(home_fingerprint(43.6512, 0.5901), home_fingerprint(43.6481, 0.5852))
        for source in ("commune", "commune_centre"):
            with self.assertRaises(ValueError):
                restrictions_data("particulier", ["AEP"], ["Arroser"], source, (43.6602, 0.5673)
                                  if source == "commune_centre" else None, home=(43.6481, 0.5852))

    def test_commune_centre_stores_the_public_centre(self):
        data = restrictions_data("entreprise", ["SUP"], ["Arroser"], "commune_centre", (43.6602, 0.5673))
        self.assertEqual(data["centre"], [43.6602, 0.5673])
        for invalid in (None, [43.6], [91, 0], [0, 181], [True, 0], ["43", 0], [float("nan"), 0]):
            with self.assertRaises(ValueError, msg=repr(invalid)):
                restrictions_data("entreprise", ["SUP"], ["Arroser"], "commune_centre", invalid)

    def test_invalid_choices_are_refused(self):
        cases = [
            ("foo", ["AEP"], ["Arroser"], "commune"),
            ("particulier", [], ["Arroser"], "commune"),
            ("particulier", ["XXX"], ["Arroser"], "commune"),
            ("particulier", ["AEP"], [], "commune"),
            ("particulier", ["AEP"], "Arroser", "commune"),
            ("particulier", ["AEP"], ["  "], "commune"),
            ("particulier", ["AEP"], ["Arroser"], "address"),
        ]
        for case in cases:
            with self.assertRaises(ValueError, msg=repr(case)):
                restrictions_data(*case)


if __name__ == "__main__":
    unittest.main()
