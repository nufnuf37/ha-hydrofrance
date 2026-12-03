"""Minimal allowlisted diagnostics; never include coordinates or response bodies."""
async def async_get_config_entry_diagnostics(hass, entry):
    coordinator = entry.runtime_data
    result = coordinator.data
    observation = result.observation if result else None
    return {
        "source_available": coordinator.last_update_success,
        "has_observation": observation is not None,
        "measured_at": observation.measured_at.isoformat() if observation else None,
        "status": result.status if result and coordinator.last_update_success else "unavailable",
    }
