"""Offline checks for attribution and date boundaries."""

import unittest
from datetime import date

from custom_components.hydrofrance.provenance import (
    Evidence,
    EvidenceKind,
    EvidenceStatus,
    assess_link,
)


class ProvenanceTests(unittest.TestCase):
    def setUp(self):
        self.day = date(2026, 12, 5)

    def test_expired_evidence_is_excluded_on_end_date(self):
        evidence = Evidence("DIS", EvidenceKind.OFFICIAL, self.day, True,
                            valid_until=self.day)
        self.assertEqual(assess_link([evidence], self.day), (EvidenceStatus.UNKNOWN, ()))

    def test_start_date_is_included_and_geography_keeps_its_kind(self):
        evidence = Evidence("BDLISA", EvidenceKind.GEOGRAPHIC_INDICATION,
                            self.day, True, valid_from=self.day)
        self.assertEqual(
            assess_link([evidence], self.day), (EvidenceStatus.SUPPORTED, (evidence,))
        )
        self.assertEqual(evidence.kind, EvidenceKind.GEOGRAPHIC_INDICATION)

    def test_conflict_retains_both_sources(self):
        official = Evidence("DIS", EvidenceKind.OFFICIAL, self.day, True)
        manual = Evidence("User", EvidenceKind.USER_DECLARATION, self.day, False)
        self.assertEqual(
            assess_link([official, manual], self.day),
            (EvidenceStatus.CONFLICT, (official, manual)),
        )

    def test_invalid_period_and_unknown_assertion(self):
        with self.assertRaises(ValueError):
            Evidence("DIS", EvidenceKind.OFFICIAL, self.day, True,
                     valid_from=self.day, valid_until=self.day)
        with self.assertRaises(ValueError):
            Evidence("DIS", EvidenceKind.UNKNOWN, self.day, True)
