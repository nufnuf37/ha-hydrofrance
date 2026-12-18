"""Offline tests of the restrictions entity state (#55).

Real responses come from tests/fixtures/vigieau (17 December 2026, public
communes only). Cases built here (dates moved, collection failed, home moved,
long texts) are marked "synthetic". Rule of #9: nothing expired, undated,
stale or failed may stay an authorisation.
"""
import json
import unittest
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from custom_components.hydrofrance.api.vigieau import (
    WATER_TYPES,
    RestrictionLookup,
    RestrictionOrder,
    RestrictionStatus,
    WaterTypeRestriction,
    evaluate,
)
from custom_components.hydrofrance.restrictions import (
    UseAssessment,
    UsePermission,
    assess_theme,
)
from custom_components.hydrofrance.restrictions_state import (
    MAX_ITEMS_BYTES,
    STALE_AFTER,
    Collection,
    OrderValidity,
    bounded_items,
    is_stale,
    order_validity,
    theme_attributes,
    theme_state,
    zone_level,
)

FIXTURES = Path(__file__).parent / "fixtures" / "vigieau"
NOW = datetime(2026, 12, 17, 9, 40, tzinfo=UTC)
TODAY = date(2026, 12, 17)
ALLOWED, PROHIBITED, CONDITIONAL, UNKNOWN = (
    UsePermission.ALLOWED, UsePermission.PROHIBITED, UsePermission.CONDITIONAL,
    UsePermission.UNKNOWN,
)


def lookup(name, profile="particulier"):
    data = json.loads((FIXTURES / name).read_text(encoding="utf-8"))
    assert data["status"] == 200
    read = datetime(2026, 12, 17, 9, 35, tzinfo=UTC)
    return RestrictionLookup(profile, read, tuple(evaluate(data["response"], k, read) for k in WATER_TYPES))


def done(found, succeeded=True, last=NOW - timedelta(hours=1), blocked=None):
    return Collection(found, succeeded, last, blocked)


def with_order(found, water_type, **changes):
    """Synthetic: the real zone of one type with its order dates changed."""
    result = found.for_type(water_type)
    zone = replace(result.zone, order=replace(result.zone.order, **changes))
    return replace(found, results=tuple(
        replace(r, zone=zone) if r.water_type == water_type else r for r in found.results))


def with_texts(found, water_type, text):
    """Synthetic: every use of one zone gets the same text."""
    result = found.for_type(water_type)
    uses = tuple(replace(u, description=text) for u in result.zone.uses)
    return replace(found, results=tuple(
        replace(r, zone=replace(r.zone, uses=uses)) if r.water_type == water_type else r
        for r in found.results))


def with_uses_texts(found, water_type, texts):
    """Synthetic: the first uses of one zone, as "Arroser", with the given texts."""
    result = found.for_type(water_type)
    uses = tuple(replace(u, description=t, theme="Arroser") for u, t in zip(result.zone.uses, texts, strict=False))
    return replace(found, results=tuple(
        replace(r, zone=replace(r.zone, uses=uses)) if r.water_type == water_type else r
        for r in found.results))


RENNES = lookup("zones_v2_rennes_particulier_full.json")
TOURS = lookup("zones_v2_tours_confirmed_none.json")
ALLOWED_TEXT = "Pas de limitation sauf arrêté spécifique"


class OrderValidityTests(unittest.TestCase):
    def order(self, start, end, open_ended=False):
        return RestrictionOrder(1, start, end, open_ended, None, None)

    def test_bounds_are_inclusive(self):
        order = self.order(date(2026, 12, 1), date(2027, 1, 16))
        self.assertEqual(order_validity(order, date(2026, 12, 1)), OrderValidity.IN_FORCE)
        self.assertEqual(order_validity(order, date(2027, 1, 16)), OrderValidity.IN_FORCE)
        self.assertEqual(order_validity(order, date(2027, 1, 17)), OrderValidity.EXPIRED)
        self.assertEqual(order_validity(order, date(2026, 11, 30)), OrderValidity.NOT_YET_VALID)

    def test_open_end_and_unreadable_dates(self):
        self.assertEqual(order_validity(self.order(date(2026, 1, 1), None, True), TODAY), OrderValidity.IN_FORCE)
        self.assertEqual(order_validity(self.order(date(2026, 1, 1), None), TODAY), OrderValidity.DATES_UNKNOWN)
        self.assertEqual(order_validity(self.order(None, date(2027, 1, 1)), TODAY), OrderValidity.DATES_UNKNOWN)
        self.assertEqual(order_validity(None, TODAY), OrderValidity.DATES_UNKNOWN)

    def test_real_rennes_order_is_in_force(self):
        zone = RENNES.for_type("AEP").zone
        self.assertEqual(order_validity(zone.order, TODAY), OrderValidity.IN_FORCE)


class ThemeStateTests(unittest.TestCase):
    def state(self, collection, water_type="AEP", theme="Arroser", today=TODAY, now=NOW):
        return theme_state(collection, water_type, theme, now=now, today=today)

    def test_real_rennes_keeps_the_permission_model(self):
        for kind in WATER_TYPES:
            for theme in ("Arroser", "Nettoyer", "Remplir ou vidanger"):
                state = self.state(done(RENNES), kind, theme)
                expected = assess_theme(RENNES, kind, theme)
                self.assertEqual((state.permission, state.reason), (expected.permission, expected.reason))
                self.assertEqual(state.validity, OrderValidity.IN_FORCE)

    def test_real_confirmed_none_is_allowed(self):
        state = self.state(done(TOURS))
        self.assertEqual((state.permission, state.reason), (ALLOWED, "no_restriction_confirmed"))
        self.assertEqual(state.validity, OrderValidity.NO_ORDER)

    def test_real_409_and_unavailable_are_unknown(self):
        state = self.state(done(lookup("zones_v2_unknown_commune.json")))
        self.assertEqual((state.permission, state.reason), (UNKNOWN, "lookup_unavailable"))
        # What the adapter returns for a 409 (tests/test_vigieau.py).
        ambiguous = RestrictionLookup("particulier", NOW, tuple(
            WaterTypeRestriction(kind, RestrictionStatus.UNKNOWN, "ambiguous_location") for kind in WATER_TYPES))
        state = self.state(done(ambiguous))
        self.assertEqual((state.permission, state.reason), (UNKNOWN, "lookup_ambiguous_location"))
        self.assertEqual(zone_level(done(ambiguous), "SUP", now=NOW, today=TODAY),
                         (None, "lookup_ambiguous_location"))

    def test_synthetic_expired_or_future_order_is_unknown_whatever_the_text(self):
        for text in (ALLOWED_TEXT, "Interdit"):
            found = with_texts(RENNES, "AEP", text)
            expired = self.state(done(found), today=date(2027, 1, 17))
            self.assertEqual((expired.permission, expired.reason), (UNKNOWN, "order_expired"))
            self.assertEqual(expired.validity, OrderValidity.EXPIRED)
            self.assertTrue(expired.assessment.items)
            future = self.state(done(found), today=date(2026, 11, 30))
            self.assertEqual((future.permission, future.reason), (UNKNOWN, "order_not_yet_valid"))

    def test_synthetic_undated_order_never_allows_but_keeps_restrictions(self):
        allowed = with_order(with_texts(RENNES, "AEP", ALLOWED_TEXT), "AEP", valid_until=None)
        state = self.state(done(allowed))
        self.assertEqual((state.permission, state.reason), (UNKNOWN, "order_dates_unknown"))
        prohibited = with_order(with_texts(RENNES, "AEP", "Interdit"), "AEP", valid_from=None)
        state = self.state(done(prohibited))
        self.assertEqual((state.permission, state.validity), (PROHIBITED, OrderValidity.DATES_UNKNOWN))
        no_order = RENNES.for_type("AEP")
        found = replace(RENNES, results=(replace(no_order, zone=replace(no_order.zone, order=None)),))
        self.assertEqual(self.state(done(found)).validity, OrderValidity.DATES_UNKNOWN)

    def test_synthetic_open_ended_order_can_allow(self):
        found = with_order(with_texts(RENNES, "AEP", ALLOWED_TEXT), "AEP", valid_until=None, open_ended=True)
        self.assertEqual(self.state(done(found)).permission, ALLOWED)

    def test_synthetic_failed_collection_drops_only_authorisations(self):
        self.assertEqual(self.state(done(TOURS, succeeded=False)).reason, "collection_failed")
        prohibited = with_texts(RENNES, "AEP", "Interdit")
        state = self.state(done(prohibited, succeeded=False))
        self.assertEqual(state.permission, PROHIBITED)
        nothing = self.state(Collection(None, False, None))
        self.assertEqual((nothing.permission, nothing.reason), (UNKNOWN, "collection_failed"))
        self.assertEqual(self.state(Collection(None, True, None)).reason, "no_collection")

    def test_synthetic_stale_data_is_unknown(self):
        prohibited = with_texts(RENNES, "AEP", "Interdit")
        old = done(prohibited, last=NOW - STALE_AFTER - timedelta(seconds=1))
        state = self.state(old)
        self.assertEqual((state.permission, state.reason), (UNKNOWN, "stale"))
        self.assertIsNotNone(state.assessment)
        self.assertFalse(is_stale(done(prohibited, last=NOW - STALE_AFTER + timedelta(seconds=1)), NOW))
        self.assertTrue(is_stale(done(prohibited, last=NOW - STALE_AFTER), NOW))
        self.assertTrue(is_stale(done(prohibited, last=NOW + timedelta(minutes=1)), NOW))
        self.assertTrue(is_stale(done(prohibited, last=None), NOW))

    def test_age_is_measured_in_utc_across_a_clock_change(self):
        try:
            paris = ZoneInfo("Europe/Paris")
        except ZoneInfoNotFoundError:
            self.skipTest("tzdata not installed")
        # 25 real hours across the end of summer time, 24 on the wall clock.
        last = datetime(2026, 10, 24, 12, 0, tzinfo=paris)
        now = datetime(2026, 10, 25, 12, 0, tzinfo=paris)
        self.assertEqual(now.astimezone(UTC) - last.astimezone(UTC), timedelta(hours=25))
        # Wall-clock subtraction (24 h) would call this fresh under 24 h 30.
        self.assertEqual(now - last, timedelta(hours=24))
        self.assertTrue(is_stale(done(TOURS, last=last), now, STALE_AFTER + timedelta(minutes=30)))
        self.assertFalse(is_stale(done(TOURS, last=last), now, STALE_AFTER + timedelta(minutes=90)))

    def test_synthetic_item_states_follow_the_entity_state(self):
        found = with_uses_texts(RENNES, "AEP", [ALLOWED_TEXT, "Interdit"])
        mixed = self.state(done(found))
        self.assertEqual(mixed.permission, CONDITIONAL)
        self.assertEqual(self.items(mixed), ["allowed", "prohibited"])
        failed = self.state(done(found, succeeded=False))
        self.assertEqual(failed.permission, CONDITIONAL)
        self.assertEqual(self.items(failed), ["unknown", "prohibited"])
        undated = self.state(done(with_order(found, "AEP", valid_from=None)))
        self.assertEqual(self.items(undated), ["unknown", "prohibited"])
        for state in (self.state(done(found), today=date(2027, 1, 17)),
                      self.state(done(found), today=date(2026, 11, 1)),
                      self.state(done(found, last=None))):
            self.assertEqual(set(self.items(state)), {"unknown"})
            texts = [i["text"] for i in theme_attributes(state, "Arroser", "AEP")["items"]]
            self.assertIn("Interdit", texts)

    def items(self, state):
        return [item["permission"] for item in theme_attributes(state, "Arroser", "AEP")["items"]]

    def test_synthetic_blocked_collection_is_unknown(self):
        state = self.state(done(TOURS, blocked="home_changed"))
        self.assertEqual((state.permission, state.reason), (UNKNOWN, "home_changed"))
        self.assertIsNone(state.assessment)

    def test_state_has_no_truth_value(self):
        with self.assertRaises(TypeError):
            bool(self.state(done(TOURS)))


class ZoneLevelTests(unittest.TestCase):
    def level(self, collection, water_type="AEP", today=TODAY):
        return zone_level(collection, water_type, now=NOW, today=today)

    def test_real_levels(self):
        self.assertEqual(self.level(done(RENNES)), ("alerte_renforcee", "restricted"))
        self.assertEqual(self.level(done(TOURS)), ("none", "no_restriction_confirmed"))
        unknown = lookup("zones_v2_unknown_commune.json")
        self.assertEqual(self.level(done(unknown)), (None, "lookup_unavailable"))

    def test_synthetic_degraded_levels(self):
        self.assertEqual(self.level(done(TOURS, succeeded=False)), (None, "collection_failed"))
        self.assertEqual(self.level(done(RENNES, succeeded=False)), ("alerte_renforcee", "restricted"))
        self.assertEqual(self.level(done(RENNES), today=date(2027, 2, 1)), (None, "order_expired"))
        self.assertEqual(self.level(done(RENNES), today=date(2026, 1, 1)), (None, "order_not_yet_valid"))
        self.assertEqual(self.level(done(RENNES, last=None)), (None, "stale"))
        self.assertEqual(self.level(done(RENNES, blocked="home_changed")), (None, "home_changed"))
        self.assertEqual(self.level(Collection(None, False, None)), (None, "collection_failed"))
        self.assertEqual(self.level(Collection(None, True, None)), (None, "no_collection"))
        tours = TOURS.for_type("AEP")
        zone = RENNES.for_type("AEP").zone
        for broken in (replace(tours, as_of=None), replace(tours, zone=zone)):
            found = replace(TOURS, results=(broken,))
            self.assertEqual(self.level(done(found)), (None, "invalid_confirmation"))
        partial = replace(RENNES, results=RENNES.results[:1])
        self.assertEqual(self.level(done(partial), "SOU"), (None, "water_type_not_requested"))


class AttributeTests(unittest.TestCase):
    def test_real_attributes_keep_texts_and_dates(self):
        state = theme_state(done(RENNES), "AEP", "Arroser", now=NOW, today=TODAY)
        attributes = theme_attributes(state, "Arroser", "AEP")
        zone = RENNES.for_type("AEP").zone
        self.assertEqual(attributes["valid_from"], "2026-12-01")
        self.assertEqual(attributes["valid_until"], "2027-01-16")
        self.assertEqual(attributes["zone_level"], "alerte_renforcee")
        self.assertEqual(attributes["order_validity"], "in_force")
        self.assertEqual(attributes["source_revision"], "169568")
        texts = {use.description for use in zone.uses if use.theme == "Arroser"}
        self.assertEqual({item["text"] for item in attributes["items"]}, texts)
        self.assertNotIn("items_omitted", attributes)
        self.assertLess(len(json.dumps(attributes, ensure_ascii=False).encode()), 16384)

    def test_unknown_without_assessment_has_minimal_attributes(self):
        state = theme_state(done(TOURS, blocked="home_changed"), "AEP", "Arroser", now=NOW, today=TODAY)
        self.assertEqual(theme_attributes(state, "Arroser", "AEP"), {
            "reason": "home_changed", "theme": "Arroser", "water_type": "AEP", "order_validity": "no_order"})

    def test_synthetic_texts_are_kept_whole_or_left_out(self):
        long_text = "Interdit " + "x" * 1200
        items = tuple(UseAssessment(CONDITIONAL, "r", i, "Arroser", f"Usage {i}", long_text if i == 0 else "Interdit",
                                    frozenset()) for i in range(3))
        kept, omitted = bounded_items(items)
        self.assertEqual(omitted, 0)
        self.assertEqual(kept[0], {"name": "Usage 0", "permission": "conditional", "text_omitted": True})
        self.assertEqual(kept[1]["text"], "Interdit")

    def test_synthetic_bounds_on_count_and_size(self):
        items = tuple(UseAssessment(PROHIBITED, "r", i, "Arroser", f"Usage {i}", "é" * 900, frozenset())
                      for i in range(40))
        kept, omitted = bounded_items(items)
        self.assertEqual(len(kept) + omitted, 40)
        self.assertLessEqual(len(json.dumps(kept, ensure_ascii=False).encode()), MAX_ITEMS_BYTES)
        self.assertTrue(all(item["text"] == "é" * 900 for item in kept))
        kept, omitted = bounded_items(items[:35], max_bytes=10**6)
        self.assertEqual((len(kept), omitted), (30, 5))
        # The budget is exact: the serialised list never exceeds it.
        small = tuple(UseAssessment(PROHIBITED, "r", i, "Arroser", f"U{i}", "Interdit", frozenset())
                      for i in range(30))
        for budget in range(2, 1800, 7):
            kept, omitted = bounded_items(small, max_bytes=budget)
            self.assertLessEqual(len(json.dumps(kept, ensure_ascii=False).encode()), budget)
            self.assertEqual(len(kept) + omitted, 30)


if __name__ == "__main__":
    unittest.main()
