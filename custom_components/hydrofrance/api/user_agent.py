"""User-Agent sent to every upstream provider (#239).

Built once from ``manifest.json`` so the version never drifts. The file is read
when the module is first imported, which Home Assistant does in an executor when it
loads the integration; do not import this module lazily from a coroutine. A missing,
unreadable or unexpected manifest only drops the version.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

PROJECT_URL = "https://github.com/nufnuf37/ha-hydrofrance"
MANIFEST = Path(__file__).parent.parent / "manifest.json"
_VERSION = re.compile(r"[0-9]{1,6}(?:\.[0-9]{1,6}){1,3}(?:[.-]?[a-z]{1,10}\.?[0-9]{0,6})?")


def build_user_agent(manifest: Path = MANIFEST) -> str:
    """``HydroFrance/<version> (+<public repository>)``.

    Only an ASCII release number such as ``0.6.6`` or ``1.0.0b1`` is kept; any
    read or parse failure falls back to the string without a version.
    """
    try:
        version = json.loads(manifest.read_text(encoding="utf-8"))["version"]
    except (OSError, ValueError, KeyError, TypeError, IndexError, RecursionError):
        version = None
    if not isinstance(version, str) or not _VERSION.fullmatch(version):
        return f"HydroFrance (+{PROJECT_URL})"
    return f"HydroFrance/{version} (+{PROJECT_URL})"


USER_AGENT = build_user_agent()
