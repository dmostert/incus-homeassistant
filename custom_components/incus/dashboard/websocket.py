"""Authenticated WebSocket endpoint exposing the dashboard model."""

from __future__ import annotations

import logging
from typing import Any

from homeassistant.core import HomeAssistant

from .discovery import build_dashboard_response

_LOGGER = logging.getLogger(__name__)

COMMAND = "incus/dashboard_models"
_REGISTERED = "incus.dashboard_websocket_registered"


def async_register_dashboard_websocket(hass: HomeAssistant) -> None:
    """Register the dashboard websocket command once per HA instance."""
    import voluptuous as vol
    from homeassistant.components import websocket_api
    from homeassistant.core import callback

    if hass.data.get(_REGISTERED):
        return

    @websocket_api.websocket_command({vol.Required("type"): COMMAND})
    @callback
    def handle_models(hass: HomeAssistant, connection: Any, msg: dict) -> None:
        """Return a fresh dashboard snapshot for the authenticated user."""
        connection.send_result(msg["id"], build_dashboard_response(hass))

    websocket_api.async_register_command(hass, handle_models)
    hass.data[_REGISTERED] = True
