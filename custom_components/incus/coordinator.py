"""Data update coordinator for the Incus integration."""

from __future__ import annotations

import asyncio
import logging
import re
import time
from dataclasses import dataclass, field
from datetime import timedelta
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import (
    DataUpdateCoordinator,
    UpdateFailed,
)
from homeassistant.util import dt as dt_util

from .const import (
    ACTIVE_STATUSES,
    CONF_ALL_PROJECTS,
    CONF_UPDATE_INTERVAL,
    DEFAULT_UPDATE_INTERVAL,
    DOMAIN,
)
from .incus_client import (
    IncusAuthError,
    IncusClient,
    IncusError,
)

_LOGGER = logging.getLogger(__name__)


@dataclass(slots=True)
class InstanceData:
    """Normalised information about a single Incus instance."""

    key: str
    name: str
    project: str
    instance_type: str
    status: str
    status_code: int
    location: str
    description: str
    created_at: str | None
    last_used_at: str | None
    cpu_usage_ns: int
    cpu_allocated_ns: int
    cpu_percent: float | None
    memory_usage: int
    memory_peak: int
    memory_total: int
    memory_swap_usage: int
    memory_percent: float | None
    processes: int
    pid: int
    disk_usage: int
    disk_total: int
    disk_percent: float | None
    disk_read_bytes: int
    disk_written_bytes: int
    network_rx_bytes: int
    network_tx_bytes: int
    ip_address: str | None
    started_at: str | None
    uptime: int | None
    cpu_cores: float | None
    autostart: bool
    os_info: dict[str, str]

    @property
    def is_active(self) -> bool:
        """Return True when the instance is running (or frozen)."""
        return self.status in ACTIVE_STATUSES


@dataclass(slots=True)
class VolumeData:
    """Normalised information about a single storage volume."""

    key: str
    name: str
    pool: str
    volume_type: str
    content_type: str
    project: str
    used_by: list[str]
    used: int
    total: int
    percent: float | None


@dataclass(slots=True)
class PoolData:
    """Normalised information about a storage pool."""

    name: str
    driver: str
    status: str
    used: int
    total: int
    free: int
    percent: float | None
    inodes_used: int
    inodes_total: int
    volume_count: int
    source: str
    description: str


@dataclass(slots=True)
class ServerResources:
    """Static hardware and load information reported by /1.0/resources."""

    cpu_model: str
    cpu_architecture: str
    cpu_sockets: int
    cpu_cores: int
    cpu_threads: int
    memory_total: int
    memory_used: int
    memory_free: int
    memory_percent: float | None
    load_1m: float | None
    load_5m: float | None
    load_10m: float | None
    processes: int
    network_cards: int
    gpu_count: int
    storage_disks: int
    usb_devices: int
    system_vendor: str
    system_model: str
    system_serial: str
    system_uuid: str
    system_type: str


@dataclass(slots=True)
class OperationData:
    """Normalised information about a single Incus operation."""

    id: str
    description: str
    status: str
    status_code: int
    operation_class: str
    created_at: str | None
    updated_at: str | None
    duration: float | None
    error: str
    resources: dict[str, list[str]]
    location: str
    progress: float | None


@dataclass(slots=True)
class OperationsData:
    """Summary of all operations known to the Incus server."""

    last: OperationData | None
    running: int
    failed: int
    total: int


@dataclass(slots=True)
class ServerData:
    """Normalised information about the Incus server."""

    name: str
    version: str
    api_version: str
    driver: str
    storage_driver: str
    kernel: str
    kernel_version: str
    os_name: str
    os_version: str
    clustered: bool
    auth: str
    certificate_fingerprint: str | None
    api_extensions: list[str] = field(default_factory=list)


@dataclass(slots=True)
class IncusData:
    """All data gathered on a single poll."""

    server: ServerData
    instances: dict[str, InstanceData]
    volumes: dict[str, VolumeData]
    pools: dict[str, PoolData]
    resources: ServerResources | None = None
    operations: OperationsData | None = None


_SIZE_RE = re.compile(r"^\s*(\d+(?:\.\d+)?)\s*([kKmMgGtTpPeE]?i?[bB]?)\s*$")
_SIZE_FACTORS = {
    "": 1,
    "b": 1,
    "k": 1024,
    "kb": 1024,
    "ki": 1024,
    "kib": 1024,
    "m": 1024**2,
    "mb": 1024**2,
    "mi": 1024**2,
    "mib": 1024**2,
    "g": 1024**3,
    "gb": 1024**3,
    "gi": 1024**3,
    "gib": 1024**3,
    "t": 1024**4,
    "tb": 1024**4,
    "ti": 1024**4,
    "tib": 1024**4,
    "p": 1024**5,
    "pb": 1024**5,
    "pi": 1024**5,
    "pib": 1024**5,
    "e": 1024**6,
    "eb": 1024**6,
    "ei": 1024**6,
    "eib": 1024**6,
}


def _int(value: Any) -> int:
    """Best effort conversion to int."""
    try:
        return int(value)
    except (TypeError, ValueError):
        return 0


def _parse_size(value: Any) -> int | None:
    """Parse an Incus size string (for example ``1GiB``) into bytes."""
    if value is None:
        return None
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return int(value) if value >= 0 else None
    if not isinstance(value, str):
        return None
    match = _SIZE_RE.match(value)
    if match is None:
        return None
    number, unit = match.groups()
    factor = _SIZE_FACTORS.get(unit.lower())
    if factor is None:
        return None
    return int(float(number) * factor)


def _percent(used: int, total: int) -> float | None:
    if not total:
        return None
    return round(used / total * 100, 2)


def _float(value: Any) -> float | None:
    """Best effort conversion to float, keeping None for missing values."""
    if value is None or isinstance(value, bool):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _parse_bool(value: Any) -> bool:
    """Interpret the boolean-like strings used in Incus configuration."""
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return value != 0
    if isinstance(value, str):
        return value.strip().lower() in ("1", "true", "yes", "on")
    return False


def _parse_cpu_cores(value: Any) -> float | None:
    """Parse an Incus ``limits.cpu`` value (for example ``4`` or ``0-3``)."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value) if value > 0 else None
    if not isinstance(value, str):
        return None
    text = value.strip()
    if not text:
        return None
    try:
        if "-" in text or "," in text:
            total = 0
            for part in text.split(","):
                part = part.strip()
                if not part:
                    continue
                if "-" in part:
                    start, end = part.split("-", 1)
                    first, last = int(start), int(end)
                    if last < first:
                        return None
                    total += last - first + 1
                else:
                    int(part)
                    total += 1
            return float(total) if total > 0 else None
        number = float(text)
        return number if number > 0 else None
    except ValueError:
        return None


def _parse_instance(
    raw: dict[str, Any], pool_totals: dict[str, int] | None = None
) -> InstanceData:
    state: dict[str, Any] = raw.get("state") or {}
    cpu: dict[str, Any] = state.get("cpu") or {}
    memory: dict[str, Any] = state.get("memory") or {}
    disk: dict[str, Any] = state.get("disk") or {}
    network: dict[str, Any] = state.get("network") or {}
    config: dict[str, Any] = raw.get("expanded_config") or raw.get("config") or {}
    devices: dict[str, Any] = raw.get("expanded_devices") or raw.get("devices") or {}

    name = raw.get("name", "")
    project = raw.get("project") or "default"

    disk_usage = 0
    disk_total = 0
    disk_read = 0
    disk_written = 0
    for device_name, entry in disk.items():
        disk_usage += _int(entry.get("usage"))
        total = _int(entry.get("total"))
        if not total and pool_totals:
            device = devices.get(device_name)
            if isinstance(device, dict):
                total = pool_totals.get(device.get("pool"), 0)
        disk_total += total
        counters = entry.get("counters") or {}
        disk_read += _int(counters.get("bytes_read"))
        disk_written += _int(counters.get("bytes_written"))

    network_rx = 0
    network_tx = 0
    ip_address: str | None = None
    for interface in network.values():
        counters = interface.get("counters") or {}
        network_rx += _int(counters.get("bytes_received"))
        network_tx += _int(counters.get("bytes_sent"))
        if ip_address is None:
            for address in interface.get("addresses") or []:
                if address.get("family") == "inet" and address.get("scope") == "global":
                    ip_address = address.get("address")
                    break

    memory_usage = _int(memory.get("usage"))
    memory_total = _int(memory.get("total"))
    if not memory_total:
        memory_total = _parse_size(config.get("limits.memory")) or 0
    cpu_allocated_ns = _int(cpu.get("allocated_time"))
    cpu_cores = _parse_cpu_cores(config.get("limits.cpu"))
    if cpu_cores is None and cpu_allocated_ns > 0:
        cpu_cores = round(cpu_allocated_ns / 1_000_000_000, 2)
    autostart = _parse_bool(config.get("boot.autostart"))
    os_raw = state.get("os_info") or {}
    os_info = (
        {
            str(key): str(value)
            for key, value in os_raw.items()
            if value not in (None, "")
        }
        if isinstance(os_raw, dict)
        else {}
    )

    status = state.get("status") or raw.get("status") or "Unknown"
    started_at = state.get("started_at")
    uptime: int | None = None
    if status in ACTIVE_STATUSES and started_at:
        started = dt_util.parse_datetime(started_at)
        if started is not None:
            uptime = max(0, int((dt_util.utcnow() - started).total_seconds()))

    return InstanceData(
        key=f"{project}/{name}",
        name=name,
        project=project,
        instance_type=raw.get("type", "container"),
        status=status,
        status_code=_int(raw.get("status_code") or state.get("status_code")),
        location=raw.get("location") or "",
        description=raw.get("description") or "",
        created_at=raw.get("created_at"),
        last_used_at=raw.get("last_used_at"),
        cpu_usage_ns=_int(cpu.get("usage")),
        cpu_allocated_ns=cpu_allocated_ns,
        cpu_percent=None,
        memory_usage=memory_usage,
        memory_peak=_int(memory.get("usage_peak")),
        memory_total=memory_total,
        memory_swap_usage=_int(memory.get("swap_usage")),
        memory_percent=_percent(memory_usage, memory_total),
        processes=_int(state.get("processes")),
        pid=_int(state.get("pid")),
        disk_usage=disk_usage,
        disk_total=disk_total,
        disk_percent=_percent(disk_usage, disk_total),
        disk_read_bytes=disk_read,
        disk_written_bytes=disk_written,
        network_rx_bytes=network_rx,
        network_tx_bytes=network_tx,
        ip_address=ip_address,
        started_at=started_at,
        uptime=uptime,
        cpu_cores=cpu_cores,
        autostart=autostart,
        os_info=os_info,
    )


def _parse_volume(raw: dict[str, Any], pool: str) -> VolumeData:
    state: dict[str, Any] = raw.get("state") or {}
    usage: dict[str, Any] = state.get("usage") or {}
    used = _int(usage.get("used"))
    total = _int(usage.get("total"))
    name = raw.get("name", "")
    return VolumeData(
        key=f"{pool}/{name}",
        name=name,
        pool=pool,
        volume_type=raw.get("type", "custom"),
        content_type=raw.get("content_type") or "filesystem",
        project=raw.get("project") or "default",
        used_by=list(raw.get("used_by") or []),
        used=used,
        total=total,
        percent=_percent(used, total),
    )


def _parse_pool(
    raw: dict[str, Any], resources: dict[str, Any], volume_count: int
) -> PoolData:
    space: dict[str, Any] = resources.get("space") or {}
    inodes: dict[str, Any] = resources.get("inodes") or {}
    config: dict[str, Any] = raw.get("config") or {}
    used = _int(space.get("used"))
    total = _int(space.get("total"))
    return PoolData(
        name=raw.get("name", ""),
        driver=raw.get("driver", ""),
        status=raw.get("status", ""),
        used=used,
        total=total,
        free=max(0, total - used),
        percent=_percent(used, total),
        inodes_used=_int(inodes.get("used")),
        inodes_total=_int(inodes.get("total")),
        volume_count=volume_count,
        source=str(config.get("source") or config.get("path") or ""),
        description=str(raw.get("description") or ""),
    )


def _parse_resources(raw: dict[str, Any]) -> ServerResources:
    cpu: dict[str, Any] = raw.get("cpu") or {}
    sockets = [s for s in (cpu.get("sockets") or []) if isinstance(s, dict)]
    cores = 0
    threads = 0
    model = ""
    for socket in sockets:
        socket_cores = socket.get("cores") or []
        cores += len(socket_cores)
        for core in socket_cores:
            if isinstance(core, dict):
                threads += len(core.get("threads") or [])
        if not model:
            model = str(socket.get("name") or "")

    memory: dict[str, Any] = raw.get("memory") or {}
    memory_total = _int(memory.get("total"))
    memory_used = _int(memory.get("used"))
    memory_free = max(0, memory_total - memory_used)

    load: dict[str, Any] = raw.get("load") or {}
    storage: dict[str, Any] = raw.get("storage") or {}
    network: dict[str, Any] = raw.get("network") or {}
    gpu: dict[str, Any] = raw.get("gpu") or {}
    usb: dict[str, Any] = raw.get("usb") or {}
    system: dict[str, Any] = raw.get("system") or {}

    return ServerResources(
        cpu_model=model,
        cpu_architecture=str(cpu.get("architecture") or ""),
        cpu_sockets=len(sockets),
        cpu_cores=cores,
        cpu_threads=_int(cpu.get("total")) or threads,
        memory_total=memory_total,
        memory_used=memory_used,
        memory_free=memory_free,
        memory_percent=_percent(memory_used, memory_total),
        load_1m=_float(load.get("average1min")),
        load_5m=_float(load.get("average5min")),
        load_10m=_float(load.get("average10min")),
        processes=_int(load.get("processes")),
        network_cards=len(network.get("cards") or []),
        gpu_count=len(gpu.get("cards") or []),
        storage_disks=len(storage.get("disks") or []),
        usb_devices=len(usb.get("devices") or []) or _int(usb.get("total")),
        system_vendor=str(system.get("vendor") or ""),
        system_model=str(system.get("product") or ""),
        system_serial=str(system.get("serial") or ""),
        system_uuid=str(system.get("uuid") or ""),
        system_type=str(system.get("type") or ""),
    )


def _parse_operation(raw: dict[str, Any]) -> OperationData:
    metadata: dict[str, Any] = raw.get("metadata") or {}
    progress = metadata.get("progress") if isinstance(metadata, dict) else None
    progress_value = _float(progress)

    created_raw = raw.get("created_at")
    updated_raw = raw.get("updated_at")
    duration: float | None = None
    created = dt_util.parse_datetime(str(created_raw)) if created_raw else None
    updated = dt_util.parse_datetime(str(updated_raw)) if updated_raw else None
    if created is not None:
        end = updated or dt_util.utcnow()
        try:
            duration = max(0.0, (end - created).total_seconds())
        except TypeError:
            duration = None

    resources_raw = raw.get("resources") or {}
    resources = (
        {
            str(key): [str(item) for item in value]
            for key, value in resources_raw.items()
        }
        if isinstance(resources_raw, dict)
        else {}
    )
    return OperationData(
        id=str(raw.get("id") or ""),
        description=str(raw.get("description") or ""),
        status=str(raw.get("status") or ""),
        status_code=_int(raw.get("status_code")),
        operation_class=str(raw.get("class") or ""),
        created_at=str(created_raw) if created_raw else None,
        updated_at=str(updated_raw) if updated_raw else None,
        duration=duration,
        error=str(raw.get("err") or ""),
        resources=resources,
        location=str(raw.get("location") or ""),
        progress=progress_value,
    )


def _parse_operations(raw: Any) -> OperationsData:
    entries: list[dict[str, Any]] = []
    if isinstance(raw, dict):
        for status, operations in raw.items():
            if not isinstance(operations, list):
                continue
            for operation in operations:
                if isinstance(operation, dict):
                    entries.append(
                        {**operation, "status": operation.get("status") or status}
                    )
    elif isinstance(raw, list):
        entries.extend(item for item in raw if isinstance(item, dict))

    operations = [_parse_operation(entry) for entry in entries]
    operations.sort(key=lambda op: (op.updated_at or op.created_at or "", op.id))
    running = sum(
        1
        for op in operations
        if op.status.lower() in ("running", "pending", "cancelling")
    )
    failed = sum(
        1
        for op in operations
        if op.status.lower() in ("failure", "failed", "error") or op.error
    )
    return OperationsData(
        last=operations[-1] if operations else None,
        running=running,
        failed=failed,
        total=len(operations),
    )


def _parse_server(raw: dict[str, Any]) -> ServerData:
    environment: dict[str, Any] = raw.get("environment") or {}
    return ServerData(
        name=environment.get("server_name") or "Incus",
        version=environment.get("server_version") or "",
        api_version=raw.get("api_version") or "",
        driver=environment.get("driver") or "",
        storage_driver=environment.get("storage") or "",
        kernel=environment.get("kernel") or "",
        kernel_version=environment.get("kernel_version") or "",
        os_name=environment.get("os_name") or "",
        os_version=environment.get("os_version") or "",
        clustered=bool(environment.get("server_clustered")),
        auth=raw.get("auth") or "trusted",
        certificate_fingerprint=environment.get("certificate_fingerprint"),
        api_extensions=list(raw.get("api_extensions") or []),
    )


class IncusCoordinator(DataUpdateCoordinator[IncusData]):
    """Polls an Incus server and normalises the results."""

    def __init__(
        self,
        hass: HomeAssistant,
        entry: ConfigEntry,
        client: IncusClient,
    ) -> None:
        """Initialise the coordinator."""
        self.entry = entry
        self.client = client
        self.all_projects = entry.options.get(CONF_ALL_PROJECTS, False)
        # Device registry id of the hub (server) device. It is filled in by
        # ``async_setup_entry`` once the device has been created, so that child
        # devices can reference it through ``via_device_id``.
        self.hub_device_id: str | None = None
        # Keeps the previous CPU sample so we can turn the cumulative counter
        # into a percentage: {instance_key: (usage_ns, monotonic_ts)}.
        self._cpu_samples: dict[str, tuple[int, float]] = {}
        # Tracks the peak memory usage per active boot: {key: (peak, started_at)}.
        # Used as a fallback when the server does not report usage_peak
        # (for example QEMU instances without a full guest agent).
        self._memory_peaks: dict[str, tuple[int, str | None]] = {}

        update_interval = timedelta(
            seconds=entry.options.get(CONF_UPDATE_INTERVAL, DEFAULT_UPDATE_INTERVAL)
        )

        self.configuration_url: str | None = None
        if client.params.connection_type == "tls" and client.params.host:
            scheme = "https" if client.params.port != 80 else "http"
            self.configuration_url = (
                f"{scheme}://{client.params.host}:{client.params.port}"
            )

        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            update_interval=update_interval,
            config_entry=entry,
        )

    # ------------------------------------------------------------------
    # Data collection
    # ------------------------------------------------------------------
    async def _async_update_data(self) -> IncusData:
        """Fetch the latest data from the Incus server.

        Sections are refreshed independently: a failure in one area keeps the
        previous valid data for that area while unrelated sections continue to
        update (partial-failure resilience).
        """
        previous = self.data

        # Server -------------------------------------------------------
        try:
            server = _parse_server(await self.client.async_get_server())
        except IncusAuthError as err:
            raise ConfigEntryAuthFailed(str(err)) from err
        except IncusError as err:
            if previous is None:
                raise UpdateFailed(str(err)) from err
            _LOGGER.warning("Using cached server data: %s", err)
            server = previous.server

        # Resources (optional; older servers may not expose the extension) --
        resources = previous.resources if previous is not None else None
        try:
            resources = _parse_resources(await self.client.async_get_resources())
        except IncusError as err:
            # Optional endpoint: restricted clients may be denied access. Keep
            # the previous (or no) data instead of blocking the integration.
            _LOGGER.debug(
                "Unable to read server resources (optional): %s: %s",
                type(err).__name__,
                err,
            )

        # Operations (optional) ---------------------------------------
        operations = previous.operations if previous is not None else None
        try:
            operations = _parse_operations(
                await self.client.async_get_operations(all_projects=self.all_projects)
            )
        except IncusError as err:
            _LOGGER.debug(
                "Unable to read server operations (optional): %s: %s",
                type(err).__name__,
                err,
            )

        # Storage ------------------------------------------------------
        pools: dict[str, PoolData] = previous.pools if previous is not None else {}
        volumes: dict[str, VolumeData] = (
            previous.volumes if previous is not None else {}
        )
        try:
            pools_raw = await self.client.async_get_storage_pools()
        except IncusAuthError as err:
            raise ConfigEntryAuthFailed(str(err)) from err
        except IncusError as err:
            _LOGGER.warning("Using cached storage data: %s", err)
        else:
            new_pools: dict[str, PoolData] = {}
            new_volumes: dict[str, VolumeData] = {}
            pool_results = await asyncio.gather(
                *(self._async_collect_pool(raw) for raw in pools_raw),
                return_exceptions=True,
            )
            for raw, result in zip(pools_raw, pool_results, strict=True):
                if isinstance(result, Exception):
                    _LOGGER.warning(
                        "Error collecting storage pool %s: %s",
                        raw.get("name", ""),
                        result,
                    )
                    pool_name = raw.get("name", "")
                    if previous is not None and pool_name in previous.pools:
                        new_pools[pool_name] = previous.pools[pool_name]
                        for volume in previous.volumes.values():
                            if volume.pool == pool_name:
                                new_volumes[volume.key] = volume
                    continue
                pool, pool_volumes = result
                new_pools[pool.name] = pool
                for volume in pool_volumes:
                    new_volumes[volume.key] = volume
            pools, volumes = new_pools, new_volumes

        pool_totals = {name: pool.total for name, pool in pools.items()}

        # Instances ----------------------------------------------------
        instances: dict[str, InstanceData] = (
            previous.instances if previous is not None else {}
        )
        try:
            instances_raw = await self.client.async_get_instances(
                all_projects=self.all_projects
            )
        except IncusAuthError as err:
            raise ConfigEntryAuthFailed(str(err)) from err
        except IncusError as err:
            if previous is None:
                raise UpdateFailed(str(err)) from err
            _LOGGER.warning("Using cached instance data: %s", err)
        else:
            instances = await self._async_build_instances(instances_raw, pool_totals)

        return IncusData(
            server=server,
            instances=instances,
            volumes=volumes,
            pools=pools,
            resources=resources,
            operations=operations,
        )

    async def _async_build_instances(
        self,
        instances_raw: list[dict[str, Any]],
        pool_totals: dict[str, int],
    ) -> dict[str, InstanceData]:
        """Fetch/parse instance state and update rolling samples."""
        now = time.monotonic()
        instances: dict[str, InstanceData] = {}
        for raw in instances_raw:
            instance = _parse_instance(raw, pool_totals)
            if raw.get("state") is None:
                # Fall back to an explicit state call when the server did not
                # inline the state with recursion=2.
                try:
                    state = await self.client.async_get_instance_state(
                        instance.name, project=instance.project
                    )
                except IncusError:
                    state = {}
                raw = {**raw, "state": state}
                instance = _parse_instance(raw, pool_totals)
            self._apply_cpu_percent(instance, now)
            self._apply_memory_peak(instance)
            instances[instance.key] = instance

        # Drop stale samples so the dicts cannot grow forever.
        for key in set(self._cpu_samples) - set(instances):
            self._cpu_samples.pop(key, None)
        for key in set(self._memory_peaks) - set(instances):
            self._memory_peaks.pop(key, None)
        return instances

    async def _async_collect_pool(
        self, raw: dict[str, Any]
    ) -> tuple[PoolData, list[VolumeData]]:
        """Collect resources and volumes for a single storage pool."""
        pool_name = raw.get("name", "")
        resources: dict[str, Any] = {}
        volumes_raw: list[dict[str, Any]] = []

        try:
            resources = await self.client.async_get_storage_pool_resources(pool_name)
        except IncusError as err:
            _LOGGER.debug("Unable to read resources for pool %s: %s", pool_name, err)

        try:
            volumes_raw = await self.client.async_get_storage_pool_volumes(
                pool_name, all_projects=self.all_projects
            )
        except IncusError as err:
            _LOGGER.debug("Unable to read volumes for pool %s: %s", pool_name, err)

        volumes: list[VolumeData] = []
        for volume_raw in volumes_raw:
            volume = _parse_volume(volume_raw, pool_name)
            if volume_raw.get("state") is None and volume.volume_type == "custom":
                try:
                    state = await self.client.async_get_storage_pool_volume_state(
                        pool_name,
                        volume.volume_type,
                        volume.name,
                        project=volume.project,
                    )
                    volume = _parse_volume({**volume_raw, "state": state}, pool_name)
                except IncusError:
                    pass
            volumes.append(volume)

        pool = _parse_pool(raw, resources, len(volumes))
        return pool, volumes

    def _apply_cpu_percent(self, instance: InstanceData, now: float) -> None:
        """Turn the cumulative CPU counter into a percentage."""
        previous = self._cpu_samples.get(instance.key)
        self._cpu_samples[instance.key] = (instance.cpu_usage_ns, now)

        if previous is None or not instance.is_active:
            return

        prev_usage, prev_ts = previous
        elapsed = now - prev_ts
        delta = instance.cpu_usage_ns - prev_usage
        if elapsed <= 0 or delta < 0:
            return

        # ``allocated_time`` is the CPU time available per second (ns). When the
        # server does not expose it, fall back to a single core.
        capacity_ns_per_second = instance.cpu_allocated_ns or 1_000_000_000
        instance.cpu_percent = round(
            delta / (elapsed * capacity_ns_per_second) * 100, 2
        )

    def _apply_memory_peak(self, instance: InstanceData) -> None:
        """Fill in a missing memory peak from the highest observed usage."""
        if not instance.is_active:
            self._memory_peaks.pop(instance.key, None)
            return

        previous = self._memory_peaks.get(instance.key)
        if previous is None or previous[1] != instance.started_at:
            tracked = 0
        else:
            tracked = previous[0]

        peak = max(instance.memory_peak, tracked, instance.memory_usage)
        self._memory_peaks[instance.key] = (peak, instance.started_at)
        instance.memory_peak = peak

    # ------------------------------------------------------------------
    # Actions
    # ------------------------------------------------------------------
    async def async_instance_action(
        self,
        name: str,
        action: str,
        *,
        project: str | None = None,
        force: bool = False,
        timeout: int = 30,
        stateful: bool = False,
    ) -> None:
        """Execute a state change against an instance and refresh."""
        await self.client.async_set_instance_state(
            name,
            action,
            project=project,
            force=force,
            timeout=timeout,
            stateful=stateful,
        )
        await self.async_request_refresh()

    def find_instance(
        self, name: str, project: str | None = None
    ) -> InstanceData | None:
        """Look up an instance by name (optionally scoped to a project)."""
        if not self.data:
            return None
        if project is not None:
            return self.data.instances.get(f"{project}/{name}")
        for instance in self.data.instances.values():
            if instance.name == name:
                return instance
        return None
