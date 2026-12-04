"""Offline registry validation and identifier preservation."""

import json
import unittest
from datetime import date

from custom_components.hydrofrance.udi_registry import load_registry_edition


class RegistryTests(unittest.TestCase):
    def setUp(self):
        self.payload = {
            "schema_version": 1,
            "commune": "2A004",
            "published_on": "2026-12-05",
            "licence": "etalab-2.0",
            "network_ids": ["000000001", "000000002"],
        }

    def test_import_preserves_codes_and_edition(self):
        edition = load_registry_edition(json.dumps(self.payload))
        self.assertEqual(edition.commune, "2A004")
        self.assertEqual(edition.network_ids, ("000000001", "000000002"))
        self.assertEqual(edition.published_on, date(2026, 12, 5))

    def test_invalid_or_private_fields_are_rejected(self):
        for changes in (
            {"schema_version": True}, {"schema_version": 2}, {"licence": []},
            {"licence": "unknown"}, {"commune": 1001},
            {"network_ids": ["000000001", "000000001"]}, {"network_ids": [1]},
            {"published_on": "2026-02-29"}, {"coordinates": [0, 0]},
        ):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                load_registry_edition(json.dumps(self.payload | changes))

    def test_invalid_and_oversized_json(self):
        for document in ("{", " " * 256_001):
            with self.subTest(length=len(document)), self.assertRaises(ValueError):
                load_registry_edition(document)
