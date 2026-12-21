"""Serve the packaged dashboard strategy module."""

from __future__ import annotations

import asyncio
import logging
from pathlib import Path

from homeassistant.core import HomeAssistant

_LOGGER = logging.getLogger(__name__)

RESOURCE_URL = "/incus_dashboard/incus-dashboard.js"
_REGISTERED = "incus.dashboard_static_registered"
_REGISTRATION_LOCK = "incus.dashboard_static_lock"


async def async_setup_dashboard_frontend(hass: HomeAssistant) -> None:
    """Register the static strategy module without touching Lovelace storage."""
    from homeassistant.components.http import StaticPathConfig

    lock = hass.data.setdefault(_REGISTRATION_LOCK, asyncio.Lock())
    async with lock:
        if hass.data.get(_REGISTERED):
            return
        path = Path(__file__).resolve().parents[1] / "frontend" / "incus-dashboard.js"
        await hass.http.async_register_static_paths(
            [StaticPathConfig(RESOURCE_URL, str(path), False)]
        )
        # Opportunistically load the module as an extra frontend module if the
        # frontend component is already initialized. Otherwise users can still
        # add RESOURCE_URL manually as a JavaScript module resource.
        try:
            from homeassistant.components import frontend

            if frontend.DATA_EXTRA_MODULE_URL in hass.data:
                frontend.add_extra_js_url(hass, RESOURCE_URL)
        except Exception:  # pragma: no cover - depends on startup order
            _LOGGER.debug("Frontend module registration deferred", exc_info=True)
        hass.data[_REGISTERED] = True
