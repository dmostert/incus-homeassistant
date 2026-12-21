"""Tests for the read-only dynamic dashboard model."""

from __future__ import annotations

from pathlib import Path

from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.incus.const import (
    CONF_ENABLE_POOL_SENSORS,
    CONF_ENABLE_VOLUME_SENSORS,
)
from custom_components.incus.dashboard.discovery import (
    build_dashboard_response,
    build_inventory,
)

from .conftest import FakeIncusClient


async def test_dashboard_inventory_and_response(
    hass: HomeAssistant, fake_client: FakeIncusClient, setup_entry: MockConfigEntry
) -> None:
    """The dashboard model exposes server and instance resources."""
    response = build_dashboard_response(hass)
    assert response["schema_version"] == 1
    assert response["available_dashboard_types"] == ["incus"]
    assert response["layouts"]["incus"]["type"] == "incus"

    groups = response["models"]["incus"]["groups"]
    assert len(groups) == 1
    group = groups[0]
    assert group["entry_id"] == setup_entry.entry_id
    kinds = [resource["kind"] for resource in group["resources"]]
    assert "server" in kinds
    assert "instance" in kinds
    # Storage is disabled by default, so no storage resources are present.
    assert "pool" not in kinds
    assert "volume" not in kinds

    instance = next(
        resource for resource in group["resources"] if resource["kind"] == "instance"
    )
    assert instance["title"] == "web"
    entities = {entity["entity_id"]: entity for entity in instance["entities"]}
    assert "sensor.web_status" in entities
    assert entities["sensor.web_status"]["state"] == "Running"
    assert entities["sensor.web_status"]["metric"] == "status"
    assert entities["sensor.web_cpu_usage"]["metric"] == "cpu_usage"
    assert (
        entities["sensor.web_memory_usage_percent"]["metric"] == "memory_usage_percent"
    )
    assert "button.web_shutdown" in entities
    assert "switch.web_power" in entities

    server = next(
        resource for resource in group["resources"] if resource["kind"] == "server"
    )
    server_entities = {entity["entity_id"] for entity in server["entities"]}
    assert "sensor.incus_incus_test_server_version" in server_entities


async def test_dashboard_includes_storage_when_enabled(
    hass: HomeAssistant, fake_client: FakeIncusClient, make_entry
) -> None:
    """Enabled storage creates pool and volume resources in the model."""
    entry = make_entry(
        options={
            CONF_ENABLE_POOL_SENSORS: True,
            CONF_ENABLE_VOLUME_SENSORS: True,
        }
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    inventory = build_inventory(hass)
    assert len(inventory["groups"]) == 1
    kinds = {resource["kind"] for resource in inventory["groups"][0]["resources"]}
    assert {"server", "instance", "pool", "volume"} <= kinds

    response = build_dashboard_response(hass)
    assert response["available_dashboard_types"] == ["incus"]


async def test_dashboard_empty_without_entries(hass: HomeAssistant) -> None:
    """No configured entries returns an empty dashboard model."""
    response = build_dashboard_response(hass)
    assert response["available_dashboard_types"] == []
    assert response["models"]["incus"]["groups"] == []


async def test_dashboard_registration(
    hass: HomeAssistant, fake_client: FakeIncusClient, setup_entry: MockConfigEntry
) -> None:
    """Dashboard websocket and static module are registered once."""
    assert hass.data.get("incus.dashboard_websocket_registered") is True
    assert hass.data.get("incus.dashboard_static_registered") is True


def test_dashboard_frontend_asset_exists() -> None:
    """The static strategy module ships with the integration."""
    path = (
        Path(__file__).resolve().parents[1]
        / "custom_components"
        / "incus"
        / "frontend"
        / "incus-dashboard.js"
    )
    assert path.is_file()
    content = path.read_text(encoding="utf-8")
    assert "incus-dashboard" in content
    assert "incus/dashboard_models" in content
    assert "IncusDashboardCard" in content
    assert "custom:incus-dashboard-card" in content
    assert "hass-more-info" in content
    assert 'class="modal-body"' in content
    assert "overscroll-behavior: contain" in content
    assert "scrollbar-width: thin" in content
