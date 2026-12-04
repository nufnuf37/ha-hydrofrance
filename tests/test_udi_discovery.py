"""Contract tests using pages captured from data.gouv.fr."""

import copy
import json
from pathlib import Path
import unittest
from unittest.mock import AsyncMock

from custom_components.hydrofrance.api.http import ApiResponseError
from custom_components.hydrofrance.api.udi import UDI_URL, discover_networks


class UdiDiscoveryTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        path = Path(__file__).parent / "fixtures" / "udi_tabular.json"
        self.responses = {item["name"]: item["response"] for item in json.loads(
            path.read_text(encoding="utf-8")
        )}
        self.http = AsyncMock()

    async def test_complete_multi_network_result(self):
        self.http.get.side_effect = [self.responses[f"udi-paris-{page}"] for page in range(1, 5)]
        result = await discover_networks(self.http, "75056", 2026, page_size=1)
        self.assertEqual(
            {link.network_code for link in result},
            {"075000221", "075000222", "075000225", "075000227"},
        )
        self.assertTrue(all(call.args[0] == UDI_URL for call in self.http.get.call_args_list))
        self.assertEqual(
            [call.args[1]["page"] for call in self.http.get.call_args_list], [1, 2, 3, 4]
        )

    async def test_empty_result_and_edition_change(self):
        self.http.get.side_effect = [
            self.responses["udi-00000-2026"],
            self.responses["udi-02421-2025"],
            self.responses["udi-02421-2026"],
        ]
        self.assertEqual(await discover_networks(self.http, "00000", 2026, page_size=1), ())
        old = await discover_networks(self.http, "02421", 2025, page_size=1)
        new = await discover_networks(self.http, "02421", 2026, page_size=1)
        self.assertEqual((old[0].network_code, new[0].network_code), ("002000226", "002001261"))
        self.assertEqual(new[0].supply_started_on.isoformat(), "2026-01-01")

    async def test_repeated_record_fails_instead_of_returning_partial_data(self):
        repeated = copy.deepcopy(self.responses["udi-paris-2"])
        repeated["data"] = self.responses["udi-paris-1"]["data"]
        self.http.get.side_effect = [self.responses["udi-paris-1"], repeated]
        with self.assertRaisesRegex(ApiResponseError, "repeated"):
            await discover_networks(self.http, "75056", 2026, page_size=1)

    async def test_missing_continuation_fails(self):
        incomplete = copy.deepcopy(self.responses["udi-paris-1"])
        incomplete["links"]["next"] = None
        self.http.get.return_value = incomplete
        with self.assertRaisesRegex(ApiResponseError, "Incomplete"):
            await discover_networks(self.http, "75056", 2026, page_size=1)
