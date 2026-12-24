"""Structural checks only; these tests do not exercise Home Assistant."""

import json
import re
import unittest
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
COMPONENT = ROOT / "custom_components" / "hydrofrance"


class ScaffoldTests(unittest.TestCase):
    def test_manifest(self):
        manifest = json.loads((COMPONENT / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["domain"], COMPONENT.name)
        self.assertEqual(manifest["version"], "0.5.2")
        for key in ("documentation", "issue_tracker", "name", "codeowners"):
            self.assertTrue(manifest[key])
        self.assertEqual(manifest["iot_class"], "cloud_polling")
        if manifest.get("config_flow"):
            self.assertTrue((COMPONENT / "config_flow.py").is_file())

    def test_changelog_documents_manifest_version(self):
        manifest = json.loads((COMPONENT / "manifest.json").read_text(encoding="utf-8"))
        changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
        first_section = re.search(r"(?m)^## (.+)$", changelog)
        self.assertIsNotNone(first_section)
        match = re.fullmatch(rf"{re.escape(manifest['version'])} [—-] (\d{{4}}-\d{{2}}-\d{{2}})", first_section.group(1).strip())
        self.assertIsNotNone(match, "la première section du CHANGELOG doit être la version du manifeste, datée")
        date.fromisoformat(match.group(1))

    def test_hacs_metadata(self):
        metadata = json.loads((ROOT / "hacs.json").read_text(encoding="utf-8"))
        self.assertEqual(metadata["name"], "HydroFrance")
        self.assertEqual([p.name for p in (ROOT / "custom_components").iterdir() if p.is_dir() and not p.name.startswith(".") and p.name != "__pycache__"], ["hydrofrance"])

    def test_hacs_local_validation(self):
        """Local stand-in for hacs/action, which refuses private repositories (#200).

        Simplified from hacs/integration at commit 79c9f2a (utils/validate.py and
        validate/*.py): hacs.json and integration manifest schemas, information file,
        content_in_root and manifest categories. Not checked here: the license SPDX
        identifier, brand assets (no local brand/ folder) and the repository checks
        (description, topics, issues, archived, images), which run with hacs/action
        at publication (#93).
        """
        from urllib.parse import urlparse

        types = {"content_in_root": bool, "filename": str, "hacs": str, "hide_default_branch": bool,
                 "homeassistant": str, "persistent_directory": str, "render_readme": bool,
                 "zip_release": bool, "name": str}  # "country" needs HACS' LOCALE list: refused here
        metadata = json.loads((ROOT / "hacs.json").read_text(encoding="utf-8"))
        self.assertIn("name", metadata)
        self.assertLessEqual(set(metadata), set(types))
        for key, value in metadata.items():
            self.assertIsInstance(value, types[key], key)
        manifest_dir = ROOT if metadata.get("content_in_root") else COMPONENT
        self.assertTrue((manifest_dir / "manifest.json").is_file())
        manifest = json.loads((COMPONENT / "manifest.json").read_text(encoding="utf-8"))
        self.assertIsInstance(manifest["codeowners"], list)
        for key in ("documentation", "issue_tracker"):
            url = urlparse(manifest[key])
            self.assertIn(url.scheme, ("http", "https"), key)
            self.assertTrue(url.netloc, key)
        for key in ("domain", "name", "version"):
            self.assertIsInstance(manifest[key], str)
        self.assertRegex(manifest["version"], r"^v?\d+(\.\d+)*([.-]?[a-z]+\.?\d*)?$")
        if "categories" in manifest:
            categories = manifest["categories"]
            self.assertTrue(1 <= len(categories) <= 3 and len(set(categories)) == len(categories))
        information = {"readme", "readme.md", "info", "info.md"}
        self.assertTrue(any(p.name.lower() in information for p in ROOT.iterdir() if p.is_file()))
        self.assertTrue((ROOT / "LICENSE").is_file())


def _keys(tree, prefix=""):
    if not isinstance(tree, dict):
        return {prefix}
    return set().union(*(_keys(value, f"{prefix}/{key}") for key, value in tree.items())) | {prefix}


class DeviceInfoTests(unittest.TestCase):
    def test_device_infos_are_never_changed_after_construction(self):
        """#244: device infos are dataclasses from HA 2026.12; item assignment breaks in 2027.12."""
        import ast

        offenders = []
        for path in sorted((ROOT / "custom_components" / "hydrofrance").rglob("*.py")):
            tree = ast.parse(path.read_text(encoding="utf-8"))
            for function in ast.walk(tree):
                if not isinstance(function, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    continue
                infos = {
                    target.id
                    for node in ast.walk(function) if isinstance(node, ast.Assign)
                    and isinstance(node.value, ast.Call)
                    and getattr(node.value.func, "id", None) == "DeviceInfo"
                    for target in node.targets if isinstance(target, ast.Name)
                }
                for node in ast.walk(function):
                    targets = node.targets if isinstance(node, ast.Assign) else (
                        [node.target] if isinstance(node, ast.AugAssign) else [])
                    for target in targets:
                        if (isinstance(target, ast.Subscript) and isinstance(target.value, ast.Name)
                                and target.value.id in infos):
                            offenders.append(f"{path.name}:{node.lineno}")
        self.assertEqual(offenders, [])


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
