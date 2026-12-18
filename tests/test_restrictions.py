"""Offline tests of the per-use permission model (#56).

Real responses come from tests/fixtures/vigieau: complete ``*_full.json``
captures of 17 December 2026 (09:35 UTC) and the earlier excerpts (00:38 UTC),
all on public communes or the public API Géo centre of Auch. Cases built in
this file are marked "synthetic". Rule of #9: nothing unknown, missing,
incomplete or unrecognised may become an authorisation.
"""
import json
import unicodedata
import unittest
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path

from custom_components.hydrofrance.api.http import ApiResponseError
from custom_components.hydrofrance.api.vigieau import (
    WATER_TYPES,
    RestrictionLookup,
    RestrictionStatus,
    VigiEauClient,
    WaterUse,
    evaluate,
)
from custom_components.hydrofrance.restrictions import (
    PermissionAssessment,
    UseAssessment,
    UsePermission,
    assess,
    assess_theme,
    classify_text,
)

FIXTURES = Path(__file__).parent / "fixtures" / "vigieau"
NOW = datetime(2026, 12, 17, 9, 30, tzinfo=UTC)
ALLOWED, PROHIBITED, CONDITIONAL, UNKNOWN = (
    UsePermission.ALLOWED, UsePermission.PROHIBITED, UsePermission.CONDITIONAL,
    UsePermission.UNKNOWN,
)
# Use counts per water type of the complete captures (17 Dec 2026 09:35 UTC).
FULL_COUNTS = {
    "zones_v2_rennes_particulier_full.json": {"AEP": 9, "SUP": 12, "SOU": 11},
    "zones_v2_auch_centre_point_full.json": {"AEP": 12, "SUP": 16},
    "zones_v2_saint_denis_reunion_full.json": {"AEP": 10, "SUP": 11, "SOU": 11},
}
# Independent list of the live texts that may give "allowed".
LIVE_NO_LIMITATION = {
    "Pas de limitation sauf arrêté spécifique",
    "Pas de limitation sauf arrêté municipal spécifique",
}
FULL = (
    "zones_v2_rennes_particulier_full.json",
    "zones_v2_auch_centre_point_full.json",
    "zones_v2_saint_denis_reunion_full.json",
)


def response(name):
    data = json.loads((FIXTURES / name).read_text(encoding="utf-8"))
    return data["status"], data["response"]


def lookup(name, profile="particulier"):
    status, payload = response(name)
    assert status == 200
    return RestrictionLookup(profile, NOW, tuple(evaluate(payload, kind, NOW) for kind in WATER_TYPES))


def named(start):
    return lambda use: use.name.replace("‍", "").strip().startswith(start)


def real_texts():
    for name in FULL + ("zones_v2_rennes_particulier.json", "zones_v2_auch_centre_point.json",
                        "zones_v2_saint_denis_reunion.json"):
        for zone in response(name)[1]["zones"]:
            for use in zone["usages"]:
                yield use["description"]


def use(text, use_id, theme="Arroser"):
    """Synthetic use with the adapter's field layout."""
    return WaterUse(use_id, theme, f"Usage {use_id}", text, frozenset({"particulier"}))


def with_uses(*uses):
    """Synthetic: the real Rennes AEP zone with its use list replaced."""
    rennes = lookup("zones_v2_rennes_particulier_full.json")
    aep = rennes.for_type("AEP")
    return replace(rennes, results=(replace(aep, zone=replace(aep.zone, uses=uses)),))


class FakeHttp:
    def __init__(self, outcome):
        self.outcome = outcome

    async def get(self, url, params):
        if isinstance(self.outcome, Exception):
            raise self.outcome
        return self.outcome


class RealUseTests(unittest.TestCase):
    """Watering, swimming pools and washing on the complete live responses."""

    def test_fixtures_are_complete(self):
        for name, counts in FULL_COUNTS.items():
            raw = {z["type"]: len(z["usages"]) for z in response(name)[1]["zones"]}
            self.assertEqual(raw, counts, name)
            found = lookup(name)
            for kind, count in counts.items():
                zone = found.for_type(kind).zone
                self.assertEqual(found.for_type(kind).status, RestrictionStatus.RESTRICTED)
                self.assertTrue(zone.uses_complete, name)
                self.assertEqual(len(zone.uses), count, name)

    def test_watering_hours_are_conditional_and_text_is_kept(self):
        rennes = lookup("zones_v2_rennes_particulier_full.json")
        hours = assess(rennes, "AEP", named("Arrosage des pelouses, espaces verts, massifs "
                                                   "floraux ou arbustifs, etc"))
        self.assertEqual((hours.permission, hours.reason), (CONDITIONAL, "prohibition_with_conditions"))
        self.assertEqual(hours.items[0].text, "Interdiction de 8h à 20h.")
        exception = assess(rennes, "AEP", named("Arrosage des pelouses, espaces verts, massifs "
                                                       "floraux ou arbustifs, y compris"))
        self.assertEqual(exception.permission, CONDITIONAL)
        self.assertTrue(exception.items[0].text.startswith("Interdit, sauf de 20 h à 8 h"))
        self.assertIn("\r\n", exception.items[0].text)  # verbatim, not normalised

    def test_watering_theme_is_conditional_with_every_use_kept(self):
        rennes = lookup("zones_v2_rennes_particulier_full.json")
        theme = assess_theme(rennes, "SUP", "Arroser")
        self.assertEqual(theme.permission, CONDITIONAL)
        self.assertEqual(len(theme.items), sum(1 for u in theme.zone.uses if u.theme == "Arroser"))
        self.assertGreater(len(theme.items), 1)
        self.assertEqual(theme.zone.severity, "alerte_renforcee")
        self.assertIsNotNone(theme.zone.order.document_url)

    def test_saint_denis_lawn_watering_is_prohibited(self):
        result = assess(lookup("zones_v2_saint_denis_reunion_full.json"), "AEP",
                        named("Arrosage des pelouses"))
        self.assertEqual((result.permission, result.reason), (PROHIBITED, "explicit_prohibition"))
        self.assertTrue(result.zone.order.open_ended)

    def test_pool_filling(self):
        auch = assess(lookup("zones_v2_auch_centre_point_full.json"), "AEP",
                      named("Remplissage de piscines familiales"))
        self.assertEqual((auch.permission, auch.zone.severity), (PROHIBITED, "crise"))
        rennes = assess(lookup("zones_v2_rennes_particulier_full.json"), "AEP",
                        named("Piscines familiales privées"))
        self.assertEqual(rennes.permission, CONDITIONAL)
        self.assertIn("premier remplissage", rennes.items[0].text)

    def test_washing(self):
        auch = assess(lookup("zones_v2_auch_centre_point_full.json"), "AEP",
                      named("Lavage de véhicules et engins nautiques privés"))
        self.assertEqual(auch.permission, CONDITIONAL)
        self.assertEqual(auch.items[0].text, "Interdiction totale sauf impératif sanitaire")
        station = assess(lookup("zones_v2_saint_denis_reunion_full.json"), "AEP",
                         named("Lavage des véhicules en station de lavage"))
        self.assertEqual((station.permission, station.reason), (CONDITIONAL, "conditions_in_text"))
        self.assertTrue(station.items[0].text.startswith("Autorisation\n"))
        theme = assess_theme(lookup("zones_v2_rennes_particulier_full.json"), "SOU", "Nettoyer")
        self.assertEqual(theme.permission, CONDITIONAL)
        self.assertTrue(all(item.theme == "Nettoyer" for item in theme.items))

    def test_zone_severity_does_not_qualify_a_use(self):
        auch = lookup("zones_v2_auch_centre_point_full.json")
        result = assess_theme(auch, "SUP", "Abreuver")
        self.assertEqual(result.zone.severity, "crise")
        self.assertEqual((result.permission, result.reason), (ALLOWED, "no_limitation_text"))
        self.assertEqual(result.items[0].text, "Pas de limitation sauf arrêté spécifique")

    def test_unrecognised_live_texts_stay_unknown(self):
        auch = lookup("zones_v2_auch_centre_point_full.json")
        result = assess(auch, "SUP", named("Installations de production"))
        self.assertEqual((result.permission, result.reason), (UNKNOWN, "unrecognised_text"))
        navigation = assess(auch, "SUP", named("Navigation fluviale"))
        self.assertEqual(navigation.permission, UNKNOWN)

    def test_every_live_text_is_classified_without_guess(self):
        texts = list(real_texts())
        self.assertEqual(len(texts), 108)
        counts = {state: 0 for state in UsePermission}
        for text in texts:
            permission, _ = classify_text(text)
            counts[permission] += 1
            self.assertEqual(permission is ALLOWED, text.strip() in LIVE_NO_LIMITATION, text)
            if isinstance(text, str) and text.lstrip().lower().startswith(("autoris", "réduction", "restriction")):
                self.assertIs(permission, CONDITIONAL, text)
        # 108 live texts (complete captures and excerpts), every state observed.
        self.assertEqual(counts, {CONDITIONAL: 84, PROHIBITED: 13, ALLOWED: 7, UNKNOWN: 4})

    def test_states_are_never_booleans(self):
        result = assess_theme(lookup("zones_v2_rennes_particulier_full.json"), "AEP", "Arroser")
        self.assertIsInstance(result.permission, UsePermission)
        with self.assertRaises(TypeError):
            bool(result)
        with self.assertRaises(TypeError):
            bool(result.items[0])
        for permission in UsePermission:
            with self.assertRaises(TypeError):
                bool(permission)


class DegradedTests(unittest.IsolatedAsyncioTestCase):
    async def test_ambiguous_location_409_is_unknown(self):
        status, _ = response("zones_v2_auch_commune_409.json")
        api = VigiEauClient(FakeHttp(ApiResponseError("conflict", status=status)))
        found = await api.restrictions(commune="32013", profile="particulier", now=NOW)
        for kind in WATER_TYPES:
            result = assess_theme(found, kind, "Arroser")
            self.assertEqual((result.permission, result.reason), (UNKNOWN, "lookup_ambiguous_location"))
            self.assertEqual(result.items, ())

    async def test_unknown_commune_is_unknown(self):
        _, payload = response("zones_v2_unknown_commune.json")
        api = VigiEauClient(FakeHttp(payload))
        found = await api.restrictions(commune="99999", now=NOW)
        result = assess_theme(found, "AEP", "Arroser")
        self.assertEqual((result.permission, result.reason), (UNKNOWN, "lookup_unavailable"))

    def test_unavailable_water_type_is_unknown(self):
        result = assess_theme(lookup("zones_v2_auch_centre_point_full.json"), "SOU", "Arroser")
        self.assertEqual((result.permission, result.reason), (UNKNOWN, "lookup_unavailable"))
        self.assertIsNone(result.zone)

    def test_confirmed_none_allows_every_use(self):
        _, payload = response("zones_v2_tours_confirmed_none.json")
        tours = RestrictionLookup(None, NOW, tuple(evaluate(payload, k, NOW) for k in WATER_TYPES))
        for theme in ("Arroser", "Nettoyer", "Remplir ou vidanger"):
            result = assess_theme(tours, "AEP", theme)
            self.assertEqual((result.permission, result.reason), (ALLOWED, "no_restriction_confirmed"))
            self.assertIsNotNone(result.as_of)
            self.assertEqual(result.lookup_status, RestrictionStatus.NO_RESTRICTION_CONFIRMED)

    def test_use_absent_from_a_complete_list_is_unknown(self):
        result = assess_theme(lookup("zones_v2_rennes_particulier_full.json"), "AEP", "Abreuver")
        self.assertEqual((result.permission, result.reason), (UNKNOWN, "use_not_listed"))
        self.assertIsNotNone(result.zone)

    def test_synthetic_incomplete_list_is_unknown_even_with_matches(self):
        rennes = lookup("zones_v2_rennes_particulier_full.json")
        aep = rennes.for_type("AEP")
        partial = replace(aep, zone=replace(aep.zone, uses_complete=False))
        found = replace(rennes, results=(partial,))
        result = assess_theme(found, "AEP", "Arroser")
        self.assertEqual((result.permission, result.reason), (UNKNOWN, "uses_incomplete"))

    def test_synthetic_missing_or_empty_text_is_unknown(self):
        rennes = lookup("zones_v2_rennes_particulier_full.json")
        aep = rennes.for_type("AEP")
        for text in (None, "", " \r\n‍ "):
            uses = tuple(replace(u, description=text) if u.theme == "Arroser" else u
                         for u in aep.zone.uses)
            found = replace(rennes, results=(replace(aep, zone=replace(aep.zone, uses=uses)),))
            result = assess_theme(found, "AEP", "Arroser")
            self.assertEqual(result.permission, UNKNOWN)
            self.assertTrue(all(item.reason == "text_missing" for item in result.items))

    def test_synthetic_undated_confirmation_is_unknown(self):
        _, payload = response("zones_v2_tours_confirmed_none.json")
        tours = RestrictionLookup(None, NOW, tuple(evaluate(payload, k, NOW) for k in WATER_TYPES))
        aep = tours.for_type("AEP")
        rennes_zone = lookup("zones_v2_rennes_particulier_full.json").for_type("AEP").zone
        for broken in (replace(aep, as_of=None), replace(aep, zone=rennes_zone)):
            result = assess_theme(replace(tours, results=(broken,)), "AEP", "Arroser")
            self.assertEqual((result.permission, result.reason), (UNKNOWN, "invalid_confirmation"))

    def test_synthetic_use_without_theme_makes_a_theme_unknown(self):
        for missing in (None, "", "  "):
            found = with_uses(use("Pas de limitation sauf arrêté spécifique", 1),
                              replace(use("Interdit", 2), theme=missing))
            result = assess_theme(found, "AEP", "Arroser")
            self.assertEqual((result.permission, result.reason), (UNKNOWN, "theme_missing"))
        by_name = assess(found, "AEP", lambda u: u.name == "Usage 1")
        self.assertEqual(by_name.permission, ALLOWED)

    def test_synthetic_theme_is_matched_by_key(self):
        # Synthetic: a curly apostrophe in the order, a straight one stored.
        theme = "Installations de production d’électricité"
        found = with_uses(use("Interdit", 1, theme=theme), use("Interdit", 2, theme="Arroser"))
        result = assess_theme(found, "AEP", "Installations de production d'électricité")
        self.assertEqual((result.permission, result.reason), (PROHIBITED, "explicit_prohibition"))
        self.assertEqual([item.use_id for item in result.items], [1])
        self.assertEqual(assess_theme(found, "AEP", "arroser").permission, PROHIBITED)

    def test_synthetic_theme_without_key_is_unknown(self):
        found = with_uses(use("Pas de limitation sauf arrêté spécifique", 1), use("Interdit", 2, theme="—"))
        result = assess_theme(found, "AEP", "Arroser")
        self.assertEqual((result.permission, result.reason), (UNKNOWN, "theme_missing"))
        alone = with_uses(use("Pas de limitation sauf arrêté spécifique", 1))
        result = assess_theme(alone, "AEP", "—")
        self.assertEqual((result.permission, result.reason), (UNKNOWN, "invalid_theme"))
        # Even a confirmed absence does not answer for a theme without key.
        result = assess_theme(lookup("zones_v2_tours_confirmed_none.json"), "AEP", "—")
        self.assertEqual((result.permission, result.reason, result.items), (UNKNOWN, "invalid_theme", ()))

    def test_synthetic_two_spellings_of_one_theme_are_combined(self):
        curly, straight = "Installations de production d’électricité", "Installations de production d'électricité"
        allowed_text = " Pas de limitation sauf arrêté spécifique\n"
        found = with_uses(use(allowed_text, 1, theme=curly), use("Interdit", 2, theme=straight))
        result = assess_theme(found, "AEP", straight)
        self.assertEqual((result.permission, result.reason), (CONDITIONAL, "mixed"))
        self.assertEqual([item.text for item in result.items], [allowed_text, "Interdit"])
        unknown = with_uses(use(allowed_text, 1, theme=curly), use("Voir arrêté", 2, theme=straight))
        self.assertEqual(assess_theme(unknown, "AEP", curly).permission, UNKNOWN)

    def test_synthetic_allowed_use_in_incomplete_list_is_unknown(self):
        found = with_uses(use("Pas de limitation sauf arrêté spécifique", 1))
        aep = found.for_type("AEP")
        partial = replace(found, results=(replace(aep, zone=replace(aep.zone, uses_complete=False)),))
        self.assertEqual(assess_theme(found, "AEP", "Arroser").permission, ALLOWED)
        self.assertEqual(assess_theme(partial, "AEP", "Arroser").reason, "uses_incomplete")

    def test_water_type_not_requested_is_unknown(self):
        found = RestrictionLookup("particulier", NOW, ())
        result = assess_theme(found, "AEP", "Arroser")
        self.assertEqual((result.permission, result.reason), (UNKNOWN, "water_type_not_requested"))
        self.assertEqual(result.lookup_status, RestrictionStatus.UNKNOWN)


class ClassificationTests(unittest.TestCase):
    """Synthetic texts around the observed patterns."""

    def test_synthetic_exact_prohibitions(self):
        for text in ("Interdit", "Interdit.", "interdiction", "Interdiction totale\n",
                     "INTERDITES", "Interdiction totale ."):
            self.assertEqual(classify_text(text), (PROHIBITED, "explicit_prohibition"), text)

    def test_synthetic_prohibitions_with_more_text_are_conditional(self):
        for text in ("Interdiction totale. Voir arrêté préfectoral.", "Interdiction\nA titre privé",
                     "interdit à partir d’eau potable.", "Interdites du 1er juin au 31 octobre"):
            self.assertEqual(classify_text(text), (CONDITIONAL, "prohibition_with_conditions"), text)

    def test_synthetic_authorisations_are_never_allowed(self):
        for text in ("Autorisé", "Autorisation", "Autorisée sous conditions", "Réduction de 50 %",
                     "Restrictions horaires", "Limitation au strict nécessaire"):
            self.assertEqual(classify_text(text), (CONDITIONAL, "conditions_in_text"), text)

    def test_synthetic_no_limitation_needs_the_exact_phrase(self):
        self.assertEqual(classify_text("Pas de limitation sauf arrêté municipal spécifique"),
                         (ALLOWED, "no_limitation_text"))
        for text in ("Pas de limitation", "Pas de limitation sauf arrêté spécifique ; voir annexe",
                     "Non interdit", "Libre", "Le remplissage est interdit dès le niveau d'alerte",
                     "Interdictionnel"):
            self.assertEqual(classify_text(text)[0], UNKNOWN, text)

    def test_synthetic_non_text_is_unknown(self):
        self.assertEqual(classify_text(None), (UNKNOWN, "text_missing"))
        self.assertEqual(classify_text(12), (UNKNOWN, "text_missing"))  # type: ignore[arg-type]

    def test_synthetic_mixed_theme_combinations(self):
        free = "Pas de limitation sauf arrêté spécifique"
        cases = {
            ("Interdit", free): (CONDITIONAL, "mixed"),
            (free, "Interdit, sauf la nuit"): (CONDITIONAL, "mixed"),
            (free, free): (ALLOWED, "no_limitation_text"),
            (free, "Voir arrêté"): (UNKNOWN, "contains_unknown"),
            (free, None): (UNKNOWN, "contains_unknown"),
            ("Interdit", "Voir arrêté"): (UNKNOWN, "contains_unknown"),
            ("Interdit", "Interdiction totale"): (PROHIBITED, "explicit_prohibition"),
            ("Interdit, sauf la nuit", "Autorisé le matin"): (CONDITIONAL, "all_conditional"),
        }
        for texts, expected in cases.items():
            for ordered in (texts, texts[::-1]):
                found = with_uses(*(use(text, i) for i, text in enumerate(ordered)))
                result = assess_theme(found, "AEP", "Arroser")
                self.assertEqual((result.permission, result.reason), expected, ordered)
                self.assertIsInstance(result, PermissionAssessment)
                self.assertTrue(all(isinstance(item, UseAssessment) for item in result.items))

    def test_synthetic_unicode_never_creates_an_authorisation(self):
        free = "Pas de limitation sauf arrêté spécifique"
        nfd = unicodedata.normalize("NFD", free)
        allowed = (free + ".", nfd, free.replace(" ", "\u202f"), free.replace(" ", "\u00a0"),
                   "\u200d" + free + "\ufeff", free.upper(), free + " \r\n")
        for text in allowed:
            self.assertEqual(classify_text(text), (ALLOWED, "no_limitation_text"), repr(text))
        not_allowed = (free + "\u2026", free + "...", free + "..", free + " :", free + " !",
                       free + "\nsauf dimanche", free + "\u0336", free.replace("a", "a\u0336"),
                       free.replace("s", "\u017f"), free.replace("fi", "\ufb01"), free + ".\u0301",
                       "\u0301" + free, free.replace("de", "d\u0301e"),
                       "Pas de limitation sauf arrêté spécifique ; voir annexe")
        for text in not_allowed:
            self.assertNotEqual(classify_text(text)[0], ALLOWED, repr(text))
        self.assertEqual(classify_text(free + "\u0336"), (UNKNOWN, "unexpected_mark"))
        self.assertEqual(classify_text("Interdit\u200bde 8h à 20h"),
                         (CONDITIONAL, "prohibition_with_conditions"))
        self.assertEqual(classify_text("Interdit\u2026"), (CONDITIONAL, "prohibition_with_conditions"))
        self.assertEqual(classify_text("Interdit :"), (CONDITIONAL, "prohibition_with_conditions"))


if __name__ == "__main__":
    unittest.main()
