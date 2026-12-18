"""Update the existing dedicated Home Assistant DEV installation."""
import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
from pathlib import Path
from urllib.request import HTTPRedirectHandler, build_opener

# Install directory bind-mounted into the container; the workflow sets it
# because the runner user (and so its home) may differ from the one that
# created the installation.
ROOT = Path(os.environ.get("HA_DEV_ROOT") or Path.home() / "ha-dev")
SOURCE = Path("custom_components/hydrofrance")
TARGET = ROOT / SOURCE
CONTAINER = "ha-dev-homeassistant-1"
VOLUME = "ha-dev_ha_dev_config"
IMAGE = "ghcr.io/home-assistant/home-assistant"
COMPONENT_MOUNT = "/config/custom_components/hydrofrance"


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def docker(*args, capture=False, env=None):
    # Fixed argv without a shell; docker comes from the runner PATH.
    return subprocess.run(  # noqa: S603
        ("docker", *args),  # noqa: S607
        check=True, text=True, capture_output=capture, env=env,
    ).stdout


def inspect_container():
    result, = json.loads(docker("inspect", CONTAINER, capture=True))
    labels = result["Config"]["Labels"]
    mounts = {mount["Destination"]: mount for mount in result["Mounts"]}
    config = mounts.get("/config", {})
    component = mounts.get(COMPONENT_MOUNT, {})
    if (
        labels.get("com.docker.compose.project") != "ha-dev"
        or labels.get("com.docker.compose.service") != "homeassistant"
        or config.get("Type") != "volume" or config.get("Name") != VOLUME
        or component.get("Type") != "bind" or component.get("Source") != str(TARGET)
        or component.get("RW")
        or result["HostConfig"]["PortBindings"].get("8123/tcp", [{}])[0].get("HostPort") != "8124"
    ):
        raise RuntimeError("The container does not match the existing HA DEV installation")
    return result


def fingerprints(path):
    return {
        str(file.relative_to(path)): hashlib.sha256(file.read_bytes()).hexdigest()
        for file in path.rglob("*") if file.is_file() and "__pycache__" not in file.parts
    }


def wait_until_ready(expected):
    opener = build_opener(NoRedirect())
    for _ in range(60):
        try:
            with opener.open("http://127.0.0.1:8124/", timeout=3) as response:
                if response.status == 200:
                    break
        except OSError:
            pass
        time.sleep(3)
    else:
        raise RuntimeError("HA DEV did not respond on port 8124")
    inspect_container()
    check = (
        "import json;from pathlib import Path;import hashlib;"
        "p=Path('/config/custom_components/hydrofrance');"
        "print(json.dumps({str(f.relative_to(p)):hashlib.sha256(f.read_bytes()).hexdigest() "
        "for f in p.rglob('*') if f.is_file() and '__pycache__' not in f.parts}))"
    )
    actual = json.loads(docker("exec", CONTAINER, "python", "-c", check, capture=True))
    if actual != expected:
        raise RuntimeError("Deployed files differ from the checked-out files")


def main():
    before = inspect_container()
    image = before["Config"]["Image"]
    if not re.fullmatch(re.escape(IMAGE) + r":20\d{2}\.\d{1,2}\.\d+", image):
        raise RuntimeError("Unexpected image for HA DEV")
    version = os.environ.get("REQUESTED_HA_VERSION", "")
    if version and not re.fullmatch(r"20\d{2}\.\d{1,2}\.\d+", version):
        raise ValueError("Provide an exact Home Assistant release version")
    desired = f"{IMAGE}:{version}" if version else image
    changing_version = desired != image
    if changing_version:
        if tuple(map(int, desired.split(":")[-1].split("."))) < tuple(map(int, image.split(":")[-1].split("."))):
            raise ValueError("A downgrade requires restoring a compatible HA configuration backup")
        compose_dir = ROOT / "dev"
        compose_files = [compose_dir / "compose.yaml", compose_dir / "compose.homelab.yaml"]
        labels = before["Config"]["Labels"]
        if labels.get("com.docker.compose.project.config_files") != ",".join(map(str, compose_files)):
            raise RuntimeError("Unexpected local Compose files for HA DEV")
        compose = ("compose", "-p", "ha-dev", "-f", str(compose_files[0]), "-f", str(compose_files[1]))
        env = dict(os.environ, HA_VERSION=version)
        plan = json.loads(docker(*compose, "config", "--format", "json", capture=True, env=env))
        service = plan["services"]["homeassistant"]
        mounts = {mount["target"]: mount for mount in service["volumes"]}
        config = mounts.get("/config", {})
        component = mounts.get(COMPONENT_MOUNT, {})
        if (
            service["image"] != desired
            or config.get("type") != "volume"
            or plan["volumes"].get(config.get("source"), {}).get("name") != VOLUME
            or component.get("type") != "bind" or component.get("source") != str(TARGET)
            or not component.get("read_only")
            or service.get("ports") is None
            or not any(port["target"] == 8123 and str(port["published"]) == "8124" for port in service["ports"])
        ):
            raise RuntimeError("The Compose plan would change the DEV container mounts or port")
        docker("pull", desired)

    if not (SOURCE / "manifest.json").is_file() or TARGET.is_symlink() or not TARGET.is_dir():
        raise RuntimeError("HydroFrance checkout or installed directory is missing")
    expected = fingerprints(SOURCE)
    previous = fingerprints(TARGET)
    backup_root = ROOT / "actions-backups"
    backup_root.mkdir(exist_ok=True)
    backup = Path(tempfile.mkdtemp(prefix="actions-", dir=backup_root)) / "hydrofrance"
    with tempfile.TemporaryDirectory(prefix="hydrofrance-stage-", dir=TARGET.parent) as tmp:
        staged = Path(tmp) / "hydrofrance"
        shutil.copytree(SOURCE, staged, ignore=shutil.ignore_patterns("__pycache__"))
        TARGET.rename(backup)
        try:
            staged.rename(TARGET)
            if changing_version:
                docker(*compose, "up", "-d", "--no-deps", "--force-recreate", "homeassistant", env=env)
            else:
                docker("restart", CONTAINER)
            wait_until_ready(expected)
        except Exception:
            if TARGET.exists():
                TARGET.rename(Path(tmp) / "failed")
            backup.rename(TARGET)
            # Do not revert an HA image after an upgrade may have migrated /config.
            docker("restart", CONTAINER)
            wait_until_ready(previous)
            raise
    print(f"HA DEV ready: {desired}, {len(expected)} integration files verified")


if __name__ == "__main__":
    main()
