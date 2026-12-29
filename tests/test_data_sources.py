"""Offline checks for the source and licence registry."""
import importlib.util
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "hydrofrance_data_sources", ROOT / "custom_components/hydrofrance/data_sources.py",
)
data_sources = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(data_sources)


class DataSourcesTests(unittest.TestCase):
    def test_every_source_has_a_licence_and_an_https_page(self):
        described = data_sources.data_sources(data_sources._SOURCES)
        self.assertEqual(len(described), 8)
        for item in described:
            self.assertEqual(set(item), {"source", "licence", "url"})
            self.assertRegex(item["licence"], r"^(Licence Ouverte|ODbL)")
            self.assertTrue(item["url"].startswith("https://"))

    def test_cited_documents_come_before_the_open_licence(self):
        # The licence belongs to the DIS samples, not to the cited documents.
        cited, licensed = data_sources.DOCUMENTED_RESOURCE_ATTRIBUTION.split(" ; ")
        self.assertNotIn("Licence", cited)
        self.assertEqual(licensed, data_sources.DIS_ATTRIBUTION)


if __name__ == "__main__":
    unittest.main()
