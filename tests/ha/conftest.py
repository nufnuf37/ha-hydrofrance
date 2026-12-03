"""Enable local custom integrations in the isolated HA test runtime."""
import pytest


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    """Allow the local custom integration loader."""
