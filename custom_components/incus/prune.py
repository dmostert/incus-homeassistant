"""Reconcile entity/device registry entries with the current options."""

from __future__ import annotations

import logging
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er

from .const import (
    CONF_ENABLE_CONTROLS,
    CONF_ENABLE_DIAGNOSTIC_SENSORS,
    CONF_ENABLE_HARDWARE_SENSORS,
    CONF_ENABLE_INSTANCE_SENSORS,
    CONF_ENABLE_PERFORMANCE_SENSORS,
    CONF_ENABLE_POOL_SENSORS,
    CONF_ENABLE_VOLUME_SENSORS,
    DOMAIN,
)
from .coordinator import IncusCoordinator
from .entity import instance_selected, pool_selected, volume_selected

_LOGGER = logging.getLogger(__name__)


def _identifier_prefixes(entry_id: str) -> dict[str, str]:
    return {
        "instance": f"{entry_id}_instance_",
        "pool": f"{entry_id}_pool_",
        "volume": f"{entry_id}_volume_",
    }


def _allowed_description_keys(
    descriptions: tuple[Any, ...],
    entry: ConfigEntry,
    *,
    performance: bool = False,
    hardware: bool = False,
) -> set[str]:
    enable_diag = entry.options.get(CONF_ENABLE_DIAGNOSTIC_SENSORS, True)
    enable_hardware = entry.options.get(CONF_ENABLE_HARDWARE_SENSORS, True)
    enable_performance = entry.options.get(CONF_ENABLE_PERFORMANCE_SENSORS, True)
    allowed: set[str] = set()
    for description in descriptions:
        if performance and description.performance and not enable_performance:
            continue
        if hardware and description.hardware and not enable_hardware:
            continue
        if (
            not enable_diag
            and getattr(description, "entity_category", None)
            == EntityCategory.DIAGNOSTIC
        ):
            continue
        allowed.add(description.key)
    return allowed


def _build_allowed(
    entry: ConfigEntry,
    coordinator: IncusCoordinator,
) -> dict[str, Any]:
    """Compute entity unique ids/keys that should exist right now."""
    # Local imports avoid circular imports at module load time.
    from .binary_sensor import INSTANCE_BINARY_SENSORS
    from .button import INSTANCE_BUTTONS
    from .sensor import (
        INSTANCE_SENSORS,
        POOL_SENSORS,
        SERVER_SENSORS,
        VOLUME_SENSORS,
    )

    data = coordinator.data
    options = entry.options
    enable_volume = options.get(CONF_ENABLE_VOLUME_SENSORS, False)
    enable_pool = options.get(CONF_ENABLE_POOL_SENSORS, False)
    enable_controls = options.get(CONF_ENABLE_CONTROLS, True)
    enable_instance = options.get(CONF_ENABLE_INSTANCE_SENSORS, True)

    instance_keys = {
        key
        for key, instance in (data.instances.items() if data else [])
        if instance_selected(entry, instance)
    }
    pool_keys = {
        key
        for key, pool in (data.pools.items() if data else [])
        if enable_pool and pool_selected(entry, pool)
    }
    volume_keys = {
        key
        for key, volume in (data.volumes.items() if data else [])
        if enable_volume and volume_selected(entry, volume)
    }

    instance_sensor_keys = (
        _allowed_description_keys(INSTANCE_SENSORS, entry, performance=True)
        if enable_instance
        else set()
    )
    volume_sensor_keys = (
        _allowed_description_keys(VOLUME_SENSORS, entry) if enable_volume else set()
    )
    pool_sensor_keys = (
        _allowed_description_keys(POOL_SENSORS, entry) if enable_pool else set()
    )
    server_sensor_keys = _allowed_description_keys(SERVER_SENSORS, entry, hardware=True)
    if not enable_volume:
        server_sensor_keys.discard("volumes_total")
    if not enable_pool:
        server_sensor_keys.discard("pools_total")

    button_keys = {description.key for description in INSTANCE_BUTTONS}
    binary_keys = {description.key for description in INSTANCE_BINARY_SENSORS}

    return {
        "instances": instance_keys,
        "pools": pool_keys,
        "volumes": volume_keys,
        "instance_sensor_keys": instance_sensor_keys,
        "volume_sensor_keys": volume_sensor_keys,
        "pool_sensor_keys": pool_sensor_keys,
        "server_sensor_keys": server_sensor_keys,
        "button_keys": button_keys,
        "binary_keys": binary_keys,
        "enable_controls": enable_controls,
    }


def _row_suffix(unique_id: str | None, prefix: str) -> str | None:
    if not unique_id or not unique_id.startswith(prefix):
        return None
    return unique_id[len(prefix) :]


def _should_keep(
    row: Any,
    entry: ConfigEntry,
    device: Any,
    allowed: dict[str, Any],
    prefixes: dict[str, str],
) -> bool:
    """Return whether a registered entity still belongs to an enabled item."""
    identifiers = (
        {
            identifier
            for domain, identifier in (device.identifiers if device else ())
            if domain == DOMAIN
        }
        if device
        else set()
    )
    unique_id = row.unique_id or ""
    domain = row.entity_id.split(".", 1)[0]

    if entry.entry_id in identifiers:
        if unique_id == f"{entry.entry_id}_refresh":
            return True
        prefix = f"{entry.entry_id}_server_"
        if suffix := _row_suffix(unique_id, prefix):
            return suffix in allowed["server_sensor_keys"]
        return True

    for kind, prefix in prefixes.items():
        for identifier in identifiers:
            if not identifier.startswith(prefix):
                continue
            key = identifier[len(prefix) :]
            if kind == "instance":
                if key not in allowed["instances"]:
                    return False
                prefix_uid = f"{entry.entry_id}_{key}_"
                if domain == "sensor":
                    suffix = _row_suffix(unique_id, prefix_uid)
                    return suffix in allowed["instance_sensor_keys"]
                if domain == "binary_sensor":
                    suffix = _row_suffix(unique_id, prefix_uid)
                    return suffix in allowed["binary_keys"]
                if domain in ("switch", "button"):
                    if not allowed["enable_controls"]:
                        return False
                    if domain == "button":
                        suffix = _row_suffix(unique_id, prefix_uid)
                        return suffix in allowed["button_keys"]
                    return unique_id.endswith("_power")
                return True
            if kind == "pool":
                if key not in allowed["pools"]:
                    return False
                if domain == "sensor":
                    suffix = _row_suffix(unique_id, f"{entry.entry_id}_{key}_")
                    return suffix in allowed["pool_sensor_keys"]
                return True
            if kind == "volume":
                if key not in allowed["volumes"]:
                    return False
                if domain == "sensor":
                    suffix = _row_suffix(unique_id, f"{entry.entry_id}_{key}_")
                    return suffix in allowed["volume_sensor_keys"]
                return True
    return True


async def async_prune_stale_entities(
    hass: HomeAssistant, entry: ConfigEntry, coordinator: IncusCoordinator
) -> None:
    """Remove registry entries for disabled/deselected/missing items."""
    if coordinator.data is None:
        return
    ent_reg = er.async_get(hass)
    dev_reg = dr.async_get(hass)
    rows = er.async_entries_for_config_entry(ent_reg, entry.entry_id)
    allowed = _build_allowed(entry, coordinator)
    prefixes = _identifier_prefixes(entry.entry_id)

    removed_devices: set[str] = set()
    for row in rows:
        device = dev_reg.async_get(row.device_id) if row.device_id else None
        if _should_keep(row, entry, device, allowed, prefixes):
            continue
        _LOGGER.debug("Removing stale Incus entity %s", row.entity_id)
        ent_reg.async_remove(row.entity_id)
        if row.device_id:
            removed_devices.add(row.device_id)

    # Clean up item devices that no longer have any entities. The hub device is
    # kept because it is managed by setup and may still have future entities.
    prefix_values = tuple(prefixes.values())
    for device_id in removed_devices:
        device = dev_reg.async_get(device_id)
        if device is None:
            continue
        identifiers = {
            identifier for domain, identifier in device.identifiers if domain == DOMAIN
        }
        if not any(identifier.startswith(prefix_values) for identifier in identifiers):
            continue
        if any(
            row.device_id == device_id
            for row in er.async_entries_for_config_entry(ent_reg, entry.entry_id)
        ):
            continue
        dev_reg.async_remove_device(device_id)
