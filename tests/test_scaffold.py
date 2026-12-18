"""Structural checks only; these tests do not exercise Home Assistant."""

import json
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
COMPONENT = ROOT / "custom_components" / "hydrofrance"


class ScaffoldTests(unittest.TestCase):
    def test_manifest(self):
        manifest = json.loads((COMPONENT / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["domain"], COMPONENT.name)
        self.assertEqual(manifest["version"], "0.0.1")
        for key in ("documentation", "issue_tracker", "name", "codeowners"):
            self.assertTrue(manifest[key])
        self.assertEqual(manifest["iot_class"], "cloud_polling")
        if manifest.get("config_flow"):
            self.assertTrue((COMPONENT / "config_flow.py").is_file())

    def test_hacs_metadata(self):
        metadata = json.loads((ROOT / "hacs.json").read_text(encoding="utf-8"))
        self.assertEqual(metadata["name"], "HydroFrance")
        self.assertEqual([p.name for p in (ROOT / "custom_components").iterdir() if p.is_dir() and not p.name.startswith(".") and p.name != "__pycache__"], ["hydrofrance"])


def _keys(tree, prefix=""):
    if not isinstance(tree, dict):
        return {prefix}
    return set().union(*(_keys(value, f"{prefix}/{key}") for key, value in tree.items())) | {prefix}


class TranslationTests(unittest.TestCase):
    def load(self, name):
        return json.loads((COMPONENT / name).read_text(encoding="utf-8"))

    def test_translations_share_the_keys_of_strings(self):
        strings = self.load("strings.json")
        self.assertEqual(strings, self.load("translations/en.json"))
        self.assertEqual(_keys(strings), _keys(self.load("translations/fr.json")))

    def test_water_use_profile_strings(self):
        from custom_components.hydrofrance.api.vigieau import PROFILES, WATER_TYPES

        strings = self.load("strings.json")
        selector = strings["selector"]
        self.assertEqual(set(selector["vigieau_profile"]["options"]), set(PROFILES))
        self.assertEqual(set(selector["vigieau_water_type"]["options"]), {kind.lower() for kind in WATER_TYPES})
        self.assertEqual(set(selector["vigieau_point_source"]["options"]), {"commune_centre", "home"})
        subentry = strings["config_subentries"]["restrictions"]
        self.assertEqual(subentry["step"], {
            key: value for key, value in strings["config"]["step"].items() if key.startswith("restrictions_")
        })
        self.assertIn("{in_force}", subentry["step"]["restrictions_themes"]["description"])
        for step in ("location_commune", "location_home"):
            self.assertIn("API Géo", strings["config"]["step"][step]["description"])
        self.assertIn("api.vigieau.gouv.fr", subentry["step"]["restrictions_point"]["description"])
