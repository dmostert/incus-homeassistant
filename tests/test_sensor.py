"""Tests for the Incus sensor, binary sensor, switch and button entities."""

from __future__ import annotations

from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.incus.const import (
    CONF_ENABLE_PERFORMANCE_SENSORS,
    CONF_ENABLE_POOL_SENSORS,
    CONF_ENABLE_VOLUME_SENSORS,
)

from .conftest import FakeIncusClient


async def test_instance_entities(
    hass: HomeAssistant, fake_client: FakeIncusClient, setup_entry: MockConfigEntry
) -> None:
    """Instance sensors, binary sensors, switch and buttons are created."""
    assert hass.states.get("sensor.web_status").state == "Running"
    assert hass.states.get("sensor.web_memory_usage").state == "25000000"
    assert hass.states.get("sensor.web_memory_usage_percent").state == "25.0"
    assert hass.states.get("sensor.web_memory_total").state == "100000000"
    assert hass.states.get("sensor.web_processes").state == "12"
    assert hass.states.get("sensor.web_disk_usage").state == "5000000"
    assert hass.states.get("sensor.web_disk_usage_percent").state == "50.0"
    assert hass.states.get("sensor.web_cpu_cores").state == "1.0"
    assert hass.states.get("sensor.web_network_received").state == "1000"
    assert hass.states.get("sensor.web_network_sent").state == "2000"
    assert hass.states.get("sensor.web_ip_address").state == "10.0.0.5"
    assert hass.states.get("sensor.web_instance_type").state == "container"
    assert hass.states.get("sensor.web_uptime") is not None

    status_attrs = hass.states.get("sensor.web_status").attributes
    assert status_attrs["project"] == "default"
    assert status_attrs["description"] == "web server"
    assert status_attrs["onboot"] is False
    assert status_attrs["expected_state"] is None
    assert status_attrs["guest_os"] == "Debian GNU/Linux"
    assert status_attrs["guest_kernel_version"] == "6.1.0"

    cpu_attrs = hass.states.get("sensor.web_cpu_usage").attributes
    assert cpu_attrs["cores"] == 1.0
    assert cpu_attrs["allocated_time_ns"] == 1_000_000_000
    assert (
        hass.states.get("sensor.web_memory_usage").attributes["usage_percent"] == 25.0
    )

    assert hass.states.get("binary_sensor.web_running").state == "on"
    assert hass.states.get("binary_sensor.web_problem").state == "off"

    assert hass.states.get("switch.web_power").state == "on"

    assert hass.states.get("button.web_stop").state == "unknown"
    assert hass.states.get("button.web_restart").state == "unknown"
    assert hass.states.get("button.web_shutdown").state == "unknown"
    assert hass.states.get("button.web_freeze").state == "unknown"
    assert hass.states.get("button.web_unfreeze").state == "unavailable"
    assert hass.states.get("button.web_start").state == "unavailable"


async def test_volume_and_pool_entities(
    hass: HomeAssistant, fake_client: FakeIncusClient, make_entry
) -> None:
    """Volume and storage pool sensors are created when opted in."""
    entry = make_entry(
        options={
            CONF_ENABLE_VOLUME_SENSORS: True,
            CONF_ENABLE_POOL_SENSORS: True,
        }
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    assert hass.states.get("sensor.local_data_used_space").state == "25000000"
    assert hass.states.get("sensor.local_data_total_space").state == "100000000"
    assert hass.states.get("sensor.local_data_usage").state == "25.0"
    assert hass.states.get("sensor.local_data_used_by").state == "1"
    assert hass.states.get("sensor.local_data_used_by").attributes["used_by"] == [
        "/1.0/instances/web"
    ]
    assert hass.states.get("sensor.local_data_content_type").state == "filesystem"
    assert hass.states.get("sensor.local_data_volume_type").state == "custom"

    assert (
        hass.states.get("sensor.storage_pool_local_used_space").state == "30000000000"
    )
    assert (
        hass.states.get("sensor.storage_pool_local_free_space").state == "70000000000"
    )
    assert (
        hass.states.get("sensor.storage_pool_local_total_space").state == "100000000000"
    )
    assert hass.states.get("sensor.storage_pool_local_usage").state == "30.0"
    assert hass.states.get("sensor.storage_pool_local_inodes_used").state == "100"
    assert hass.states.get("sensor.storage_pool_local_volumes").state == "1"
    assert hass.states.get("sensor.storage_pool_local_driver").state == "zfs"
    assert hass.states.get("sensor.storage_pool_local_status").state == "Created"
    assert (
        hass.states.get("sensor.storage_pool_local_source").state
        == "/var/lib/incus/storage-pools/local"
    )
    assert (
        hass.states.get("sensor.storage_pool_local_description").state
        == "Local storage"
    )


async def test_storage_entities_disabled_by_default(
    hass: HomeAssistant, fake_client: FakeIncusClient, setup_entry: MockConfigEntry
) -> None:
    """Storage entities are not created unless enabled in the options."""
    assert hass.states.get("sensor.local_data_usage") is None
    assert hass.states.get("sensor.storage_pool_local_usage") is None
    assert hass.states.get("sensor.incus_incus_test_volumes_total") is None
    assert hass.states.get("sensor.incus_incus_test_storage_pools") is None
    assert hass.states.get("sensor.web_status") is not None


async def test_server_entities(
    hass: HomeAssistant, fake_client: FakeIncusClient, setup_entry: MockConfigEntry
) -> None:
    """Hub (server) sensors and the refresh button are created."""
    assert hass.states.get("sensor.incus_incus_test_instances_running").state == "1"
    assert hass.states.get("sensor.incus_incus_test_instances_total").state == "1"
    assert hass.states.get("sensor.incus_incus_test_volumes_total") is None
    assert hass.states.get("sensor.incus_incus_test_storage_pools") is None
    assert hass.states.get("sensor.incus_incus_test_server_version").state == "6.0.1"
    assert hass.states.get("sensor.incus_incus_test_api_version").state == "1.0"
    assert hass.states.get("button.incus_incus_test_refresh") is not None

    assert (
        hass.states.get("sensor.incus_incus_test_node_memory_used").state
        == "6000000000"
    )
    assert (
        hass.states.get("sensor.incus_incus_test_node_memory_total").state
        == "16000000000"
    )
    assert (
        hass.states.get("sensor.incus_incus_test_node_memory_free").state
        == "10000000000"
    )
    assert hass.states.get("sensor.incus_incus_test_node_memory_usage").state == "37.5"
    assert (
        hass.states.get("sensor.incus_incus_test_node_load_average_1m").state == "0.5"
    )
    assert hass.states.get("sensor.incus_incus_test_node_processes").state == "123"
    assert hass.states.get("sensor.incus_incus_test_node_cpu_cores").state == "2"
    assert hass.states.get("sensor.incus_incus_test_node_cpu_threads").state == "4"
    assert hass.states.get("sensor.incus_incus_test_node_cpu_model").state == "Test CPU"
    assert (
        hass.states.get("sensor.incus_incus_test_node_cpu_architecture").state
        == "x86_64"
    )
    assert hass.states.get("sensor.incus_incus_test_node_gpus").state == "0"
    assert hass.states.get("sensor.incus_incus_test_node_network_cards").state == "1"
    assert hass.states.get("sensor.incus_incus_test_node_storage_disks").state == "2"
    assert hass.states.get("sensor.incus_incus_test_node_system").state == "TestModel"
    assert (
        hass.states.get("sensor.incus_incus_test_node_system").attributes["serial"]
        == "SER123"
    )

    assert (
        hass.states.get("sensor.incus_incus_test_last_operation").state
        == "Stopping instance"
    )
    assert (
        hass.states.get("sensor.incus_incus_test_last_operation_status").state
        == "Failure"
    )
    assert hass.states.get("sensor.incus_incus_test_failed_operations").state == "1"
    assert hass.states.get("sensor.incus_incus_test_running_operations").state == "0"
    last_attrs = hass.states.get("sensor.incus_incus_test_last_operation").attributes
    assert last_attrs["duration_seconds"] == 2.0
    assert last_attrs["error"] == "boom"
    assert last_attrs["progress"] == 50.0


async def test_controls_and_sensor_group_options(
    hass: HomeAssistant, fake_client: FakeIncusClient, make_entry
) -> None:
    """Controls, diagnostics and hardware sensors can be turned off."""
    from custom_components.incus.const import (
        CONF_ENABLE_CONTROLS,
        CONF_ENABLE_DIAGNOSTIC_SENSORS,
        CONF_ENABLE_HARDWARE_SENSORS,
    )

    entry = make_entry(
        options={
            CONF_ENABLE_CONTROLS: False,
            CONF_ENABLE_DIAGNOSTIC_SENSORS: False,
            CONF_ENABLE_HARDWARE_SENSORS: False,
        }
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    assert hass.states.get("switch.web_power") is None
    assert hass.states.get("button.web_start") is None
    assert hass.states.get("button.incus_incus_test_refresh") is not None
    assert hass.states.get("sensor.web_memory_total") is None
    assert hass.states.get("sensor.web_memory_usage") is not None
    assert hass.states.get("sensor.incus_incus_test_node_load_average_1m") is None
    assert hass.states.get("sensor.incus_incus_test_last_operation") is not None


async def test_selected_instances_projects_and_storage(
    hass: HomeAssistant, fake_client: FakeIncusClient, make_entry
) -> None:
    """Selection options filter the created entities."""
    from copy import deepcopy

    from custom_components.incus.const import (
        CONF_ENABLE_POOL_SENSORS,
        CONF_ENABLE_VOLUME_SENSORS,
        CONF_SELECTED_INSTANCES,
        CONF_SELECTED_POOLS,
        CONF_SELECTED_PROJECTS,
        CONF_SELECTED_VOLUMES,
    )

    from .conftest import INSTANCE_RAW

    other = deepcopy(INSTANCE_RAW)
    other["name"] = "db"
    other["project"] = "other"
    fake_client.instances_raw = [deepcopy(INSTANCE_RAW), other]
    fake_client.pools_raw.append(
        {"name": "scratch", "driver": "dir", "status": "Created"}
    )
    fake_client.pool_volumes_raw["local"].append(
        {
            "name": "extra",
            "type": "custom",
            "content_type": "filesystem",
            "project": "default",
            "used_by": [],
            "state": {"usage": {"used": 1, "total": 2}},
        }
    )

    entry = make_entry(
        options={
            CONF_SELECTED_INSTANCES: ["default/web"],
            CONF_SELECTED_PROJECTS: ["default"],
            CONF_ENABLE_VOLUME_SENSORS: True,
            CONF_ENABLE_POOL_SENSORS: True,
            CONF_SELECTED_POOLS: ["local"],
            CONF_SELECTED_VOLUMES: ["local/data"],
        }
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    assert hass.states.get("sensor.web_status") is not None
    assert hass.states.get("sensor.db_status") is None
    assert hass.states.get("sensor.storage_pool_local_usage") is not None
    assert hass.states.get("sensor.storage_pool_scratch_usage") is None
    assert hass.states.get("sensor.local_data_usage") is not None
    assert hass.states.get("sensor.local_extra_usage") is None


async def test_server_storage_counts_when_enabled(
    hass: HomeAssistant, fake_client: FakeIncusClient, make_entry
) -> None:
    """Server storage counts follow the volume/pool options."""
    entry = make_entry(
        options={
            CONF_ENABLE_VOLUME_SENSORS: True,
            CONF_ENABLE_POOL_SENSORS: True,
        }
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    assert hass.states.get("sensor.incus_incus_test_volumes_total").state == "1"
    assert hass.states.get("sensor.incus_incus_test_storage_pools").state == "1"


async def test_performance_sensors_can_be_disabled(
    hass: HomeAssistant, fake_client: FakeIncusClient, make_entry
) -> None:
    """Disabling performance sensors keeps only the status sensors."""
    entry = make_entry(options={CONF_ENABLE_PERFORMANCE_SENSORS: False})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    assert hass.states.get("sensor.web_status") is not None
    assert hass.states.get("sensor.web_memory_usage") is None
    assert hass.states.get("sensor.web_cpu_usage") is None


async def test_volume_sensors_can_be_disabled(
    hass: HomeAssistant, fake_client: FakeIncusClient, make_entry
) -> None:
    """Disabling volume sensors removes the volume entities."""
    entry = make_entry(options={CONF_ENABLE_VOLUME_SENSORS: False})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    assert hass.states.get("sensor.local_data_usage") is None
    assert hass.states.get("sensor.web_status") is not None


async def test_refresh_button(
    hass: HomeAssistant, fake_client: FakeIncusClient, setup_entry: MockConfigEntry
) -> None:
    """Pressing the refresh button re-reads the server."""
    before = fake_client.calls.count("async_get_server")
    await hass.services.async_call(
        "button",
        "press",
        {"entity_id": "button.incus_incus_test_refresh"},
        blocking=True,
    )
    await hass.async_block_till_done()
    assert fake_client.calls.count("async_get_server") > before


async def test_switch_toggles_power(
    hass: HomeAssistant, fake_client: FakeIncusClient, setup_entry: MockConfigEntry
) -> None:
    """Turning the switch off/on stops/starts the instance."""
    await hass.services.async_call(
        "switch", "turn_off", {"entity_id": "switch.web_power"}, blocking=True
    )
    await hass.async_block_till_done()
    assert ("web", "stop") in fake_client.actions

    await hass.services.async_call(
        "switch", "turn_on", {"entity_id": "switch.web_power"}, blocking=True
    )
    await hass.async_block_till_done()
    assert ("web", "start") in fake_client.actions


async def test_instance_action_button(
    hass: HomeAssistant, fake_client: FakeIncusClient, setup_entry: MockConfigEntry
) -> None:
    """Pressing a button runs the matching action."""
    await hass.services.async_call(
        "button", "press", {"entity_id": "button.web_restart"}, blocking=True
    )
    await hass.async_block_till_done()
    assert ("web", "restart") in fake_client.actions


async def test_changing_instance_selection_reloads_entities(
    hass: HomeAssistant, fake_client: FakeIncusClient, make_entry
) -> None:
    """Changing selected instances updates the actual entities."""
    from copy import deepcopy

    from custom_components.incus.const import CONF_SELECTED_INSTANCES

    from .conftest import INSTANCE_RAW

    db = deepcopy(INSTANCE_RAW)
    db["name"] = "db"
    fake_client.instances_raw = [deepcopy(INSTANCE_RAW), db]
    entry = make_entry()
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get("sensor.web_status") is not None
    assert hass.states.get("sensor.db_status") is not None

    hass.config_entries.async_update_entry(
        entry, options={CONF_SELECTED_INSTANCES: ["default/web"]}
    )
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()

    assert hass.states.get("sensor.web_status") is not None
    assert hass.states.get("sensor.db_status") is None
    registry = er.async_get(hass)
    assert registry.async_get("sensor.db_status") is None
