"""GitHub release (#97): same tag on both sides, clean notes, nothing published by default."""

import io
import os
import sys
import unittest
import urllib.error
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import github_release as github  # noqa: E402
from release_check import ReleaseError  # noqa: E402

SHA = "a" * 40
CHANGELOG = """# Journal

## 1.3.0 — 2026-12-30

- pluie (#61 à #65)

## 1.2.0 — 2026-12-29

- débit (#242), nappe (#240, #241)

## 1.1.0 — 2026-12-28

- ancien
"""
RELEASE = {"tag_name": "v1.3.0", "name": "HydroFrance 1.3.0", "body": "x"}


class NotesTests(unittest.TestCase):
    def test_versions_never_released_are_included(self):
        text = github.notes(CHANGELOG, "1.3.0", "1.1.0")
        self.assertIn("- pluie\n", text)
        self.assertIn("## 1.2.0", text)
        self.assertIn("- débit, nappe\n", text)
        self.assertNotIn("ancien", text)

    def test_only_this_version_otherwise(self):
        for previous in ("1.2.0", None):
            with self.subTest(previous=previous):
                self.assertNotIn("1.2.0", github.notes(CHANGELOG, "1.3.0", previous))

    def test_versions_are_compared_as_numbers(self):
        self.assertGreater(github.number("0.10.0"), github.number("0.9.9"))
        for version in ("v1.2.3", "1.2", "$(id)", "1.2.3-rc1", ""):
            with self.subTest(version=version), self.assertRaises(ReleaseError):
                github.number(version)

    def test_refused_notes(self):
        with self.assertRaises(ReleaseError):
            github.notes(CHANGELOG, "1.4.0", "1.1.0")
        with self.assertRaisesRegex(ReleaseError, "#61"):
            github.notes(CHANGELOG.replace("(#61 à #65)", "voir #61"), "1.3.0", "1.2.0")

    def test_latest_real_section_gives_clean_notes(self):
        text = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
        latest = github.HEADING.search(text)[1]
        self.assertIn(latest, github.notes(text, latest, None))


class MirrorTests(unittest.TestCase):
    def test_same_tag(self):
        github.check_mirror("v1.3.0", SHA, {"object": {"sha": SHA}})

    def test_missing_or_different_tag_refuses(self):
        for remote in (None, {"object": {"sha": "b" * 40}}):
            with self.subTest(remote=remote), self.assertRaises(ReleaseError):
                github.check_mirror("v1.3.0", SHA, remote)


class ApiTests(unittest.TestCase):
    def answer(self, code, **kwargs):
        error = urllib.error.HTTPError("https://example.org", code, "", {}, io.BytesIO())
        with mock.patch.object(github.urllib.request.OpenerDirector, "open", side_effect=error):
            return github.github("/x", **kwargs)

    def test_only_a_missing_read_is_accepted(self):
        self.assertIsNone(self.answer(404))
        for code, kwargs in ((403, {}), (500, {}), (302, {}), (404, {"payload": {}}), (422, {"payload": {}})):
            with self.subTest(code=code), self.assertRaises(ReleaseError):
                self.answer(code, **kwargs)

    def test_redirects_are_not_followed(self):
        self.assertIsNone(github.NoRedirect().redirect_request(None, None, 302, "", {}, "https://example.org"))


class PrepareTests(unittest.TestCase):
    def prepare(self, release=None, latest="v1.2.0"):
        answers = {"/git/ref/tags/v1.3.0": {"object": {"sha": SHA}}, "/releases/tags/v1.3.0": release,
                   "/releases/latest": {"tag_name": latest}}

        def git(*args):
            if args[0] == "rev-parse":
                return SHA.encode()
            return (CHANGELOG if args[1].endswith("CHANGELOG.md") else '{"version": "1.3.0"}').encode()

        with (mock.patch.object(github, "git", git), mock.patch.object(github, "succeeds", return_value=True),
              mock.patch.object(github, "github", answers.__getitem__), redirect_stdout(io.StringIO())):
            return github.prepare("1.3.0", skip_ci=True)

    def test_ready(self):
        self.assertEqual(self.prepare()["tag_name"], "v1.3.0")

    def test_existing_or_later_release_refuses(self):
        for changes in ({"release": {}}, {"latest": "v1.3.0"}, {"latest": "v1.10.0"}):
            with self.subTest(changes=changes), self.assertRaises(ReleaseError):
                self.prepare(**changes)


class MainTests(unittest.TestCase):
    def launch(self, *options, token=""):
        calls = mock.Mock(return_value={"html_url": "url"})
        output = io.StringIO()
        with (mock.patch.object(sys, "argv", ["x", "1.3.0", *options]),
              mock.patch.dict(os.environ, {"MIRROR_RELEASE_TOKEN": token}),
              mock.patch.object(github, "prepare", return_value=RELEASE),
              mock.patch.object(github, "github", calls), redirect_stdout(output), redirect_stderr(output)):
            code = github.main()
        if token:
            self.assertNotIn(token, output.getvalue())
        return code, calls

    def test_simulation_by_default(self):
        code, calls = self.launch(token="secret")  # noqa: S106 - fake value
        self.assertEqual(code, 0)
        calls.assert_not_called()

    def test_publication(self):
        code, calls = self.launch("--publish", token="secret")  # noqa: S106 - fake value
        self.assertEqual(code, 0)
        calls.assert_called_once_with("/releases", "secret", RELEASE)

    def test_publication_needs_the_token_and_the_ci(self):
        for options, token in ((["--publish"], ""), (["--publish", "--skip-ci"], "secret")):
            with self.subTest(options=options):
                code, calls = self.launch(*options, token=token)
                self.assertEqual(code, 1)
                calls.assert_not_called()


class WorkflowTests(unittest.TestCase):
    TEXT = (ROOT / ".gitea" / "workflows" / "github-release.yml").read_text(encoding="utf-8")

    def test_manual_and_simulated_by_default(self):
        triggers = self.TEXT.split("\non:\n", 1)[1].split("\npermissions:", 1)[0]
        self.assertEqual([line for line in triggers.splitlines() if line[2:3] != " "], ["  workflow_dispatch:"])
        self.assertRegex(triggers, r"simulation:\n(?: {8}.*\n)*? {8}default: true")

    def test_only_the_publish_job_has_the_github_token(self):
        check, publish = self.TEXT.split("\n  publish:\n")
        self.assertNotIn("MIRROR_RELEASE_TOKEN", check)
        self.assertNotIn("--publish", check)
        self.assertIn("needs: check", publish)
        self.assertIn("format('{0}', inputs.simulation) == 'false'", publish)
        self.assertNotIn(": write", self.TEXT)

    def test_inputs_never_reach_a_command(self):
        for line in self.TEXT.splitlines():
            if "${{" in line:
                self.assertRegex(line, r"^ {10}[A-Z_]+: \$\{\{ [\w.]+ \}\}$")


if __name__ == "__main__":
    unittest.main()
