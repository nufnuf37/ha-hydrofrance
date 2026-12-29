"""Release checks (#97): everything that must stop a release does."""

import copy
import io
import json
import sys
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import release_check as release  # noqa: E402

SHA = "a" * 40
MANIFEST = json.dumps({"version": "1.2.3"})
CHANGELOG = "# Journal\n\n## 1.2.3 — 2026-12-30\n\n- x\n\n## 1.2.2 — 2026-12-29\n"


def run(name, number, **changes):
    # Shape read on the real Gitea API, 2026-12-29.
    return {"id": number, "path": f"{name}@refs/heads/main", "event": "push", "head_sha": SHA,
            "head_branch": "main", "status": "completed", "conclusion": "success", **changes}


def green():
    return {"workflow_runs": [run(name, number) for number, name in enumerate(release.WORKFLOWS, 1)]}


def package(extra=None, without=()):
    files = {name: "{}" for name in release.REQUIRED}
    files[f"{release.COMPONENT}/manifest.json"] = MANIFEST
    files[f"{release.BLUEPRINTS}/one.yaml"] = "a: 1"
    files.update(extra or {})
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for name, content in files.items():
            if name not in without:
                archive.writestr(name, content)
    return buffer.getvalue()


class VersionTests(unittest.TestCase):
    def test_matching_version(self):
        release.check_version("1.2.3", MANIFEST, CHANGELOG)

    def test_refused_versions(self):
        for version in ("v1.2.3", "1.2", "1.2.3.4", "01.2.3", "1.2.3-rc1", "1.2.3\n", "", "$(id)", "1.2.2"):
            with self.subTest(version=version), self.assertRaises(release.ReleaseError):
                release.check_version(version, MANIFEST, CHANGELOG)

    def test_changelog_must_start_with_the_dated_version(self):
        for changelog in ("", "## En développement\n" + CHANGELOG, "## 1.2.3\n", CHANGELOG.replace("1.2.3", "1.2.30")):
            with self.subTest(changelog=changelog), self.assertRaises(release.ReleaseError):
                release.check_version("1.2.3", MANIFEST, changelog)


class CiTests(unittest.TestCase):
    def test_green_commit(self):
        release.check_runs(green(), SHA)

    def test_a_missing_or_unfinished_run_refuses(self):
        for changes in ({"conclusion": "failure"}, {"conclusion": "cancelled"}, {"conclusion": "skipped"},
                        {"status": "in_progress", "conclusion": None}, {"head_sha": "b" * 40},
                        {"event": "pull_request"}, {"head_branch": "dev/x"}):
            payload = copy.deepcopy(green())
            payload["workflow_runs"][1].update(changes)
            with self.subTest(changes=changes), self.assertRaisesRegex(release.ReleaseError, "ha-tests.yml"):
                release.check_runs(payload, SHA)
        with self.assertRaises(release.ReleaseError):
            release.check_runs({"workflow_runs": []}, SHA)

    def test_only_the_latest_run_counts(self):
        name = release.WORKFLOWS[0]
        payload = green()
        payload["workflow_runs"].insert(0, run(name, 0, conclusion="failure"))
        release.check_runs(payload, SHA)
        payload["workflow_runs"].append(run(name, 99, conclusion="failure"))
        with self.assertRaises(release.ReleaseError):
            release.check_runs(payload, SHA)

    def test_required_workflows_run_on_every_push_to_main(self):
        for name in release.WORKFLOWS:
            text = (ROOT / ".gitea" / "workflows" / name).read_text(encoding="utf-8")
            with self.subTest(name=name):
                self.assertRegex(text, r"(?m)^  push:\n    branches: .*\bmain\b")
                self.assertNotIn("paths:", text)


class PackageTests(unittest.TestCase):
    def test_expected_package(self):
        self.assertIn(f"{release.COMPONENT}/manifest.json", release.check_package(package(), "1.2.3"))

    def test_unexpected_content_is_refused(self):
        inside = f"{release.COMPONENT}/x.py"
        # Built in pieces: this public file must hold no address either.
        address, mail = ".".join(("192", "168", "1", "2")), "@".join(("someone", "example.org"))
        for extra in ({"README.md": ""}, {f"{release.COMPONENT}/home.db": ""}, {f"{release.COMPONENT}/../x.py": ""},
                      {inside: f"HOST = '{address}'"}, {inside: f"# {mail}"},
                      {inside: "-----BEGIN " + "PRIVATE KEY-----"}):
            with self.subTest(extra=extra), self.assertRaises(release.ReleaseError) as caught:
                release.check_package(package(extra), "1.2.3")
            self.assertNotIn(address, str(caught.exception))
            self.assertNotIn(mail, str(caught.exception))

    def test_incomplete_package_is_refused(self):
        for name in (*release.REQUIRED, f"{release.BLUEPRINTS}/one.yaml"):
            with self.subTest(name=name), self.assertRaises(release.ReleaseError):
                release.check_package(package(without=(name,)), "1.2.3")
        with self.assertRaises(release.ReleaseError):
            release.check_package(package(), "1.2.4")


class WorkflowTests(unittest.TestCase):
    TEXT = (ROOT / ".gitea" / "workflows" / "release.yml").read_text(encoding="utf-8")

    def test_manual_and_simulated_by_default(self):
        triggers = self.TEXT.split("\non:\n", 1)[1].split("\npermissions:", 1)[0]
        self.assertEqual([line for line in triggers.splitlines() if line[2:3] != " "], ["  workflow_dispatch:"])
        self.assertRegex(triggers, r"simulation:\n(?: {8}.*\n)*? {8}default: true")

    def test_only_the_tag_job_can_write(self):
        check, tag = self.TEXT.split("\n  tag:\n")
        self.assertNotIn(": write", check)
        self.assertEqual(tag.count(": write"), 1)
        self.assertIn("needs: check", tag)
        self.assertIn("format('{0}', inputs.simulation) == 'false'", tag)
        self.assertNotIn("scripts/", tag)
        self.assertNotRegex(tag, r"git push.*(?:--force|\s-f\b|\s\+)")

    def test_inputs_never_reach_a_command(self):
        for line in self.TEXT.splitlines():
            if "${{" in line:
                self.assertRegex(line, r"^ {10}[A-Z_]+: \$\{\{ [\w.]+ \}\}$")


if __name__ == "__main__":
    unittest.main()
