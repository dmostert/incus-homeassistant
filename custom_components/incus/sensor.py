"""Sensor platform for the Incus integration."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import (
    PERCENTAGE,
    EntityCategory,
    UnitOfInformation,
    UnitOfTime,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import (
    CONF_ENABLE_DIAGNOSTIC_SENSORS,
    CONF_ENABLE_HARDWARE_SENSORS,
    CONF_ENABLE_INSTANCE_SENSORS,
    CONF_ENABLE_PERFORMANCE_SENSORS,
    CONF_ENABLE_POOL_SENSORS,
    CONF_ENABLE_VOLUME_SENSORS,
)
from .coordinator import (
    IncusCoordinator,
    IncusData,
    InstanceData,
    PoolData,
    VolumeData,
)
from .entity import (
    EntityDiscoverer,
    IncusBaseEntity,
    IncusInstanceEntity,
    IncusPoolEntity,
    IncusVolumeEntity,
    instance_selected,
    pool_selected,
    volume_selected,
)


@dataclass(frozen=True, kw_only=True)
class IncusInstanceSensorDescription(SensorEntityDescription):
    """Description of an instance sensor."""

    value_fn: Callable[[InstanceData], Any]
    performance: bool = False


@dataclass(frozen=True, kw_only=True)
class IncusVolumeSensorDescription(SensorEntityDescription):
    """Description of a volume sensor."""

    value_fn: Callable[[VolumeData], Any]


@dataclass(frozen=True, kw_only=True)
class IncusPoolSensorDescription(SensorEntityDescription):
    """Description of a storage pool sensor."""

    value_fn: Callable[[PoolData], Any]


@dataclass(frozen=True, kw_only=True)
class IncusServerSensorDescription(SensorEntityDescription):
    """Description of a server sensor."""

    value_fn: Callable[[IncusData], Any]
    hardware: bool = False


INSTANCE_SENSORS: tuple[IncusInstanceSensorDescription, ...] = (
    IncusInstanceSensorDescription(
        key="status",
        name="Status",
        device_class=SensorDeviceClass.ENUM,
        options=[
            "Running",
            "Stopped",
            "Frozen",
            "Starting",
            "Stopping",
            "Migrating",
            "Creating",
            "Freezing",
            "Thawed",
            "Error",
            "Ready",
            "Pending",
            "Unknown",
        ],
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda instance: instance.status,
    ),
    IncusInstanceSensorDescription(
        key="cpu_usage",
        name="CPU usage",
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=2,
        performance=True,
        value_fn=lambda instance: instance.cpu_percent,
    ),
    IncusInstanceSensorDescription(
        key="cpu_cores",
        name="CPU cores",
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=2,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda instance: instance.cpu_cores,
    ),
    IncusInstanceSensorDescription(
        key="memory_usage",
        name="Memory usage",
        device_class=SensorDeviceClass.DATA_SIZE,
        native_unit_of_measurement=UnitOfInformation.BYTES,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=2,
        performance=True,
        value_fn=lambda instance: instance.memory_usage,
    ),
    IncusInstanceSensorDescription(
        key="memory_usage_percent",
        name="Memory usage percent",
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
        performance=True,
        value_fn=lambda instance: instance.memory_percent,
    ),
    IncusInstanceSensorDescription(
        key="memory_total",
        name="Memory total",
        device_class=SensorDeviceClass.DATA_SIZE,
        native_unit_of_measurement=UnitOfInformation.BYTES,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda instance: instance.memory_total,
    ),
    IncusInstanceSensorDescription(
        key="memory_peak",
        name="Memory peak",
        device_class=SensorDeviceClass.DATA_SIZE,
        native_unit_of_measurement=UnitOfInformation.BYTES,
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda instance: instance.memory_peak,
    ),
    IncusInstanceSensorDescription(
        key="swap_usage",
        name="Swap usage",
        device_class=SensorDeviceClass.DATA_SIZE,
        native_unit_of_measurement=UnitOfInformation.BYTES,
        state_class=SensorStateClass.MEASUREMENT,
        performance=True,
        value_fn=lambda instance: instance.memory_swap_usage,
    ),
    IncusInstanceSensorDescription(
        key="processes",
        name="Processes",
        state_class=SensorStateClass.MEASUREMENT,
        performance=True,
        value_fn=lambda instance: instance.processes,
    ),
    IncusInstanceSensorDescription(
        key="disk_usage",
        name="Disk usage",
        device_class=SensorDeviceClass.DATA_SIZE,
        native_unit_of_measurement=UnitOfInformation.BYTES,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=2,
        performance=True,
        value_fn=lambda instance: instance.disk_usage,
    ),
    IncusInstanceSensorDescription(
        key="disk_usage_percent",
        name="Disk usage percent",
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=2,
        performance=True,
        value_fn=lambda instance: instance.disk_percent,
    ),
    IncusInstanceSensorDescription(
        key="disk_total",
        name="Disk total",
        device_class=SensorDeviceClass.DATA_SIZE,
        native_unit_of_measurement=UnitOfInformation.BYTES,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda instance: instance.disk_total,
    ),
    IncusInstanceSensorDescription(
        key="disk_read",
        name="Disk read",
        device_class=SensorDeviceClass.DATA_SIZE,
        native_unit_of_measurement=UnitOfInformation.BYTES,
        state_class=SensorStateClass.TOTAL_INCREASING,
        entity_registry_enabled_default=False,
        performance=True,
        value_fn=lambda instance: instance.disk_read_bytes,
    ),
    IncusInstanceSensorDescription(
        key="disk_written",
        name="Disk written",
        device_class=SensorDeviceClass.DATA_SIZE,
        native_unit_of_measurement=UnitOfInformation.BYTES,
        state_class=SensorStateClass.TOTAL_INCREASING,
        entity_registry_enabled_default=False,
        performance=True,
        value_fn=lambda instance: instance.disk_written_bytes,
    ),
    IncusInstanceSensorDescription(
        key="network_received",
        name="Network received",
        device_class=SensorDeviceClass.DATA_SIZE,
        native_unit_of_measurement=UnitOfInformation.BYTES,
        state_class=SensorStateClass.TOTAL_INCREASING,
        suggested_display_precision=2,
        performance=True,
        value_fn=lambda instance: instance.network_rx_bytes,
    ),
    IncusInstanceSensorDescription(
        key="network_sent",
        name="Network sent",
        device_class=SensorDeviceClass.DATA_SIZE,
        native_unit_of_measurement=UnitOfInformation.BYTES,
        state_class=SensorStateClass.TOTAL_INCREASING,
        suggested_display_precision=2,
        performance=True,
        value_fn=lambda instance: instance.network_tx_bytes,
    ),
    IncusInstanceSensorDescription(
        key="uptime",
        name="Uptime",
        device_class=SensorDeviceClass.DURATION,
        native_unit_of_measurement=UnitOfTime.SECONDS,
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda instance: instance.uptime,
    ),
    IncusInstanceSensorDescription(
        key="ip_address",
        name="IP address",
        icon="mdi:ip",
        value_fn=lambda instance: instance.ip_address,
    ),
    IncusInstanceSensorDescription(
        key="instance_type",
        name="Instance type",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda instance: instance.instance_type,
    ),
)

VOLUME_SENSORS: tuple[IncusVolumeSensorDescription, ...] = (
    IncusVolumeSensorDescription(
        key="used",
        name="Used space",
        device_class=SensorDeviceClass.DATA_SIZE,
        native_unit_of_measurement=UnitOfInformation.BYTES,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=2,
        value_fn=lambda volume: volume.used,
    ),
    IncusVolumeSensorDescription(
        key="total",
        name="Total space",
        device_class=SensorDeviceClass.DATA_SIZE,
        native_unit_of_measurement=UnitOfInformation.BYTES,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda volume: volume.total or None,
    ),
    IncusVolumeSensorDescription(
        key="percent",
        name="Usage",
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
        value_fn=lambda volume: volume.percent,
    ),
    IncusVolumeSensorDescription(
        key="used_by",
        name="Used by",
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda volume: len(volume.used_by),
    ),
    IncusVolumeSensorDescription(
        key="content_type",
        name="Content type",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda volume: volume.content_type or None,
    ),
    IncusVolumeSensorDescription(
        key="volume_type",
        name="Volume type",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda volume: volume.volume_type or None,
    ),
    IncusVolumeSensorDescription(
        key="project",
        name="Project",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda volume: volume.project or None,
    ),
)

POOL_SENSORS: tuple[IncusPoolSensorDescription, ...] = (
    IncusPoolSensorDescription(
        key="used",
        name="Used space",
        device_class=SensorDeviceClass.DATA_SIZE,
        native_unit_of_measurement=UnitOfInformation.BYTES,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=2,
        value_fn=lambda pool: pool.used,
    ),
    IncusPoolSensorDescription(
        key="free",
        name="Free space",
        device_class=SensorDeviceClass.DATA_SIZE,
        native_unit_of_measurement=UnitOfInformation.BYTES,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=2,
        value_fn=lambda pool: pool.free,
    ),
    IncusPoolSensorDescription(
        key="total",
        name="Total space",
        device_class=SensorDeviceClass.DATA_SIZE,
        native_unit_of_measurement=UnitOfInformation.BYTES,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda pool: pool.total or None,
    ),
    IncusPoolSensorDescription(
        key="percent",
        name="Usage",
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
        value_fn=lambda pool: pool.percent,
    ),
    IncusPoolSensorDescription(
        key="inodes_used",
        name="Inodes used",
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda pool: pool.inodes_used,
    ),
    IncusPoolSensorDescription(
        key="inodes_total",
        name="Inodes total",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda pool: pool.inodes_total or None,
    ),
    IncusPoolSensorDescription(
        key="volumes",
        name="Volumes",
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda pool: pool.volume_count,
    ),
    IncusPoolSensorDescription(
        key="driver",
        name="Driver",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda pool: pool.driver or None,
    ),
    IncusPoolSensorDescription(
        key="status",
        name="Status",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda pool: pool.status or None,
    ),
    IncusPoolSensorDescription(
        key="source",
        name="Source",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda pool: pool.source or None,
    ),
    IncusPoolSensorDescription(
        key="description",
        name="Description",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda pool: pool.description or None,
    ),
)

SERVER_SENSORS: tuple[IncusServerSensorDescription, ...] = (
    IncusServerSensorDescription(
        key="instances_running",
        name="Instances running",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda data: sum(
            1 for instance in data.instances.values() if instance.is_active
        ),
    ),
    IncusServerSensorDescription(
        key="instances_total",
        name="Instances total",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda data: len(data.instances),
    ),
    IncusServerSensorDescription(
        key="volumes_total",
        name="Volumes total",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda data: len(data.volumes),
    ),
    IncusServerSensorDescription(
        key="pools_total",
        name="Storage pools",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda data: len(data.pools),
    ),
    IncusServerSensorDescription(
        key="server_version",
        name="Server version",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda data: data.server.version or None,
    ),
    IncusServerSensorDescription(
        key="api_version",
        name="API version",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda data: data.server.api_version or None,
    ),
    IncusServerSensorDescription(
        key="kernel_version",
        name="Kernel version",
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        value_fn=lambda data: data.server.kernel_version or None,
    ),
    IncusServerSensorDescription(
        key="storage_driver",
        name="Storage driver",
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        value_fn=lambda data: data.server.storage_driver or None,
    ),
    IncusServerSensorDescription(
        key="node_memory_used",
        name="Node memory used",
        device_class=SensorDeviceClass.DATA_SIZE,
        native_unit_of_measurement=UnitOfInformation.BYTES,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=2,
        hardware=True,
        value_fn=lambda data: data.resources.memory_used if data.resources else None,
    ),
    IncusServerSensorDescription(
        key="node_memory_total",
        name="Node memory total",
        device_class=SensorDeviceClass.DATA_SIZE,
        native_unit_of_measurement=UnitOfInformation.BYTES,
        entity_category=EntityCategory.DIAGNOSTIC,
        hardware=True,
        value_fn=lambda data: data.resources.memory_total if data.resources else None,
    ),
    IncusServerSensorDescription(
        key="node_memory_free",
        name="Node memory free",
        device_class=SensorDeviceClass.DATA_SIZE,
        native_unit_of_measurement=UnitOfInformation.BYTES,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=2,
        hardware=True,
        value_fn=lambda data: data.resources.memory_free if data.resources else None,
    ),
    IncusServerSensorDescription(
        key="node_memory_usage",
        name="Node memory usage",
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
        hardware=True,
        value_fn=lambda data: data.resources.memory_percent if data.resources else None,
    ),
    IncusServerSensorDescription(
        key="node_load_1m",
        name="Node load average (1m)",
        icon="mdi:gauge",
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=2,
        hardware=True,
        value_fn=lambda data: data.resources.load_1m if data.resources else None,
    ),
    IncusServerSensorDescription(
        key="node_load_5m",
        name="Node load average (5m)",
        icon="mdi:gauge",
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=2,
        entity_category=EntityCategory.DIAGNOSTIC,
        hardware=True,
        value_fn=lambda data: data.resources.load_5m if data.resources else None,
    ),
    IncusServerSensorDescription(
        key="node_load_10m",
        name="Node load average (10m)",
        icon="mdi:gauge",
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=2,
        entity_category=EntityCategory.DIAGNOSTIC,
        hardware=True,
        value_fn=lambda data: data.resources.load_10m if data.resources else None,
    ),
    IncusServerSensorDescription(
        key="node_processes",
        name="Node processes",
        state_class=SensorStateClass.MEASUREMENT,
        hardware=True,
        value_fn=lambda data: data.resources.processes if data.resources else None,
    ),
    IncusServerSensorDescription(
        key="node_cpu_model",
        name="Node CPU model",
        entity_category=EntityCategory.DIAGNOSTIC,
        hardware=True,
        value_fn=lambda data: (
            (data.resources.cpu_model or None) if data.resources else None
        ),
    ),
    IncusServerSensorDescription(
        key="node_cpu_cores",
        name="Node CPU cores",
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        hardware=True,
        value_fn=lambda data: (
            (data.resources.cpu_cores or None) if data.resources else None
        ),
    ),
    IncusServerSensorDescription(
        key="node_cpu_threads",
        name="Node CPU threads",
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        hardware=True,
        value_fn=lambda data: (
            (data.resources.cpu_threads or None) if data.resources else None
        ),
    ),
    IncusServerSensorDescription(
        key="node_cpu_architecture",
        name="Node CPU architecture",
        entity_category=EntityCategory.DIAGNOSTIC,
        hardware=True,
        value_fn=lambda data: (
            (data.resources.cpu_architecture or None) if data.resources else None
        ),
    ),
    IncusServerSensorDescription(
        key="node_network_cards",
        name="Node network cards",
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        hardware=True,
        value_fn=lambda data: data.resources.network_cards if data.resources else None,
    ),
    IncusServerSensorDescription(
        key="node_gpu_count",
        name="Node GPUs",
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        hardware=True,
        value_fn=lambda data: data.resources.gpu_count if data.resources else None,
    ),
    IncusServerSensorDescription(
        key="node_storage_disks",
        name="Node storage disks",
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        hardware=True,
        value_fn=lambda data: data.resources.storage_disks if data.resources else None,
    ),
    IncusServerSensorDescription(
        key="node_system_info",
        name="Node system",
        entity_category=EntityCategory.DIAGNOSTIC,
        hardware=True,
        value_fn=lambda data: (
            (data.resources.system_model or data.resources.system_vendor or None)
            if data.resources
            else None
        ),
    ),
    IncusServerSensorDescription(
        key="last_operation",
        name="Last operation",
        icon="mdi:clipboard-text-clock",
        value_fn=lambda data: (
            (data.operations.last.description or None)
            if data.operations and data.operations.last
            else None
        ),
    ),
    IncusServerSensorDescription(
        key="last_operation_status",
        name="Last operation status",
        icon="mdi:clipboard-check",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda data: (
            (data.operations.last.status or None)
            if data.operations and data.operations.last
            else None
        ),
    ),
    IncusServerSensorDescription(
        key="running_operations",
        name="Running operations",
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda data: data.operations.running if data.operations else None,
    ),
    IncusServerSensorDescription(
        key="failed_operations",
        name="Failed operations",
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda data: data.operations.failed if data.operations else None,
    ),
)


class IncusInstanceSensor(IncusInstanceEntity, SensorEntity):
    """A sensor that reports a metric of an Incus instance."""

    entity_description: IncusInstanceSensorDescription

    def __init__(
        self,
        coordinator: IncusCoordinator,
        entry: ConfigEntry,
        instance: InstanceData,
        description: IncusInstanceSensorDescription,
    ) -> None:
        """Initialise the sensor."""
        super().__init__(coordinator, entry, instance)
        self.entity_description = description
        self._attr_unique_id = f"{entry.entry_id}_{instance.key}_{description.key}"

    @property
    def native_value(self) -> Any:
        """Return the sensor value."""
        instance = self.instance
        if instance is None:
            return None
        return self.entity_description.value_fn(instance)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Expose PVE-style attributes and derived details."""
        instance = self.instance
        if instance is None:
            return {}
        key = self.entity_description.key
        if key == "status":
            return {
                "project": instance.project,
                "location": instance.location,
                "description": instance.description,
                "onboot": instance.autostart,
                "expected_state": "running" if instance.autostart else None,
                "state_matches_onboot": (
                    instance.status.lower() == "running" if instance.autostart else None
                ),
                "guest_os": instance.os_info.get("os"),
                "guest_os_version": instance.os_info.get("os_version"),
                "guest_kernel_version": instance.os_info.get("kernel_version"),
                "guest_hostname": instance.os_info.get("hostname"),
            }
        if key == "cpu_usage":
            attrs: dict[str, Any] = {
                "cores": instance.cpu_cores,
                "allocated_time_ns": instance.cpu_allocated_ns or None,
            }
            if instance.cpu_percent is not None and instance.cpu_cores:
                attrs["cpu_per_core"] = round(
                    instance.cpu_percent / instance.cpu_cores, 2
                )
            return attrs
        if key == "memory_usage":
            return {"usage_percent": instance.memory_percent}
        if key == "disk_usage":
            return {"usage_percent": instance.disk_percent}
        return {}


class IncusVolumeSensor(IncusVolumeEntity, SensorEntity):
    """A sensor that reports a metric of an Incus storage volume."""

    entity_description: IncusVolumeSensorDescription

    def __init__(
        self,
        coordinator: IncusCoordinator,
        entry: ConfigEntry,
        volume: VolumeData,
        description: IncusVolumeSensorDescription,
    ) -> None:
        """Initialise the sensor."""
        super().__init__(coordinator, entry, volume)
        self.entity_description = description
        self._attr_unique_id = f"{entry.entry_id}_{volume.key}_{description.key}"

    @property
    def native_value(self) -> Any:
        """Return the sensor value."""
        volume = self.volume
        if volume is None:
            return None
        return self.entity_description.value_fn(volume)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Expose volume details on the used-by counter."""
        volume = self.volume
        if volume is None or self.entity_description.key != "used_by":
            return {}
        return {
            "used_by": list(volume.used_by),
            "pool": volume.pool,
            "project": volume.project,
        }


class IncusPoolSensor(IncusPoolEntity, SensorEntity):
    """A sensor that reports a metric of an Incus storage pool."""

    entity_description: IncusPoolSensorDescription

    def __init__(
        self,
        coordinator: IncusCoordinator,
        entry: ConfigEntry,
        pool: PoolData,
        description: IncusPoolSensorDescription,
    ) -> None:
        """Initialise the sensor."""
        super().__init__(coordinator, entry, pool)
        self.entity_description = description
        self._attr_unique_id = f"{entry.entry_id}_{pool.name}_{description.key}"

    @property
    def native_value(self) -> Any:
        """Return the sensor value."""
        pool = self.pool
        if pool is None:
            return None
        return self.entity_description.value_fn(pool)


class IncusServerSensor(IncusBaseEntity, SensorEntity):
    """A sensor that reports a metric of the Incus server."""

    entity_description: IncusServerSensorDescription

    def __init__(
        self,
        coordinator: IncusCoordinator,
        entry: ConfigEntry,
        description: IncusServerSensorDescription,
    ) -> None:
        """Initialise the sensor."""
        super().__init__(coordinator, entry)
        self.entity_description = description
        self._attr_device_info = self.hub_device_info
        self._attr_unique_id = f"{entry.entry_id}_server_{description.key}"

    @property
    def native_value(self) -> Any:
        """Return the sensor value."""
        if self.coordinator.data is None:
            return None
        return self.entity_description.value_fn(self.coordinator.data)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Expose operation/hardware details as attributes."""
        data = self.coordinator.data
        if data is None:
            return {}
        key = self.entity_description.key
        if key == "last_operation" and data.operations and data.operations.last:
            op = data.operations.last
            return {
                "id": op.id,
                "status": op.status,
                "status_code": op.status_code,
                "operation_class": op.operation_class,
                "created_at": op.created_at,
                "updated_at": op.updated_at,
                "duration_seconds": op.duration,
                "error": op.error or None,
                "progress": op.progress,
                "resources": op.resources,
                "location": op.location,
            }
        if key == "node_system_info" and data.resources:
            res = data.resources
            return {
                "vendor": res.system_vendor or None,
                "serial": res.system_serial or None,
                "uuid": res.system_uuid or None,
                "system_type": res.system_type or None,
            }
        if key == "node_cpu_model" and data.resources:
            res = data.resources
            return {
                "architecture": res.cpu_architecture or None,
                "sockets": res.cpu_sockets,
                "cores": res.cpu_cores,
                "threads": res.cpu_threads,
            }
        return {}


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up the Incus sensors."""
    coordinator: IncusCoordinator = entry.runtime_data

    enable_volume_sensors = entry.options.get(CONF_ENABLE_VOLUME_SENSORS, False)
    enable_pool_sensors = entry.options.get(CONF_ENABLE_POOL_SENSORS, False)
    enable_diagnostics = entry.options.get(CONF_ENABLE_DIAGNOSTIC_SENSORS, True)
    enable_hardware = entry.options.get(CONF_ENABLE_HARDWARE_SENSORS, True)

    def _include_diagnostic(description: Any) -> bool:
        return (
            enable_diagnostics
            or getattr(description, "entity_category", None)
            != EntityCategory.DIAGNOSTIC
        )

    if entry.options.get(CONF_ENABLE_INSTANCE_SENSORS, True):
        enabled = tuple(
            description
            for description in INSTANCE_SENSORS
            if (
                not description.performance
                or entry.options.get(CONF_ENABLE_PERFORMANCE_SENSORS, True)
            )
            and _include_diagnostic(description)
        )
        instance_discoverer = EntityDiscoverer(
            hass,
            coordinator,
            async_add_entities,
            items_fn=lambda data: (
                instance
                for instance in data.instances.values()
                if instance_selected(entry, instance)
            ),
            key_fn=lambda instance: instance.key,
            factory=lambda instance: [
                IncusInstanceSensor(coordinator, entry, instance, description)
                for description in enabled
            ],
        )
        instance_discoverer()
        entry.async_on_unload(coordinator.async_add_listener(instance_discoverer))

    if enable_volume_sensors:
        volume_descriptions = tuple(
            description
            for description in VOLUME_SENSORS
            if _include_diagnostic(description)
        )
        volume_discoverer = EntityDiscoverer(
            hass,
            coordinator,
            async_add_entities,
            items_fn=lambda data: (
                volume
                for volume in data.volumes.values()
                if volume_selected(entry, volume)
            ),
            key_fn=lambda volume: volume.key,
            factory=lambda volume: [
                IncusVolumeSensor(coordinator, entry, volume, description)
                for description in volume_descriptions
            ],
        )
        volume_discoverer()
        entry.async_on_unload(coordinator.async_add_listener(volume_discoverer))

    if enable_pool_sensors:
        pool_descriptions = tuple(
            description
            for description in POOL_SENSORS
            if _include_diagnostic(description)
        )
        pool_discoverer = EntityDiscoverer(
            hass,
            coordinator,
            async_add_entities,
            items_fn=lambda data: (
                pool for pool in data.pools.values() if pool_selected(entry, pool)
            ),
            key_fn=lambda pool: pool.name,
            factory=lambda pool: [
                IncusPoolSensor(coordinator, entry, pool, description)
                for description in pool_descriptions
            ],
        )
        pool_discoverer()
        entry.async_on_unload(coordinator.async_add_listener(pool_discoverer))

    # Server (hub) sensors are always created, once. Storage aggregate counts
    # follow the same opt-in as the storage entities themselves.
    async_add_entities(
        [
            IncusServerSensor(coordinator, entry, description)
            for description in SERVER_SENSORS
            if (not description.hardware or enable_hardware)
            and _include_diagnostic(description)
            and (description.key != "volumes_total" or enable_volume_sensors)
            and (description.key != "pools_total" or enable_pool_sensors)
        ]
    )
