"""Enable local custom integrations in the isolated HA test runtime."""
from contextlib import ExitStack
from unittest.mock import patch

import pytest

# Collection diagnostics disabled by default since #246 lot B (module, class).
DISABLED_BY_DEFAULT = (
    ("binary_sensor", "SourceProblem"),
    ("hydrometry_ha", "RiverSourceProblem"),
    ("restrictions_ha", "RestrictionLastSuccessSensor"),
    ("restrictions_ha", "RestrictionSourceProblem"),
    ("restrictions_ha", "RestrictionStaleProblem"),
    ("vigilance_ha", "VigilanceLastSuccessSensor"),
    ("vigilance_ha", "VigilanceSourceProblem"),
    ("vigilance_ha", "VigilanceStaleProblem"),
)


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    """Allow the local custom integration loader."""


@pytest.fixture(autouse=True)
def diagnostics_enabled_by_default(request):
    """Create the collection diagnostics enabled, so tests can read their states.

    Only the HydroFrance classes listed above are patched; every other entity
    keeps its own default. Tests marked ``registry_defaults`` keep the real
    defaults to check that choice.
    """
    if request.node.get_closest_marker("registry_defaults"):
        yield
        return
    import importlib

    with ExitStack() as stack:
        for module, name in DISABLED_BY_DEFAULT:
            cls = getattr(importlib.import_module(f"custom_components.hydrofrance.{module}"), name)
            stack.enter_context(patch.object(cls, "_attr_entity_registry_enabled_default", True))
        yield
