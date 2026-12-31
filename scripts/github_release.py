"""Create the GitHub release of an existing tag (#97). Never creates or moves a tag.

Run by .gitea/workflows/github-release.yml. The push mirror copies commits and tags, not
releases, and HACS offers releases. Simulation by default: only --publish writes to GitHub.
"""
import argparse
import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.request

import release_check
from release_check import COMPONENT, VERSION, ReleaseError, git, succeeds

API = "https://api.github.com/repos/nufnuf37/ha-hydrofrance"
HEADING = re.compile(r"^## (\d+\.\d+\.\d+) — \d{4}-\d{2}-\d{2}$", re.MULTILINE)
# Gitea ticket numbers: on GitHub, "#61" would link to an unrelated ticket.
TICKETS = re.compile(r" ?\(#\d+(?:(?:, | et | à | )#\d+)*\)")


class NoRedirect(urllib.request.HTTPRedirectHandler):
    """Never send the token to another address."""

    def redirect_request(self, *args: object) -> None:
        return None


def github(path: str, token: str = "", payload: dict | None = None) -> dict | None:
    """Answer of the GitHub API, or None when it does not exist (404 on a read)."""
    headers = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28",
               "User-Agent": "hydrofrance-release"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    data = None if payload is None else json.dumps(payload).encode()
    request = urllib.request.Request(f"{API}{path}", data=data, headers=headers)  # noqa: S310 - constant https address
    try:
        with urllib.request.build_opener(NoRedirect).open(request, timeout=30) as response:
            return json.load(response)
    except urllib.error.HTTPError as error:
        if error.code == 404 and payload is None:
            return None
        raise ReleaseError(f"GitHub answered {error.code} on {path}") from error
    except (urllib.error.URLError, TimeoutError) as error:
        raise ReleaseError(f"GitHub is unreachable on {path}") from error


def number(version: str) -> tuple[int, ...]:
    """Comparable form of a version."""
    if not VERSION.fullmatch(version):
        raise ReleaseError(f"Unexpected version: {version!r}")
    return tuple(int(part) for part in version.split("."))


def notes(changelog: str, version: str, previous: str | None) -> str:
    """Changelog of this version, and of the versions never released since the previous one."""
    headings = list(HEADING.finditer(changelog))
    if version not in [heading[1] for heading in headings]:
        raise ReleaseError(f"CHANGELOG.md has no dated section for {version}")
    parts = []
    for heading in headings:
        found = number(heading[1])
        # Without any earlier release, only this version is described.
        if found == number(version) or (previous and number(previous) < found < number(version)):
            following = re.compile(r"^## ", re.MULTILINE).search(changelog, heading.end())
            parts.append(changelog[heading.start():following.start() if following else None].strip())
    text = TICKETS.sub("", "\n\n".join(parts))
    if left := re.search(r"(?<![\w&/])#\d+", text):
        raise ReleaseError(f"The notes still name a Gitea ticket: {left[0]}")
    return text + "\n"


def check_mirror(tag: str, local: str, remote: dict | None) -> None:
    """The mirror holds the same tag: otherwise GitHub would create one itself."""
    if remote is None:
        raise ReleaseError(f"{tag} is not on GitHub yet: wait for the mirror, then run again")
    if remote["object"]["sha"] != local:
        raise ReleaseError(f"{tag} is different on GitHub and on Gitea")


def prepare(version: str, skip_ci: bool) -> dict:
    """All the checks, then the release to create. Reads only."""
    number(version)
    tag = f"v{version}"
    if not succeeds("show-ref", "--verify", "--quiet", f"refs/tags/{tag}"):
        raise ReleaseError(f"{tag} does not exist: run the Release workflow first")
    local = git("rev-parse", f"refs/tags/{tag}").decode().strip()
    commit = git("rev-parse", f"refs/tags/{tag}^{{commit}}").decode().strip()
    if not succeeds("merge-base", "--is-ancestor", commit, "refs/remotes/origin/main"):
        raise ReleaseError(f"{tag} is not on main")
    # Read at the tag, not on main: this is what users install.
    changelog = git("show", f"{commit}:CHANGELOG.md").decode("utf-8")
    release_check.check_version(
        version, git("show", f"{commit}:{COMPONENT}/manifest.json").decode("utf-8"), changelog)
    if not skip_ci:
        release_check.check_runs(release_check.fetch_runs(commit), commit)
    check_mirror(tag, local, github(f"/git/ref/tags/{tag}"))
    if github(f"/releases/tags/{tag}") is not None:
        raise ReleaseError(f"The GitHub release {tag} already exists")
    latest = github("/releases/latest")
    previous = latest["tag_name"].removeprefix("v") if latest else None
    if previous and number(previous) >= number(version):
        raise ReleaseError(f"GitHub already has a later release: {previous}")
    print(f"OK: {tag}, commit {commit}, same tag on GitHub, previous release: {previous}")
    return {"tag_name": tag, "name": f"HydroFrance {version}", "draft": False, "prerelease": False,
            "body": notes(changelog, version, previous)}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("version")
    parser.add_argument("--publish", action="store_true", help="create the release (default: simulation)")
    parser.add_argument("--skip-ci", action="store_true", help="local trial: do not read the CI runs")
    args = parser.parse_args()
    try:
        if args.publish and args.skip_ci:
            raise ReleaseError("--skip-ci is for simulations only")
        token = os.environ.get("MIRROR_RELEASE_TOKEN", "")
        if args.publish and not token:
            raise ReleaseError("The MIRROR_RELEASE_TOKEN secret is missing")
        release = prepare(args.version, args.skip_ci)
        print(f"\n{release['name']}\n\n{release['body']}")
        if not args.publish:
            print("SIMULATION: nothing was published")
            return 0
        created = github("/releases", token, release)
    except (ReleaseError, subprocess.CalledProcessError) as error:
        print(f"REFUSED: {error}", file=sys.stderr)
        return 1
    print(f"PUBLISHED: {created['html_url'] if created else ''}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
