"""Offline tests of the flood-vigilance entity state (#59).

The real bulletin excerpt comes from tests/fixtures/vigicrues (every section
green that day). Yellow, orange and red cases, moved dates and failed
collections are built here and marked "synthetic". Rule of #9: green is never
shown from stale or failed data, and no level is invented.
"""
import json
import unittest
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from custom_components.hydrofrance.api.vigicrues import VigilanceLevel, parse_bulletin
from custom_components.hydrofrance.vigilance_state import (
    BULLETIN_STALE_AFTER,
    COLLECTION_STALE_AFTER,
    LEVEL_OPTIONS,
    Collection,
    SectionState,
    bulletin_stale,
    collection_stale,
    highest_level,
    level_name,
    section_attributes,
    section_state,
)

FIXTURES = Path(__file__).parent / "fixtures" / "vigicrues"
PUBLISHED = datetime(2026, 12, 16, 14, 55, 45, tzinfo=UTC)
NOW = PUBLISHED + timedelta(hours=1)


def real_bulletin(retrieved_at=NOW):
    data = json.loads((FIXTURES / "info_vigicru_excerpt.json").read_text(encoding="utf-8"))["response"]
    return parse_bulletin(data, retrieved_at)


def synthetic_bulletin(*levels, published="2026-12-16T14:55:45+00:00", retrieved_at=NOW):
    return parse_bulletin({
        "type": "FeatureCollection", "RefInfoVigiCru": "16122026_16", "DtHrInfoVigiCru": published,
        "features": [{"type": "Feature", "geometry": None, "properties": {
            "CdEntCru": code, "TypEntCru": "8", "LbEntCru": code, "NivInfViCr": value,
        }} for code, value in levels],
    }, retrieved_at)


def ok(bulletin, at=NOW):
    return Collection(bulletin, True, at)


class FreshnessTests(unittest.TestCase):
    def test_collection_age_bounds(self):
        collection = ok(real_bulletin())
        self.assertFalse(collection_stale(collection, NOW))
        self.assertFalse(collection_stale(collection, NOW + COLLECTION_STALE_AFTER - timedelta(seconds=1)))
        self.assertTrue(collection_stale(collection, NOW + COLLECTION_STALE_AFTER))
        # synthetic: a success dated in the future is not trusted.
        self.assertTrue(collection_stale(collection, NOW - timedelta(minutes=1)))
        self.assertTrue(collection_stale(Collection(None, False, None), NOW))

    def test_collection_age_is_taken_in_utc(self):
        # synthetic: same instant expressed in another offset.
        paris = timezone(timedelta(hours=1))
        collection = ok(real_bulletin(), NOW.astimezone(paris))
        self.assertFalse(collection_stale(collection, NOW + timedelta(minutes=5)))

    def test_synthetic_age_across_a_dst_change(self):
        # synthetic: same Paris zone on both sides of the 25 October 2026 change;
        # a wall-clock subtraction would read 2 h 15 (fresh) instead of 3 h 15.
        try:
            paris = ZoneInfo("Europe/Paris")
        except ZoneInfoNotFoundError:
            self.skipTest("tzdata not installed")
        success = datetime(2026, 10, 25, 1, 30, tzinfo=paris)
        now = datetime(2026, 10, 25, 3, 45, tzinfo=paris)
        self.assertEqual(now - success, timedelta(hours=2, minutes=15))
        self.assertTrue(collection_stale(ok(real_bulletin(), success), now))

    def test_naive_datetimes_are_refused(self):
        collection = ok(real_bulletin())
        with self.assertRaises(ValueError):
            collection_stale(collection, NOW.replace(tzinfo=None))
        with self.assertRaises(ValueError):
            section_state(collection, "LC195", now=NOW.replace(tzinfo=None))

    def test_bulletin_within_clock_tolerance_is_fresh(self):
        # synthetic: published 5 min after the reading, inside the adapter's 10 min tolerance.
        bulletin = synthetic_bulletin(("LC195", 1), published="2026-12-16T16:00:45+00:00")
        self.assertFalse(bulletin_stale(bulletin, NOW))
        self.assertEqual(section_state(ok(bulletin), "LC195", now=NOW).level, VigilanceLevel.GREEN)

    def test_bulletin_age_bounds(self):
        bulletin = real_bulletin()
        self.assertFalse(bulletin_stale(bulletin, PUBLISHED + BULLETIN_STALE_AFTER - timedelta(seconds=1)))
        self.assertTrue(bulletin_stale(bulletin, PUBLISHED + BULLETIN_STALE_AFTER))

    def test_undated_bulletin_is_stale(self):
        # synthetic: date removed.
        self.assertTrue(bulletin_stale(synthetic_bulletin(("LC195", 1), published=None), NOW))


class SectionStateTests(unittest.TestCase):
    def test_real_green_section(self):
        state = section_state(ok(real_bulletin()), "LC195", now=NOW)
        self.assertEqual((state.level, state.reason), (VigilanceLevel.GREEN, "official"))
        self.assertEqual(state.bulletin, "16122026_16")
        self.assertEqual(state.published_at, PUBLISHED)

    def test_section_absent_from_bulletin_is_unknown(self):
        state = section_state(ok(real_bulletin()), "GU1", now=NOW)
        self.assertEqual((state.level, state.reason), (None, "not_covered"))

    def test_synthetic_levels_and_level_change(self):
        for value, level in ((2, VigilanceLevel.YELLOW), (3, VigilanceLevel.ORANGE), (4, VigilanceLevel.RED)):
            state = section_state(ok(synthetic_bulletin(("LC195", value))), "lc195", now=NOW)
            self.assertEqual((state.level, state.reason), (level, "official"))
        # synthetic: the next bulletin goes back to green.
        later = NOW + timedelta(hours=20)
        state = section_state(ok(synthetic_bulletin(
            ("LC195", 1), published="2026-12-17T09:00:00+00:00", retrieved_at=later), later), "LC195", now=later)
        self.assertEqual(state.level, VigilanceLevel.GREEN)

    def test_no_collection_yet(self):
        self.assertEqual(section_state(Collection(None, False, None), "LC195", now=NOW).reason,
                         "collection_failed")
        self.assertEqual(section_state(Collection(None, True, None), "LC195", now=NOW).reason,
                         "no_collection")

    def test_synthetic_failure_hides_green_but_keeps_warning(self):
        green = Collection(synthetic_bulletin(("LC195", 1)), False, NOW)
        state = section_state(green, "LC195", now=NOW + timedelta(minutes=15))
        self.assertEqual((state.level, state.reason), (None, "collection_failed"))
        orange = Collection(synthetic_bulletin(("LC195", 3)), False, NOW)
        state = section_state(orange, "LC195", now=NOW + timedelta(minutes=15))
        self.assertEqual((state.level, state.reason), (VigilanceLevel.ORANGE, "official"))

    def test_synthetic_outage_then_recovery(self):
        orange = Collection(synthetic_bulletin(("LC195", 3)), False, NOW)
        late = NOW + COLLECTION_STALE_AFTER
        self.assertEqual(section_state(orange, "LC195", now=late).reason, "stale")
        self.assertIsNone(section_state(orange, "LC195", now=late).level)
        recovered = ok(synthetic_bulletin(("LC195", 2), retrieved_at=late), late)
        self.assertEqual(section_state(recovered, "LC195", now=late).level, VigilanceLevel.YELLOW)

    def test_synthetic_old_bulletin_is_never_shown(self):
        # The collection is fresh but the source keeps serving an old bulletin.
        late = PUBLISHED + BULLETIN_STALE_AFTER
        for value in (1, 4):
            collection = ok(synthetic_bulletin(("LC195", value), retrieved_at=late), late)
            state = section_state(collection, "LC195", now=late)
            self.assertEqual((state.level, state.reason), (None, "bulletin_stale"))

    def test_synthetic_adapter_reasons_pass_through(self):
        future = synthetic_bulletin(("LC195", 1), published="2026-12-16T18:00:00+00:00")
        self.assertEqual(section_state(ok(future), "LC195", now=NOW).reason, "bulletin_in_future")
        invalid = synthetic_bulletin(("LC195", 5))
        self.assertEqual(section_state(ok(invalid), "LC195", now=NOW).reason, "invalid_level")
        undated = synthetic_bulletin(("LC195", 1), published=None)
        self.assertEqual(section_state(ok(undated), "LC195", now=NOW).reason, "bulletin_undated")

    def test_state_has_no_truth_value(self):
        state = section_state(ok(real_bulletin()), "LC195", now=NOW)
        with self.assertRaises(TypeError):
            bool(state)


def _state(level):
    return SectionState(level, "official" if level else "not_covered", None, None, None)


class HighestLevelTests(unittest.TestCase):
    def test_every_section_green(self):
        self.assertEqual(highest_level([_state(VigilanceLevel.GREEN)] * 2), (VigilanceLevel.GREEN, "official"))

    def test_warning_shown_even_with_an_unknown_section(self):
        states = [_state(VigilanceLevel.GREEN), _state(None), _state(VigilanceLevel.ORANGE)]
        self.assertEqual(highest_level(states), (VigilanceLevel.ORANGE, "official"))

    def test_green_never_shown_with_an_unknown_section(self):
        self.assertEqual(highest_level([_state(VigilanceLevel.GREEN), _state(None)]), (None, "section_unknown"))
        self.assertEqual(highest_level([_state(None)]), (None, "section_unknown"))

    def test_no_section(self):
        self.assertEqual(highest_level([]), (None, "no_section"))


class AttributeTests(unittest.TestCase):
    def test_level_names_follow_options(self):
        self.assertEqual([level_name(level) for level in VigilanceLevel], LEVEL_OPTIONS)
        self.assertIsNone(level_name(None))

    def test_attributes_never_expose_the_section_code(self):
        state = section_state(ok(real_bulletin()), "LC195", now=NOW)
        attributes = section_attributes(state, "Loire tourangelle", "LC195")
        self.assertEqual(attributes["section_name"], "Loire tourangelle")
        self.assertEqual(attributes["published_at"], "2026-12-16T14:55:45+00:00")
        self.assertEqual(attributes["official_url"], "https://www.vigicrues.gouv.fr/")
        self.assertNotIn("LC195", json.dumps(attributes))

    def test_synthetic_name_repeating_the_code_is_left_out(self):
        state = section_state(ok(synthetic_bulletin(("LC195", 2))), "LC195", now=NOW)
        for name in ("LC195", "Tronçon lc195"):
            attributes = section_attributes(state, name, "lc195")
            self.assertNotIn("section_name", attributes)
            self.assertNotIn("LC195", json.dumps(attributes).upper())

    def test_unknown_attributes_leave_out_missing_values(self):
        state = section_state(Collection(None, False, None), "LC195", now=NOW)
        self.assertEqual(set(section_attributes(state, None, "LC195")), {"reason", "official_url"})


if __name__ == "__main__":
    unittest.main()
