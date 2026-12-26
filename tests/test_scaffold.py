"""Structural checks only; these tests do not exercise Home Assistant."""

import json
import re
import struct
import unittest
import zlib
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
COMPONENT = ROOT / "custom_components" / "hydrofrance"


class ScaffoldTests(unittest.TestCase):
    def test_manifest(self):
        manifest = json.loads((COMPONENT / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["domain"], COMPONENT.name)
        self.assertEqual(manifest["version"], "0.6.8")
        for key in ("documentation", "issue_tracker", "name", "codeowners"):
            self.assertTrue(manifest[key])
        self.assertEqual(manifest["iot_class"], "cloud_polling")
        if manifest.get("config_flow"):
            self.assertTrue((COMPONENT / "config_flow.py").is_file())

    def test_brand_images(self):
        """#259: local brand images (HA 2026.3+, HACS brands check).

        Square 8-bit RGBA PNG, valid chunks and CRC, transparent background and a
        drawing that touches the top and bottom edges (trimmed).
        """
        sizes = {"icon.png": 256, "icon@2x.png": 512, "logo.png": 256, "logo@2x.png": 512}
        brand = COMPONENT / "brand"
        for name, size in sizes.items():
            data = (brand / name).read_bytes()
            self.assertLess(len(data), 100_000, name)
            self.assertEqual(data[:8], b"\x89PNG\r\n\x1a\n", name)
            chunks, offset = [], 8
            while offset < len(data):
                length, kind = struct.unpack(">I4s", data[offset:offset + 8])
                body = data[offset + 8:offset + 8 + length]
                crc = struct.unpack(">I", data[offset + 8 + length:offset + 12 + length])[0]
                self.assertEqual(zlib.crc32(kind + body) & 0xFFFFFFFF, crc, name)
                chunks.append((kind, body))
                offset += 12 + length
            self.assertEqual((chunks[0][0], chunks[-1][0]), (b"IHDR", b"IEND"), name)
            header = struct.unpack(">IIBBBBB", chunks[0][1])
            self.assertEqual(header, (size, size, 8, 6, 0, 0, 0), name)
            raw = zlib.decompress(b"".join(body for kind, body in chunks if kind == b"IDAT"))
            stride = 1 + 4 * size
            self.assertEqual(len(raw), size * stride, name)
            self.assertTrue(all(raw[row * stride] == 0 for row in range(size)), name)  # filter none
            alpha = [raw[row * stride + 4 + 4 * col] for row in range(size) for col in range(size)]
            self.assertTrue({0, 255} <= set(alpha), name)  # transparent background, opaque drop
            visible = [index // size for index, value in enumerate(alpha) if value]
            self.assertEqual((min(visible), max(visible)), (0, size - 1), name)

    def test_changelog_documents_manifest_version(self):
        manifest = json.loads((COMPONENT / "manifest.json").read_text(encoding="utf-8"))
        changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
        first_section = re.search(r"(?m)^## (.+)$", changelog)
        self.assertIsNotNone(first_section)
        match = re.fullmatch(rf"{re.escape(manifest['version'])} [—-] (\d{{4}}-\d{{2}}-\d{{2}})", first_section.group(1).strip())
        self.assertIsNotNone(match, "la première section du CHANGELOG doit être la version du manifeste, datée")
        date.fromisoformat(match.group(1))

    def test_public_links_point_to_github(self):
        """Visitors cannot reach the Gitea instance: every public link goes to the GitHub mirror."""
        public = "https://github.com/nufnuf37/ha-hydrofrance"
        manifest = json.loads((COMPONENT / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["documentation"], public)
        self.assertEqual(manifest["issue_tracker"], f"{public}/issues")
        self.assertEqual(manifest["codeowners"], ["@nufnuf37"])
        blueprints = sorted((ROOT / "blueprints").rglob("*.yaml"))
        self.assertTrue(blueprints)
        for path in blueprints:
            relative = path.relative_to(ROOT).as_posix()
            source = re.search(r"(?m)^  source_url: (\S+)$", path.read_text(encoding="utf-8"))
            self.assertIsNotNone(source, relative)
            self.assertEqual(source.group(1), f"{public}/blob/main/{relative}")
        public_files = ("README.md", "CONTRIBUTING.md", "SECURITY.md", "hacs.json", ".github/ISSUE_TEMPLATE/config.yml")
        for name in public_files:
            text = (ROOT / name).read_text(encoding="utf-8")
            self.assertNotIn("nufnuf.net", text, name)
            for owner, repo in re.findall(r"github\.com/([\w.-]+)/([\w.-]+)", text):
                self.assertEqual((owner, repo), ("nufnuf37", "ha-hydrofrance"), name)
            for owner, repo in re.findall(r"owner=([\w.-]+)&repository=([\w.-]+)", text):
                self.assertEqual((owner, repo), ("nufnuf37", "ha-hydrofrance"), name)
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        for path in blueprints:
            encoded = f"{public}/blob/main/{path.relative_to(ROOT).as_posix()}".replace(":", "%3A").replace("/", "%2F")
            self.assertIn(f"blueprint_url={encoded}", readme, path.name)
        for path in (COMPONENT / "manifest.json", *blueprints):
            self.assertNotIn("nufnuf.net", path.read_text(encoding="utf-8"), path.name)

    def test_readme_images_exist(self):
        """Every image of the README is in the repository (HACS renders the README)."""
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        images = re.findall(r"!\[[^\]]*\]\(([^)]+)\)|<img src=\"([^\"]+)\"", readme)
        paths = [a or b for a, b in images if not (a or b).startswith("https://")]
        self.assertTrue(paths)
        for path in paths:
            self.assertTrue((ROOT / path).is_file(), path)
            self.assertLess((ROOT / path).stat().st_size, 500_000, path)

    def test_text_files_use_lf(self):
        """Text files are stored with LF, so a copy of a tag matches it byte for byte."""
        attributes = (ROOT / ".gitattributes").read_text(encoding="utf-8").splitlines()
        self.assertIn("* text=auto eol=lf", attributes)
        self.assertIn("*.png binary", attributes)
        suffixes = {".py", ".json", ".md", ".yaml", ".yml", ".toml", ".ini", ".txt", ".csv"}
        files = [p for p in ROOT.glob("*") if p.is_file() and p.suffix in suffixes]
        for folder in ("custom_components", "blueprints", "docs", "scripts", "tests"):
            files += [p for p in (ROOT / folder).rglob("*") if p.is_file() and p.suffix in suffixes and "__pycache__" not in p.parts]
        self.assertGreater(len(files), 100)
        crlf = [str(p.relative_to(ROOT)) for p in files if b"\r\n" in p.read_bytes()]
        self.assertEqual(crlf, [])

    def test_hacs_metadata(self):
        metadata = json.loads((ROOT / "hacs.json").read_text(encoding="utf-8"))
        self.assertEqual(metadata["name"], "HydroFrance")
        self.assertEqual([p.name for p in (ROOT / "custom_components").iterdir() if p.is_dir() and not p.name.startswith(".") and p.name != "__pycache__"], ["hydrofrance"])

    def test_hacs_local_validation(self):
        """Local stand-in for hacs/action, which refuses private repositories (#200).

        Simplified from hacs/integration at commit 79c9f2a (utils/validate.py and
        validate/*.py): hacs.json and integration manifest schemas, information file,
        content_in_root and manifest categories. Not checked here: the license SPDX
        identifier and the repository checks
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
        self.assertTrue((COMPONENT / "brand" / "icon.png").is_file())  # HACS "brands" check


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


class DiagnosticDefaultsTests(unittest.TestCase):
    def test_only_collection_diagnostics_are_disabled_by_default(self):
        """#246 lot B: source, freshness and last-collection diagnostics start disabled."""
        import ast

        disabled, diagnostic, bases = set(), set(), {}
        for path in sorted((ROOT / "custom_components" / "hydrofrance").rglob("*.py")):
            for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
                if not isinstance(node, ast.ClassDef):
                    continue
                bases[node.name] = {getattr(base, "id", None) for base in node.bases}
                for item in node.body:
                    if not (isinstance(item, ast.Assign) and len(item.targets) == 1
                            and isinstance(item.targets[0], ast.Name)):
                        continue
                    name = item.targets[0].id
                    if name == "_attr_entity_registry_enabled_default":
                        self.assertIs(getattr(item.value, "value", None), False, node.name)
                        disabled.add(node.name)
                    elif name == "_attr_entity_category" and getattr(item.value, "attr", None) == "DIAGNOSTIC":
                        diagnostic.add(node.name)
        self.assertEqual(disabled, {
            "SourceProblem", "RiverSourceProblem",
            "RestrictionLastSuccessSensor", "RestrictionSourceProblem", "RestrictionStaleProblem",
            "VigilanceLastSuccessSensor", "VigilanceSourceProblem", "VigilanceStaleProblem",
        })
        self.assertLessEqual(disabled, diagnostic)
        # The stale problems of stations inherit the default of their source problem.
        self.assertIn("SourceProblem", bases["StaleProblem"])
        self.assertIn("RiverSourceProblem", bases["RiverStaleProblem"])
        # Informative diagnostics stay enabled.
        for kept in ("ObservationDateSensor", "RiverObservationDateSensor",
                     "RiverZeroAltitudeSensor", "WaterResourceSensor"):
            self.assertIn(kept, diagnostic)
            self.assertNotIn(kept, disabled)


class TranslationTests(unittest.TestCase):
    def load(self, name):
        return json.loads((COMPONENT / name).read_text(encoding="utf-8"))

    def test_translations_share_the_keys_of_strings(self):
        strings = self.load("strings.json")
        self.assertEqual(strings, self.load("translations/en.json"))
        self.assertEqual(_keys(strings), _keys(self.load("translations/fr.json")))

    def test_interface_texts_never_cite_a_ticket(self):
        """A ticket number means nothing to a user and goes stale (#260)."""
        def texts(tree, path=""):
            if isinstance(tree, dict):
                for key, value in tree.items():
                    yield from texts(value, f"{path}.{key}")
            elif isinstance(tree, list):
                for index, value in enumerate(tree):
                    yield from texts(value, f"{path}[{index}]")
            elif isinstance(tree, str):
                yield path, tree
        for name in ("strings.json", "translations/en.json", "translations/fr.json"):
            for path, text in texts(self.load(name)):
                self.assertNotRegex(text, r"#\d", f"{name}{path}")

    def test_vigilance_step_describes_the_entities_it_creates(self):
        """The step no longer announces entities "in a later version": they exist since 0.5.0."""
        for name, phrases in (
            ("strings.json", ("Each followed section creates a \u201cFlood vigilance\u201d entity",
                              "\u201cHighest flood vigilance\u201d", "\u201cHydroFrance \u2014 vigilance crues\u201d blueprint")),
            ("translations/fr.json", ("Chaque tronçon suivi crée une entité « Vigilance crues »",
                                      "« Vigilance crues maximale »", "blueprint « HydroFrance \u2014 vigilance crues »")),
        ):
            data = self.load(name)
            for step in (data["config"]["step"]["vigilance_sections"],
                         data["config_subentries"]["vigilance"]["step"]["vigilance_sections"]):
                text = step["description"]
                self.assertNotIn("later version", text, name)
                self.assertNotIn("version ultérieure", text, name)
                for phrase in phrases:
                    self.assertIn(phrase, text, name)

    def test_restriction_names_spell_the_water_type_in_plain_words(self):
        """#246: one key per VigiEau water type, the code never appears in the name."""
        from custom_components.hydrofrance.api.vigieau import WATER_TYPES

        words = {
            "translations/fr.json": {"aep": "eau du robinet", "sup": "eau de surface", "sou": "eau souterraine"},
            "strings.json": {"aep": "tap water", "sup": "surface water", "sou": "groundwater"},
        }
        levels = {"translations/fr.json": "Niveau de restriction", "strings.json": "Restriction level"}
        for name, labels in words.items():
            sensors = self.load(name)["entity"]["sensor"]
            self.assertNotIn("restriction_permission", sensors)
            self.assertNotIn("restriction_zone_level", sensors)
            for kind in (code.lower() for code in WATER_TYPES):
                permission = sensors[f"restriction_permission_{kind}"]["name"]
                level = sensors[f"restriction_zone_level_{kind}"]["name"]
                with self.subTest(name=name, kind=kind):
                    self.assertEqual(permission, f"{{theme}} · {labels[kind]}")
                    self.assertEqual(level, f"{levels[name]} · {labels[kind]}")
                    self.assertNotIn("{water_type}", permission + level)
                    self.assertIsNone(re.search(r"\b(AEP|SUP|SOU)\b", permission + level))

    def test_configuration_flow_explains_the_codes(self):
        """#246: the codes stay, in brackets after the plain words."""
        fr = self.load("translations/fr.json")
        step = fr["config"]["step"]
        self.assertEqual(fr["config"]["step"]["user"]["menu_options"]["bss"], "Saisir le code d’un point d’eau (BSS)")
        self.assertEqual(step["bss"]["data"]["bss_id"], "Code du point d’eau (BSS)")
        self.assertEqual(step["udi"]["data"]["edition_year"], "Année des contrôles sanitaires")
        self.assertIn("année des contrôles sanitaires (fichier DIS)", step["udi"]["description"])
        self.assertIn("réseaux d’eau potable (UDI", step["udi_manual"]["data"]["network_codes"])
        options = fr["selector"]["vigieau_water_type"]["options"]
        self.assertTrue(options["aep"].startswith("Eau du robinet") and options["aep"].endswith("(AEP)"))
        self.assertTrue(options["sup"].startswith("Eau de surface") and options["sup"].endswith("(SUP)"))
        self.assertTrue(options["sou"].startswith("Eau souterraine") and options["sou"].endswith("(SOU)"))
        self.assertNotIn("millésime", json.dumps(fr["config"], ensure_ascii=False).lower())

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
