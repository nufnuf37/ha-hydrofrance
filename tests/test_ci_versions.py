"""CI uses one Python version and declares each tool version once (#202)."""

from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]
WORKFLOWS = sorted((ROOT / ".github" / "workflows").glob("*.yml"))
PYTHON = "3.14"
TOOLS = ("ruff", "mypy", "coverage")


class CiVersionTests(unittest.TestCase):
    def test_every_workflow_uses_the_same_python(self):
        self.assertTrue(WORKFLOWS)
        for workflow in WORKFLOWS:
            text = workflow.read_text(encoding="utf-8")
            for version in re.findall(r"python-version:\s*'?\"?([0-9.]+)", text):
                with self.subTest(workflow=workflow.name):
                    self.assertEqual(version, PYTHON)

    def test_mypy_targets_the_ci_python(self):
        text = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
        self.assertIn(f'python_version = "{PYTHON}"', text)

    def test_tool_versions_live_only_in_requirements_dev(self):
        pins = (ROOT / "requirements-dev.txt").read_text(encoding="utf-8").split()
        self.assertEqual(sorted(pin.split("==")[0] for pin in pins), sorted(TOOLS))
        self.assertTrue(all("==" in pin for pin in pins))
        pinned = re.compile(r"\b(?:%s)==" % "|".join(TOOLS))
        for path in [*WORKFLOWS, *(ROOT / "docs").rglob("*.md")]:
            with self.subTest(path=path.name):
                self.assertIsNone(pinned.search(path.read_text(encoding="utf-8")))
        scaffold = (ROOT / ".github" / "workflows" / "scaffold.yml").read_text(encoding="utf-8")
        self.assertIn("pip install -r requirements-dev.txt", scaffold)

    def test_referenced_requirement_files_exist(self):
        for workflow in WORKFLOWS:
            text = workflow.read_text(encoding="utf-8")
            for name in re.findall(r"[\w./-]*requirements[\w./-]*\.txt", text):
                with self.subTest(workflow=workflow.name, file=name):
                    self.assertTrue((ROOT / name).is_file())


if __name__ == "__main__":
    unittest.main()
