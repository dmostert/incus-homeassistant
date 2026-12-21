"""Config and options flow for the Incus integration."""

from __future__ import annotations

import logging
from typing import Any

import voluptuous as vol
from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.selector import (
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)

from .const import (
    CONF_ALL_PROJECTS,
    CONF_CA_CERT,
    CONF_CLIENT_CERT,
    CONF_CLIENT_KEY,
    CONF_CONNECTION_TYPE,
    CONF_ENABLE_CONTROLS,
    CONF_ENABLE_DIAGNOSTIC_SENSORS,
    CONF_ENABLE_HARDWARE_SENSORS,
    CONF_ENABLE_INSTANCE_SENSORS,
    CONF_ENABLE_PERFORMANCE_SENSORS,
    CONF_ENABLE_POOL_SENSORS,
    CONF_ENABLE_VOLUME_SENSORS,
    CONF_HOST,
    CONF_PORT,
    CONF_SELECTED_INSTANCES,
    CONF_SELECTED_POOLS,
    CONF_SELECTED_PROJECTS,
    CONF_SELECTED_VOLUMES,
    CONF_SOCKET_PATH,
    CONF_UPDATE_INTERVAL,
    CONF_VERIFY_SSL,
    CONNECTION_TLS,
    CONNECTION_UNIX,
    DEFAULT_PORT,
    DEFAULT_SOCKET_PATH,
    DEFAULT_UPDATE_INTERVAL,
    DOMAIN,
    MAX_UPDATE_INTERVAL,
    MIN_UPDATE_INTERVAL,
    NAME,
)
from .incus_client import (
    IncusAPIError,
    IncusAuthError,
    IncusClient,
    IncusConnectionError,
    IncusConnectionParams,
    IncusError,
    describe_connection,
)

_LOGGER = logging.getLogger(__name__)


def _connection_label(params: IncusConnectionParams) -> str:
    if params.connection_type == CONNECTION_UNIX:
        return f"unix://{params.socket_path or DEFAULT_SOCKET_PATH}"
    return f"https://{params.host}:{params.port}"


def _error_detail(err: Exception) -> str:
    """Return a concise, log-safe error description for the form."""
    message = str(err).strip()
    if isinstance(err, IncusAPIError):
        details = [message or "Incus API error"]
        if err.status_code is not None:
            details.append(f"HTTP {err.status_code}")
        if err.error_code is not None:
            details.append(f"error code {err.error_code}")
        return f"{type(err).__name__}: {', '.join(details)}"
    if message:
        return f"{type(err).__name__}: {message}"
    return type(err).__name__


_PEM_TEXT = TextSelector(TextSelectorConfig(multiline=True, type=TextSelectorType.TEXT))
_PEM_SECRET = TextSelector(
    TextSelectorConfig(multiline=True, type=TextSelectorType.PASSWORD)
)

TLS_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_HOST): cv.string,
        vol.Required(CONF_PORT, default=DEFAULT_PORT): cv.port,
        vol.Optional(CONF_VERIFY_SSL, default=True): cv.boolean,
        vol.Required(CONF_CLIENT_CERT): _PEM_TEXT,
        vol.Optional(CONF_CLIENT_KEY, default=""): _PEM_SECRET,
        vol.Optional(CONF_CA_CERT, default=""): _PEM_TEXT,
    }
)

UNIX_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_SOCKET_PATH, default=DEFAULT_SOCKET_PATH): cv.string,
    }
)


async def _async_validate_connection(
    hass: HomeAssistant, params: IncusConnectionParams
) -> tuple[str, str]:
    """Validate the connection and return (title, unique_id)."""
    client = IncusClient(params)
    _LOGGER.debug(
        "Validating Incus connection to %s: %s",
        _connection_label(params),
        describe_connection(params),
    )
    try:
        await client.async_connect()
        server = await client.async_get_server()
    except Exception as err:
        _LOGGER.debug(
            "Incus connection validation to %s failed: %s",
            _connection_label(params),
            _error_detail(err),
            exc_info=True,
        )
        raise
    finally:
        await client.close()

    environment: dict[str, Any] = server.get("environment") or {}
    title = environment.get("server_name") or params.host or NAME
    _LOGGER.debug(
        "Incus connection validated: %s server=%s version=%s api_version=%s",
        _connection_label(params),
        title,
        environment.get("server_version"),
        server.get("api_version"),
    )

    fingerprint = environment.get("certificate_fingerprint")
    if fingerprint:
        unique_id = fingerprint
    elif params.connection_type == CONNECTION_UNIX:
        unique_id = f"unix:{params.socket_path}"
    else:
        unique_id = f"{params.host}:{params.port}"

    return title, unique_id


class IncusConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle the Incus config flow."""

    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask the user how they want to connect."""
        return self.async_show_menu(
            step_id="user",
            menu_options=[CONNECTION_TLS, CONNECTION_UNIX],
        )

    async def async_step_tls(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle a TLS (remote) connection."""
        errors: dict[str, str] = {}
        error_detail = ""

        if user_input is not None:
            params = IncusConnectionParams(
                connection_type=CONNECTION_TLS,
                host=user_input[CONF_HOST],
                port=user_input[CONF_PORT],
                verify_ssl=user_input[CONF_VERIFY_SSL],
                client_cert=user_input.get(CONF_CLIENT_CERT) or None,
                client_key=user_input.get(CONF_CLIENT_KEY) or None,
                ca_cert=user_input.get(CONF_CA_CERT) or None,
            )
            try:
                title, unique_id = await _async_validate_connection(self.hass, params)
            except IncusAuthError as err:
                errors["base"] = "invalid_auth"
                error_detail = _error_detail(err)
                _LOGGER.warning(
                    "Incus TLS authentication failed for %s: %s",
                    _connection_label(params),
                    error_detail,
                )
            except IncusConnectionError as err:
                errors["base"] = "cannot_connect"
                error_detail = _error_detail(err)
                _LOGGER.warning(
                    "Incus TLS connection failed for %s: %s",
                    _connection_label(params),
                    error_detail,
                )
            except IncusAPIError as err:
                errors["base"] = "api_error"
                error_detail = _error_detail(err)
                _LOGGER.warning(
                    "Incus API error during TLS setup for %s: %s",
                    _connection_label(params),
                    error_detail,
                )
            except IncusError as err:
                errors["base"] = "unknown"
                error_detail = _error_detail(err)
                _LOGGER.exception(
                    "Unexpected Incus error during TLS setup for %s: %s",
                    _connection_label(params),
                    error_detail,
                )
            else:
                await self.async_set_unique_id(unique_id)
                self._abort_if_unique_id_configured()
                return self.async_create_entry(
                    title=title,
                    data={
                        CONF_CONNECTION_TYPE: CONNECTION_TLS,
                        **user_input,
                    },
                )

        return self.async_show_form(
            step_id="tls",
            data_schema=TLS_SCHEMA,
            errors=errors,
            description_placeholders={
                "error_detail": (
                    f"\n\nLast error: {error_detail}" if error_detail else ""
                )
            },
        )

    async def async_step_unix(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle a local Unix socket connection."""
        errors: dict[str, str] = {}
        error_detail = ""

        if user_input is not None:
            params = IncusConnectionParams(
                connection_type=CONNECTION_UNIX,
                socket_path=user_input[CONF_SOCKET_PATH],
            )
            try:
                title, unique_id = await _async_validate_connection(self.hass, params)
            except IncusAuthError as err:
                errors["base"] = "invalid_auth"
                error_detail = _error_detail(err)
                _LOGGER.warning(
                    "Incus Unix socket authentication failed for %s: %s",
                    _connection_label(params),
                    error_detail,
                )
            except IncusConnectionError as err:
                errors["base"] = "cannot_connect"
                error_detail = _error_detail(err)
                _LOGGER.warning(
                    "Incus Unix socket connection failed for %s: %s",
                    _connection_label(params),
                    error_detail,
                )
            except IncusAPIError as err:
                errors["base"] = "api_error"
                error_detail = _error_detail(err)
                _LOGGER.warning(
                    "Incus API error during Unix socket setup for %s: %s",
                    _connection_label(params),
                    error_detail,
                )
            except IncusError as err:
                errors["base"] = "unknown"
                error_detail = _error_detail(err)
                _LOGGER.exception(
                    "Unexpected Incus error during Unix socket setup for %s: %s",
                    _connection_label(params),
                    error_detail,
                )
            else:
                await self.async_set_unique_id(unique_id)
                self._abort_if_unique_id_configured()
                return self.async_create_entry(
                    title=title,
                    data={
                        CONF_CONNECTION_TYPE: CONNECTION_UNIX,
                        **user_input,
                    },
                )

        return self.async_show_form(
            step_id="unix",
            data_schema=UNIX_SCHEMA,
            errors=errors,
            description_placeholders={
                "error_detail": (
                    f"\n\nLast error: {error_detail}" if error_detail else ""
                )
            },
        )

    @staticmethod
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        """Return the options flow handler."""
        return IncusOptionsFlow()


class IncusOptionsFlow(OptionsFlow):
    """Handle the Incus options."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Manage the integration options."""
        options = self.config_entry.options
        coordinator = getattr(self.config_entry, "runtime_data", None)
        data = getattr(coordinator, "data", None)
        instances = data.instances if data is not None else {}
        pools = data.pools if data is not None else {}
        volumes = data.volumes if data is not None else {}

        instance_choices = {
            key: f"{instance.name} ({key})"
            for key, instance in sorted(instances.items())
        }
        project_choices = {
            project: project
            for project in sorted({instance.project for instance in instances.values()})
        }
        pool_choices = {name: f"Storage pool {name}" for name in sorted(pools)}
        volume_choices = {key: key for key in sorted(volumes)}

        def _default_selection(
            option_key: str,
            choices: dict[str, str],
            allowed: set[str] | None = None,
        ) -> list[str]:
            raw = options.get(option_key)
            # Empty/unset means all items are enabled.
            selected = set(raw) & set(choices) if raw else set(choices)
            if allowed is not None:
                selected &= allowed
            return [key for key in choices if key in selected]

        current_projects = _default_selection(CONF_SELECTED_PROJECTS, project_choices)
        allowed_project_instances = {
            key
            for key, instance in instances.items()
            if instance.project in set(current_projects)
        }
        current_instances = _default_selection(
            CONF_SELECTED_INSTANCES,
            instance_choices,
            allowed=allowed_project_instances,
        )
        current_pools = _default_selection(CONF_SELECTED_POOLS, pool_choices)
        current_volumes = _default_selection(CONF_SELECTED_VOLUMES, volume_choices)

        selection_choices = (
            (CONF_SELECTED_INSTANCES, instance_choices),
            (CONF_SELECTED_PROJECTS, project_choices),
            (CONF_SELECTED_POOLS, pool_choices),
            (CONF_SELECTED_VOLUMES, volume_choices),
        )

        if user_input is not None:
            normalized = dict(user_input)
            for option_key, choices in selection_choices:
                chosen = list(normalized.get(option_key) or [])
                if choices and set(chosen) >= set(choices):
                    # All items selected: store empty so future discoveries are
                    # included automatically.
                    normalized[option_key] = []
            return self.async_create_entry(title="", data=normalized)

        schema = vol.Schema(
            {
                vol.Optional(
                    CONF_UPDATE_INTERVAL,
                    default=options.get(CONF_UPDATE_INTERVAL, DEFAULT_UPDATE_INTERVAL),
                ): vol.All(
                    vol.Coerce(int),
                    vol.Range(min=MIN_UPDATE_INTERVAL, max=MAX_UPDATE_INTERVAL),
                ),
                vol.Optional(
                    CONF_ALL_PROJECTS,
                    default=options.get(CONF_ALL_PROJECTS, False),
                ): cv.boolean,
                vol.Optional(
                    CONF_ENABLE_INSTANCE_SENSORS,
                    default=options.get(CONF_ENABLE_INSTANCE_SENSORS, True),
                ): cv.boolean,
                vol.Optional(
                    CONF_SELECTED_INSTANCES,
                    default=current_instances,
                ): cv.multi_select(instance_choices),
                vol.Optional(
                    CONF_SELECTED_PROJECTS,
                    default=current_projects,
                ): cv.multi_select(project_choices),
                vol.Optional(
                    CONF_ENABLE_VOLUME_SENSORS,
                    default=options.get(CONF_ENABLE_VOLUME_SENSORS, False),
                ): cv.boolean,
                vol.Optional(
                    CONF_ENABLE_POOL_SENSORS,
                    default=options.get(CONF_ENABLE_POOL_SENSORS, False),
                ): cv.boolean,
                vol.Optional(
                    CONF_SELECTED_POOLS,
                    default=current_pools,
                ): cv.multi_select(pool_choices),
                vol.Optional(
                    CONF_SELECTED_VOLUMES,
                    default=current_volumes,
                ): cv.multi_select(volume_choices),
                vol.Optional(
                    CONF_ENABLE_PERFORMANCE_SENSORS,
                    default=options.get(CONF_ENABLE_PERFORMANCE_SENSORS, True),
                ): cv.boolean,
                vol.Optional(
                    CONF_ENABLE_DIAGNOSTIC_SENSORS,
                    default=options.get(CONF_ENABLE_DIAGNOSTIC_SENSORS, True),
                ): cv.boolean,
                vol.Optional(
                    CONF_ENABLE_HARDWARE_SENSORS,
                    default=options.get(CONF_ENABLE_HARDWARE_SENSORS, True),
                ): cv.boolean,
                vol.Optional(
                    CONF_ENABLE_CONTROLS,
                    default=options.get(CONF_ENABLE_CONTROLS, True),
                ): cv.boolean,
            }
        )

        return self.async_show_form(step_id="init", data_schema=schema)
