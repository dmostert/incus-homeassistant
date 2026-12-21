"""Diagnostics support for the Incus integration."""

from __future__ import annotations

from dataclasses import asdict
from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from .const import CONF_CLIENT_CERT, CONF_CLIENT_KEY
from .coordinator import IncusCoordinator
from .incus_client import describe_connection

TO_REDACT = {CONF_CLIENT_KEY, CONF_CLIENT_CERT}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: ConfigEntry
) -> dict[str, Any]:
    """Return diagnostics for a config entry."""
    coordinator: IncusCoordinator | None = entry.runtime_data
    data = coordinator.data if coordinator is not None else None
    last_update_error = (
        repr(coordinator.last_exception)
        if coordinator is not None and coordinator.last_exception is not None
        else None
    )

    return {
        "entry": {
            "data": async_redact_data(dict(entry.data), TO_REDACT),
            "options": dict(entry.options),
        },
        "connection": (
            describe_connection(coordinator.client.params)
            if coordinator is not None
            else None
        ),
        "coordinator": {
            "last_update_success": (
                coordinator.last_update_success if coordinator is not None else None
            ),
            "last_exception": last_update_error,
        },
        "server": asdict(data.server) if data else None,
        "resources": asdict(data.resources) if data and data.resources else None,
        "operations": asdict(data.operations) if data and data.operations else None,
        "instances": (
            [asdict(item) for item in data.instances.values()] if data else []
        ),
        "volumes": [asdict(item) for item in data.volumes.values()] if data else [],
        "pools": [asdict(item) for item in data.pools.values()] if data else [],
    }
