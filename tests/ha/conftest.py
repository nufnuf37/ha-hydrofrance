"""Enable local custom integrations in the isolated HA test runtime."""
from unittest.mock import PropertyMock, patch

import pytest


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    """Allow the local custom integration loader."""


@pytest.fixture(autouse=True)
def diagnostics_enabled_by_default(request):
    """Create every entity enabled, so tests can read diagnostic states.

    Collection diagnostics are disabled by default since #246 lot B. Tests
    marked ``registry_defaults`` keep the real defaults to check that choice.
    """
    if request.node.get_closest_marker("registry_defaults"):
        yield
        return
    with patch("homeassistant.helpers.entity.Entity.entity_registry_enabled_default",
               new_callable=PropertyMock, return_value=True):
        yield
