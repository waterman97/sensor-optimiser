"""Config flow for SensorOptimiser integration."""
from __future__ import annotations

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.components.sensor import DOMAIN as SENSOR_DOMAIN
from homeassistant.core import callback
from homeassistant.helpers import entity_registry as er
import homeassistant.helpers.config_validation as cv

from .const import (
    DOMAIN,
    CONF_SENSOR_IDS,
    CONF_DEVICE_CLASS,
    CONF_FILTER_METHOD,
    CONF_FILTER_THRESHOLD,
    CONF_MIN_SENSORS,
    FILTER_METHOD_OPTIONS,
    FILTER_METHOD_IQR,
    FILTER_METHOD_FIXED,
    FILTER_METHOD_NONE,
    DEVICE_CLASS_CONFIG,
    DEFAULT_MIN_SENSORS,
    DEFAULT_FILTER_METHOD,
    DEFAULT_FILTER_THRESHOLD,
)


def _get_sensors_for_device_class(hass, device_class: str) -> dict[str, str]:
    """Return entity_id -> friendly_name for matching sensors."""
    result = {}
    for state in hass.states.async_all(SENSOR_DOMAIN):
        entity_id = state.entity_id

        # Skip our own virtual sensors
        if entity_id.startswith(f"sensor.sensor_optimiser"):
            continue

        # Try to get a numeric value
        try:
            float(state.state)
        except (ValueError, TypeError):
            continue

        if device_class == "generic":
            result[entity_id] = state.attributes.get("friendly_name", entity_id)
        else:
            dc = state.attributes.get("device_class", "")
            if dc == device_class:
                result[entity_id] = state.attributes.get("friendly_name", entity_id)

    return dict(sorted(result.items(), key=lambda x: x[1]))


class SensorOptimiserConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Handle the config flow for SensorOptimiser."""

    VERSION = 1

    def __init__(self):
        self._data = {}

    async def async_step_user(self, user_input=None):
        """Step 1: Name and device class."""
        errors = {}

        device_class_options = {
            k: v["label"] for k, v in DEVICE_CLASS_CONFIG.items()
        }

        if user_input is not None:
            if not user_input.get("name", "").strip():
                errors["name"] = "no_name"
            else:
                # Check for duplicate names
                await self.async_set_unique_id(user_input["name"].lower().replace(" ", "_"))
                self._abort_if_unique_id_configured()

                self._data.update(user_input)
                return await self.async_step_sensors()

        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema({
                vol.Required("name"): str,
                vol.Required(CONF_DEVICE_CLASS, default="temperature"): vol.In(device_class_options),
            }),
            errors=errors,
        )

    async def async_step_sensors(self, user_input=None):
        """Step 2: Select sensors."""
        errors = {}
        device_class = self._data[CONF_DEVICE_CLASS]
        available_sensors = _get_sensors_for_device_class(self.hass, device_class)

        if user_input is not None:
            selected = user_input.get(CONF_SENSOR_IDS, [])
            if len(selected) < 2:
                errors[CONF_SENSOR_IDS] = "too_few_sensors"
            else:
                self._data.update(user_input)
                return await self.async_step_filter()

        if not available_sensors:
            available_sensors = {"none": f"Keine Sensoren für '{DEVICE_CLASS_CONFIG[device_class]['label']}' gefunden"}

        return self.async_show_form(
            step_id="sensors",
            data_schema=vol.Schema({
                vol.Required(CONF_SENSOR_IDS): cv.multi_select(available_sensors),
            }),
            errors=errors,
        )

    async def async_step_filter(self, user_input=None):
        """Step 3: Filter configuration."""
        errors = {}
        n_sensors = len(self._data.get(CONF_SENSOR_IDS, []))

        if user_input is not None:
            method = user_input.get(CONF_FILTER_METHOD, FILTER_METHOD_IQR)
            threshold = user_input.get(CONF_FILTER_THRESHOLD, DEFAULT_FILTER_THRESHOLD)

            if method == FILTER_METHOD_FIXED:
                try:
                    float(threshold)
                except (ValueError, TypeError):
                    errors[CONF_FILTER_THRESHOLD] = "invalid_threshold"

            if not errors:
                self._data.update(user_input)
                name = self._data["name"]
                return self.async_create_entry(title=name, data=self._data)

        return self.async_show_form(
            step_id="filter",
            data_schema=vol.Schema({
                vol.Required(CONF_FILTER_METHOD, default=DEFAULT_FILTER_METHOD): vol.In(FILTER_METHOD_OPTIONS),
                vol.Optional(CONF_FILTER_THRESHOLD, default=DEFAULT_FILTER_THRESHOLD): vol.Coerce(float),
                vol.Required(CONF_MIN_SENSORS, default=min(DEFAULT_MIN_SENSORS, n_sensors)): vol.All(
                    vol.Coerce(int), vol.Range(min=1, max=n_sensors)
                ),
            }),
            errors=errors,
            description_placeholders={
                "sensor_count": str(n_sensors),
            },
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry):
        return SensorOptimiserOptionsFlow(config_entry)


class SensorOptimiserOptionsFlow(config_entries.OptionsFlow):
    """Handle options (edit after setup)."""

    def __init__(self, config_entry):
        self._entry = config_entry
        self._data = dict(config_entry.data)

    async def async_step_init(self, user_input=None):
        """Options: re-run the full configuration."""
        errors = {}
        device_class = self._data.get(CONF_DEVICE_CLASS, "temperature")
        available_sensors = _get_sensors_for_device_class(self.hass, device_class)

        device_class_options = {k: v["label"] for k, v in DEVICE_CLASS_CONFIG.items()}
        current_sensors = self._data.get(CONF_SENSOR_IDS, [])
        n_sensors = max(len(current_sensors), 2)

        if user_input is not None:
            selected = user_input.get(CONF_SENSOR_IDS, [])
            if len(selected) < 2:
                errors[CONF_SENSOR_IDS] = "too_few_sensors"

            method = user_input.get(CONF_FILTER_METHOD, FILTER_METHOD_IQR)
            threshold = user_input.get(CONF_FILTER_THRESHOLD, DEFAULT_FILTER_THRESHOLD)
            if method == FILTER_METHOD_FIXED:
                try:
                    float(threshold)
                except (ValueError, TypeError):
                    errors[CONF_FILTER_THRESHOLD] = "invalid_threshold"

            if not errors:
                return self.async_create_entry(title="", data=user_input)

        if not available_sensors:
            available_sensors = {"none": "Keine passenden Sensoren gefunden"}

        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema({
                vol.Required(CONF_DEVICE_CLASS, default=device_class): vol.In(device_class_options),
                vol.Required(CONF_SENSOR_IDS, default=current_sensors): cv.multi_select(available_sensors),
                vol.Required(CONF_FILTER_METHOD, default=self._data.get(CONF_FILTER_METHOD, DEFAULT_FILTER_METHOD)): vol.In(FILTER_METHOD_OPTIONS),
                vol.Optional(CONF_FILTER_THRESHOLD, default=self._data.get(CONF_FILTER_THRESHOLD, DEFAULT_FILTER_THRESHOLD)): vol.Coerce(float),
                vol.Required(CONF_MIN_SENSORS, default=self._data.get(CONF_MIN_SENSORS, DEFAULT_MIN_SENSORS)): vol.All(
                    vol.Coerce(int), vol.Range(min=1, max=20)
                ),
            }),
            errors=errors,
        )
