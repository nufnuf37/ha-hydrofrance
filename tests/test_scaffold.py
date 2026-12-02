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
