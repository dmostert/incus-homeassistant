"""Read-only inventory of Incus entities for the dashboard strategy."""

from __future__ import annotations

from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er

from ..const import DOMAIN

_SUPPORTED_DOMAINS = {"sensor", "binary_sensor", "button", "switch"}


def _identifiers(device: Any) -> set[str]:
    if device is None:
        return set()
    return {
        identifier
        for domain, identifier in getattr(device, "identifiers", ())
        if domain == DOMAIN
    }


def _classify(
    entry_id: str, row: Any, device: Any
) -> tuple[str, str | None, str | None]:
    """Return (kind, key, project) for a registry row."""
    identifiers = _identifiers(device)
    for identifier in identifiers:
        if identifier == entry_id:
            return "server", None, None
        prefix = f"{entry_id}_instance_"
        if identifier.startswith(prefix):
            key = identifier[len(prefix) :]
            project, _, _name = key.partition("/")
            return "instance", key, project or "default"
        prefix = f"{entry_id}_pool_"
        if identifier.startswith(prefix):
            return "pool", identifier[len(prefix) :], None
        prefix = f"{entry_id}_volume_"
        if identifier.startswith(prefix):
            key = identifier[len(prefix) :]
            return "volume", key, None

    unique_id = getattr(row, "unique_id", None) or ""
    if unique_id == f"{entry_id}_refresh" or unique_id.startswith(
        f"{entry_id}_server_"
    ):
        return "server", None, None

    # Fall back to the unique id suffix patterns used by the platforms.
    for prefix, kind in (
        (f"{entry_id}_instance_", "instance"),
        (f"{entry_id}_pool_", "pool"),
        (f"{entry_id}_volume_", "volume"),
    ):
        if unique_id.startswith(prefix):
            rest = unique_id[len(prefix) :]
            # Strip the trailing entity description key.
            key = rest.rsplit("_", 1)[0] if "_" in rest else rest
            project = key.partition("/")[0] if kind == "instance" else None
            return kind, key, project or ("default" if kind == "instance" else None)
    return "server", None, None


def _resource_title(kind: str, key: str | None, device: Any, fallback: str) -> str:
    device_name = getattr(device, "name", None)
    if device_name:
        return device_name
    if kind == "server":
        return fallback
    if kind == "pool":
        return f"Storage pool {key}"
    return key or fallback


def _entity_payload(row: Any, state: Any, metric: str) -> dict[str, Any]:
    attrs = getattr(state, "attributes", {}) if state is not None else {}
    return {
        "entity_id": row.entity_id,
        "unique_id": row.unique_id,
        "metric": metric,
        "domain": row.entity_id.split(".", 1)[0],
        "name": (
            getattr(row, "original_name", None)
            or getattr(row, "name", None)
            or attrs.get("friendly_name")
            or row.entity_id
        ),
        "original_name": getattr(row, "original_name", None),
        "state": getattr(state, "state", None) if state is not None else None,
        "unit": attrs.get("unit_of_measurement"),
        "device_class": attrs.get("device_class"),
    }


def _entity_metric(row: Any, entry_id: str, kind: str, key: str | None) -> str:
    """Return the metric/description suffix of an entity unique id."""
    unique_id = getattr(row, "unique_id", None) or ""
    if unique_id == f"{entry_id}_refresh":
        return "refresh"
    if kind == "server":
        prefix = f"{entry_id}_server_"
        if unique_id.startswith(prefix):
            return unique_id[len(prefix) :]
    elif key:
        prefix = f"{entry_id}_{key}_"
        if unique_id.startswith(prefix):
            return unique_id[len(prefix) :]
    return unique_id.rsplit("_", 1)[-1] if unique_id else row.entity_id


def build_inventory(hass: HomeAssistant) -> dict[str, Any]:
    """Build the dashboard model grouped per Incus config entry."""
    entries = sorted(
        hass.config_entries.async_entries(DOMAIN), key=lambda entry: entry.title or ""
    )
    ent_reg = er.async_get(hass)
    dev_reg = dr.async_get(hass)
    groups: list[dict[str, Any]] = []

    for entry in entries:
        resources: dict[str, dict[str, Any]] = {}
        rows = sorted(
            er.async_entries_for_config_entry(ent_reg, entry.entry_id),
            key=lambda row: row.entity_id,
        )
        for row in rows:
            if getattr(row, "disabled_by", None) is not None:
                continue
            if getattr(row, "hidden_by", None) is not None:
                continue
            domain = row.entity_id.split(".", 1)[0]
            if domain not in _SUPPORTED_DOMAINS:
                continue
            device = dev_reg.async_get(row.device_id) if row.device_id else None
            kind, key, project = _classify(entry.entry_id, row, device)
            resource_id = f"{entry.entry_id}:{kind}:{key or 'server'}"
            resource = resources.setdefault(
                resource_id,
                {
                    "resource_id": resource_id,
                    "kind": kind,
                    "key": key,
                    "project": project,
                    "title": _resource_title(kind, key, device, entry.title or "Incus"),
                    "entities": [],
                },
            )
            state = hass.states.get(row.entity_id)
            metric = _entity_metric(row, entry.entry_id, kind, key)
            resource["entities"].append(_entity_payload(row, state, metric))

        if not resources:
            continue

        ordered = sorted(
            resources.values(),
            key=lambda resource: (
                0 if resource["kind"] == "server" else 1,
                {"instance": 0, "pool": 1, "volume": 2}.get(resource["kind"], 3),
                resource["title"].lower(),
            ),
        )
        groups.append(
            {
                "entry_id": entry.entry_id,
                "title": entry.title or "Incus",
                "resources": ordered,
            }
        )

    return {"groups": groups}


def build_dashboard_response(hass: HomeAssistant) -> dict[str, Any]:
    """Return the complete, secret-free payload for the dashboard strategy."""
    from .layout import get_dashboard_layout

    inventory = build_inventory(hass)
    groups = inventory["groups"]
    return {
        "schema_version": 1,
        "available_dashboard_types": ["incus"] if groups else [],
        "layouts": {"incus": get_dashboard_layout()},
        "models": {"incus": {"groups": groups}},
    }
