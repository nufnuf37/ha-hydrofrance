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

    def test_hacs_local_validation(self):
        """Local stand-in for hacs/action, which refuses private repositories (#200).

        Mirrors HACS_MANIFEST_JSON_SCHEMA and INTEGRATION_MANIFEST_JSON_SCHEMA of
        hacs/integration (custom_components/hacs/utils/validate.py, commit 79c9f2a).
        Repository checks (description, topics, issues, brands, archived) need the
        public GitHub repository and run with hacs/action at publication (#93).
        """
        types = {"content_in_root": bool, "country": (str, list), "filename": str, "hacs": str,
                 "hide_default_branch": bool, "homeassistant": str, "persistent_directory": str,
                 "render_readme": bool, "zip_release": bool, "name": str}
        metadata = json.loads((ROOT / "hacs.json").read_text(encoding="utf-8"))
        self.assertLessEqual(set(metadata), set(types))
        for key, value in metadata.items():
            self.assertIsInstance(value, types[key], key)
        self.assertRegex(metadata.get("homeassistant", "0.0.0"), r"^\d{4}\.\d{1,2}\.\d+$")
        manifest = json.loads((COMPONENT / "manifest.json").read_text(encoding="utf-8"))
        self.assertIsInstance(manifest["codeowners"], list)
        for key in ("documentation", "issue_tracker"):
            self.assertRegex(manifest[key], r"^https://")
        for key in ("domain", "name", "version"):
            self.assertIsInstance(manifest[key], str)
        self.assertRegex(manifest["version"], r"^\d+\.\d+\.\d+$")
        for name in ("README.md", "LICENSE"):  # HACS "information" and "license" checks
            self.assertTrue((ROOT / name).is_file(), name)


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
