"""Offline checks for dated resource evidence."""

from datetime import date
import unittest

from custom_components.hydrofrance.resource_evidence import (
    MONTSOURIS,
    PARIS_NETWORK,
    PARIS_SAMPLE_DATE,
    VOULZIE_CHAMPIGNY,
    documented_resources,
    manual_resource_codes,
)
from custom_components.hydrofrance.sise_upstream import UpstreamObservation


class ResourceEvidenceTest(unittest.TestCase):
    def test_requires_matching_day_network_and_reservoir(self):
        for network, upstream, day in (
            (PARIS_NETWORK, MONTSOURIS, date(2026, 1, 28)),
            (PARIS_NETWORK, "075000212", PARIS_SAMPLE_DATE),
            ("075000222", MONTSOURIS, PARIS_SAMPLE_DATE),
        ):
            with self.subTest(network=network, upstream=upstream, day=day):
                row = UpstreamObservation(network, upstream, "fixture", day, 100)
                self.assertEqual(documented_resources(network, day, (row,)), {})
        self.assertEqual(documented_resources(PARIS_NETWORK, PARIS_SAMPLE_DATE, ()), {})
        row = UpstreamObservation(PARIS_NETWORK, MONTSOURIS, "fixture", PARIS_SAMPLE_DATE, None)
        self.assertEqual(
            list(documented_resources(PARIS_NETWORK, PARIS_SAMPLE_DATE, (row,))),
            [VOULZIE_CHAMPIGNY],
        )

    def test_manual_codes_deduplicate_and_reject_free_text(self):
        self.assertEqual(manual_resource_codes("local-1, local_2, LOCAL-1"), ["LOCAL-1", "LOCAL_2"])
        for value in ("", "48.5, 2.2", "a" * 33, ",".join(map(str, range(11)))):
            with self.subTest(value=value), self.assertRaises(ValueError):
                manual_resource_codes(value)

