"""CI uses one Python version and declares each tool version once (#202)."""

import re
import tomllib
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# CI on Gitea Actions; the GitHub mirror must not run anything.
WORKFLOW_DIR = ROOT / ".gitea" / "workflows"
GITHUB_WORKFLOW_DIR = ROOT / ".github" / "workflows"
WORKFLOWS = sorted([*WORKFLOW_DIR.glob("*.yml"), *WORKFLOW_DIR.glob("*.yaml")])
PYTHON = "3.14"
TOOLS = ("coverage", "mypy", "ruff")
PIN = re.compile(r"^([a-z0-9_-]+)==([0-9]+(?:\.[0-9]+)*)$")
TOOL_PIN = re.compile(rf"\b(?:{'|'.join(TOOLS)})\s*(?:\[[^\]]*\])?\s*==", re.IGNORECASE)


def _code_lines(path: Path) -> list[str]:
    """Lines without full-line comments: a commented step must not count."""
    lines = path.read_text(encoding="utf-8").splitlines()
    return [line for line in lines if not line.lstrip().startswith("#")]


class CiVersionTests(unittest.TestCase):
    def test_every_setup_python_step_uses_the_ci_python(self):
        self.assertTrue(WORKFLOWS)
        steps = 0
        for workflow in WORKFLOWS:
            lines = _code_lines(workflow)
            setups = sum("uses: actions/setup-python@" in line for line in lines)
            versions = [
                line.split(":", 1)[1].strip()
                for line in lines
                if line.strip().startswith("python-version:")
            ]
            steps += setups
            with self.subTest(workflow=workflow.name):
                # One literal version per setup-python step: no list, matrix or suffix.
                self.assertEqual(len(versions), setups)
                for version in versions:
                    self.assertIn(version, {PYTHON, f"'{PYTHON}'", f'"{PYTHON}"'})
        self.assertGreater(steps, 0)

    def test_github_mirror_has_no_workflow(self):
        mirrored = [*GITHUB_WORKFLOW_DIR.glob("*.yml"), *GITHUB_WORKFLOW_DIR.glob("*.yaml")]
        self.assertEqual(mirrored, [])
        for name in ("dependabot.yml", "dependabot.yaml"):
            self.assertFalse((ROOT / ".github" / name).exists())

    def test_jobs_only_target_the_dedicated_runner(self):
        # The instance-wide runner also serves `ubuntu-latest` (with the host Docker
        # socket): this repository must only use the labels of its own runner.
        for workflow in WORKFLOWS:
            for line in _code_lines(workflow):
                if line.strip().startswith("runs-on:"):
                    label = line.split(":", 1)[1].split("#", 1)[0].strip()
                    with self.subTest(workflow=workflow.name):
                        self.assertIn(label, {"hydrofrance", "ha-dev"})

    def test_mypy_targets_the_ci_python(self):
        config = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
        self.assertEqual(config["tool"]["mypy"]["python_version"], PYTHON)

    def test_ruff_rule_families_do_not_regress(self):
        lint = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["tool"]["ruff"]["lint"]
        self.assertLessEqual(
            {"E4", "E7", "E9", "F", "I", "UP", "B", "SIM", "ASYNC", "S"}, set(lint["select"])
        )
        ruff = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["tool"]["ruff"]
        # No ignore, extend-ignore or extend-per-file-ignores at either level.
        forbidden = {"ignore", "extend-ignore", "extend-per-file-ignores", "per-file-ignores"}
        self.assertFalse(forbidden & set(ruff))
        self.assertFalse((forbidden - {"per-file-ignores"}) & set(lint))
        # Only test assertions are exempt from the security rules.
        self.assertEqual(lint.get("per-file-ignores"), {"tests/**": ["S101"]})

    def test_mypy_checks_the_whole_component_with_home_assistant(self):
        # The scaffold job has no Home Assistant: the HA job types the whole package.
        steps = [line.strip() for line in _code_lines(WORKFLOW_DIR / "ha-tests.yml")]
        self.assertIn("- run: python -m pip install \"$(grep -E '^mypy=' requirements-dev.txt)\"", steps)
        self.assertIn("- run: python -m mypy custom_components/hydrofrance", steps)

    def test_ha_coverage_is_measured_with_a_threshold(self):
        workflow = (WORKFLOW_DIR / "ha-tests.yml").read_text(encoding="utf-8")
        self.assertRegex(workflow, r"(?<!\S)--cov(?!\S)")
        self.assertIn("--cov-config=.github/coverage-ha.toml", workflow)
        config = tomllib.loads((ROOT / ".github" / "coverage-ha.toml").read_text(encoding="utf-8"))
        self.assertEqual(config["tool"]["coverage"]["run"]["source"], ["custom_components/hydrofrance"])
        self.assertGreaterEqual(config["tool"]["coverage"]["report"]["fail_under"], 75)

    def test_requirements_dev_pins_each_tool_exactly(self):
        lines = [
            line.split("#", 1)[0].strip()
            for line in (ROOT / "requirements-dev.txt").read_text(encoding="utf-8").splitlines()
        ]
        pins = [line for line in lines if line]
        names = []
        for pin in pins:
            with self.subTest(pin=pin):
                match = PIN.match(pin)
                self.assertIsNotNone(match)
                names.append(match.group(1))
        self.assertEqual(sorted(names), list(TOOLS))

    def test_tool_versions_live_only_in_requirements_dev(self):
        for path in [*WORKFLOWS, *(ROOT / "docs").rglob("*.md")]:
            with self.subTest(path=path.name):
                self.assertIsNone(TOOL_PIN.search(path.read_text(encoding="utf-8")))
        scaffold = _code_lines(WORKFLOW_DIR / "scaffold.yml")
        self.assertTrue(any(
            line.strip() == "- run: python -m pip install -r requirements-dev.txt" for line in scaffold
        ))

    def test_referenced_requirement_files_exist(self):
        for workflow in WORKFLOWS:
            for line in _code_lines(workflow):
                for name in re.findall(r"(?<![\w$.{/-])([\w./-]+\.txt)\b", line):
                    with self.subTest(workflow=workflow.name, file=name):
                        self.assertTrue((ROOT / name).is_file())


if __name__ == "__main__":
    unittest.main()
