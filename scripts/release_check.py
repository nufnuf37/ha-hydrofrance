"""Release checks and reproducible package (#97). Never writes to the repository.

Run by .gitea/workflows/release.yml, which creates the tag in a separate job.
"""
import argparse
import hashlib
import io
import json
import os
import re
import subprocess
import sys
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path, PurePosixPath

VERSION = re.compile(r"(?:0|[1-9][0-9]*)(?:\.(?:0|[1-9][0-9]*)){2}")
COMPONENT = "custom_components/hydrofrance"
BLUEPRINTS = "blueprints/automation/hydrofrance"
REQUIRED = tuple(f"{COMPONENT}/{name}" for name in (
    "__init__.py", "manifest.json", "strings.json", "translations/en.json", "translations/fr.json",
))
SUFFIXES = {".py", ".json", ".yaml", ".png"}
# Workflows that run on every push to main, without a path filter.
WORKFLOWS = ("scaffold.yml", "ha-tests.yml", "validate.yml")
PRIVATE = {
    "private address": re.compile(
        r"(?<![\d.])(?:10\.\d{1,3}|192\.168|172\.(?:1[6-9]|2\d|3[01]))\.\d{1,3}\.\d{1,3}(?![\d.])"),
    "email address": re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)*\.[A-Za-z]{2,}"),
    "private key": re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
}


class ReleaseError(Exception):
    """A check failed: no release."""


def git(*args: str) -> bytes:
    """Output of a read-only git command, in UTC: zip entries hold local times."""
    return subprocess.run(  # noqa: S603 - fixed program, no shell
        ["git", *args], check=True, stdout=subprocess.PIPE,  # noqa: S607
        env={**os.environ, "TZ": "UTC"},
    ).stdout


def succeeds(*args: str) -> bool:
    """Whether git answers yes (0) or no (1); any other code is an error."""
    code = subprocess.run(  # noqa: S603 - fixed program, no shell
        ["git", *args], check=False, stdout=subprocess.DEVNULL,  # noqa: S607
    ).returncode
    if code not in (0, 1):
        raise ReleaseError(f"git {args[0]} failed with code {code}")
    return code == 0


def check_version(version: str, manifest: str, changelog: str) -> None:
    """The requested version is the one of the manifest and of the latest changelog section."""
    if not VERSION.fullmatch(version):
        raise ReleaseError("Version must look like 1.2.3, without a leading v")
    found = json.loads(manifest).get("version")
    if found != version:
        raise ReleaseError(f"manifest.json has version {found}, not {version}")
    section = re.search(r"^## (.+)$", changelog, re.MULTILINE)
    title = section[1].strip() if section else "no section"
    if not re.fullmatch(rf"{re.escape(version)} — \d{{4}}-\d{{2}}-\d{{2}}", title):
        raise ReleaseError(f"The first section of CHANGELOG.md is '{title}', not {version} with its date")


def check_runs(payload: dict, commit: str) -> None:
    """The latest push run of each required workflow succeeded on this exact commit."""
    latest: dict[str, dict] = {}
    for run in payload["workflow_runs"]:
        name = run["path"].split("@", 1)[0].rsplit("/", 1)[-1]
        if (run["head_sha"], run["event"], run["head_branch"]) != (commit, "push", "main"):
            continue
        if name not in latest or run["id"] > latest[name]["id"]:
            latest[name] = run
    problems = []
    for name in WORKFLOWS:
        run = latest.get(name)
        state = "no run" if run is None else run.get("conclusion") or run["status"]
        if run is None or (run["status"], run.get("conclusion")) != ("completed", "success"):
            problems.append(f"{name}: {state}")
    if problems:
        raise ReleaseError("CI is not green on this commit: " + ", ".join(problems))


def fetch_runs(commit: str) -> dict:
    """Runs of this commit, read with the job token."""
    server = os.environ["GITHUB_API_URL"].rstrip("/")
    if not server.startswith(("https://", "http://")):
        raise ReleaseError("Unexpected API address")
    query = urllib.parse.urlencode({"head_sha": commit, "event": "push", "limit": 50})
    request = urllib.request.Request(  # noqa: S310 - scheme checked above
        f"{server}/repos/{os.environ['GITHUB_REPOSITORY']}/actions/runs?{query}",
        headers={"Authorization": f"token {os.environ['GITEA_TOKEN']}", "Accept": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=30) as response:  # noqa: S310 - scheme checked above
        return json.load(response)


def check_package(data: bytes, version: str) -> list[str]:
    """Only expected files, with no private data. Returns their names."""
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        names = [name for name in archive.namelist() if not name.endswith("/")]
        contents = {name: archive.read(name) for name in names}
    if missing := [name for name in REQUIRED if name not in contents]:
        raise ReleaseError(f"Missing from the package: {', '.join(missing)}")
    if not any(name.startswith(f"{BLUEPRINTS}/") for name in names):
        raise ReleaseError("No blueprint in the package")
    for name, content in contents.items():
        path = PurePosixPath(name)
        if (not name.startswith((f"{COMPONENT}/", f"{BLUEPRINTS}/")) or ".." in path.parts
                or path.suffix not in SUFFIXES):
            raise ReleaseError(f"Unexpected file in the package: {name}")
        if path.suffix == ".png":
            continue
        text = content.decode("utf-8")
        for label, pattern in PRIVATE.items():
            if pattern.search(text):
                # The value itself stays out of the log.
                raise ReleaseError(f"Possible {label} in {name}")
    if json.loads(contents[f"{COMPONENT}/manifest.json"])["version"] != version:
        raise ReleaseError("The packaged manifest has another version")
    return names


def build_package(commit: str) -> bytes:
    """Same commit, same bytes: UTC times and no compression."""
    return git("archive", "--format=zip", "-0", commit, COMPONENT, BLUEPRINTS)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("version")
    parser.add_argument("--output", type=Path, default=Path("release"))
    parser.add_argument("--skip-ci", action="store_true", help="local trial: do not read the CI runs")
    args = parser.parse_args()
    version = args.version
    try:
        if not VERSION.fullmatch(version):
            raise ReleaseError("Version must look like 1.2.3, without a leading v")
        commit = git("rev-parse", "HEAD").decode().strip()
        if not succeeds("merge-base", "--is-ancestor", commit, "refs/remotes/origin/main"):
            raise ReleaseError("This commit is not on main")
        if succeeds("show-ref", "--verify", "--quiet", f"refs/tags/v{version}"):
            raise ReleaseError(f"Tag v{version} already exists")
        check_version(
            version,
            git("show", f"{commit}:{COMPONENT}/manifest.json").decode("utf-8"),
            git("show", f"{commit}:CHANGELOG.md").decode("utf-8"),
        )
        if not args.skip_ci:
            check_runs(fetch_runs(commit), commit)
        package = build_package(commit)
        names = check_package(package, version)
    except ReleaseError as error:
        print(f"REFUSED: {error}", file=sys.stderr)
        return 1
    digest = hashlib.sha256(package).hexdigest()
    archive = f"hydrofrance-v{version}.zip"
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output / archive).write_bytes(package)
    (args.output / f"{archive}.sha256").write_bytes(f"{digest}  {archive}\n".encode())
    print("\n".join(names))
    print(f"OK: version {version}, commit {commit}, {len(names)} files, SHA-256 {digest}")
    print("CI: NOT CHECKED (--skip-ci)" if args.skip_ci else f"CI: green ({', '.join(WORKFLOWS)})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
