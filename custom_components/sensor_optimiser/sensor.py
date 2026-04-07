"""SensorOptimiser sensor entity."""
from __future__ import annotations

import json
import logging
import statistics
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from homeassistant.components.sensor import (
    SensorEntity,
    SensorStateClass,
    SensorDeviceClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.event import async_track_state_change_event, async_track_time_interval

from .const import (
    DOMAIN,
    CONF_SENSOR_IDS,
    CONF_DEVICE_CLASS,
    CONF_FILTER_METHOD,
    CONF_FILTER_THRESHOLD,
    CONF_MIN_SENSORS,
    CONF_DATA_INTERVAL,
    CONF_DATA_RETENTION,
    FILTER_METHOD_IQR,
    FILTER_METHOD_FIXED,
    FILTER_METHOD_NONE,
    DEVICE_CLASS_CONFIG,
    DEFAULT_MIN_SENSORS,
    DEFAULT_FILTER_METHOD,
    DEFAULT_FILTER_THRESHOLD,
    DEFAULT_DATA_INTERVAL,
    DEFAULT_DATA_RETENTION,
)

_LOGGER = logging.getLogger(__name__)

# Map our string keys to HA SensorDeviceClass where available
_HA_DEVICE_CLASS_MAP = {
    "temperature": SensorDeviceClass.TEMPERATURE,
    "humidity": SensorDeviceClass.HUMIDITY,
    "pressure": SensorDeviceClass.PRESSURE,
    "illuminance": SensorDeviceClass.ILLUMINANCE,
    "power": SensorDeviceClass.POWER,
    "energy": SensorDeviceClass.ENERGY,
    "voltage": SensorDeviceClass.VOLTAGE,
    "current": SensorDeviceClass.CURRENT,
    "pm25": SensorDeviceClass.PM25,
    "pm10": SensorDeviceClass.PM10,
    "volatile_organic_compounds": SensorDeviceClass.VOLATILE_ORGANIC_COMPOUNDS,
    "co2": SensorDeviceClass.CO2,
    "noise": None,
    "generic": None,
}


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up SensorOptimiser sensor from a config entry."""
    data = {**entry.data, **entry.options}
    sensor = SensorOptimiserSensor(hass, entry, data)
    async_add_entities([sensor], update_before_add=True)


class SensorOptimiserSensor(SensorEntity):
    """Virtual sensor that averages multiple sensors with outlier filtering."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, data: dict) -> None:
        self.hass = hass
        self._entry = entry
        self._attr_unique_id = entry.entry_id
        self._update_from_data(data)
        self._unsub = None
        self._unsub_time_interval = None
        self._history_data: list[dict] = []  # List of {timestamp, avg, raw_values}

    def _update_from_data(self, data: dict) -> None:
        """Apply configuration data to entity attributes."""
        self._name = data.get("name", "SensorOptimiser")
        self._device_class_key = data.get(CONF_DEVICE_CLASS, "generic")
        self._sensor_ids: list[str] = data.get(CONF_SENSOR_IDS, [])
        self._filter_method: str = data.get(CONF_FILTER_METHOD, DEFAULT_FILTER_METHOD)
        self._filter_threshold: float = float(data.get(CONF_FILTER_THRESHOLD, DEFAULT_FILTER_THRESHOLD))
        self._min_sensors: int = int(data.get(CONF_MIN_SENSORS, DEFAULT_MIN_SENSORS))
        self._data_interval_minutes: int = int(data.get(CONF_DATA_INTERVAL, DEFAULT_DATA_INTERVAL))
        self._data_retention_days: int = int(data.get(CONF_DATA_RETENTION, DEFAULT_DATA_RETENTION))

        cfg = DEVICE_CLASS_CONFIG.get(self._device_class_key, DEVICE_CLASS_CONFIG["generic"])
        self._attr_name = self._name
        self._attr_native_unit_of_measurement = cfg["unit"] or None
        self._attr_icon = cfg["icon"]
        self._round_digits = cfg["round"]
        self._attr_device_class = _HA_DEVICE_CLASS_MAP.get(self._device_class_key)
        self._attr_state_class = SensorStateClass.MEASUREMENT

    # ------------------------------------------------------------------ #
    # HA lifecycle
    # ------------------------------------------------------------------ #

    async def async_added_to_hass(self) -> None:
        """Subscribe to state changes of tracked sensors + start data collection."""
        self._unsub = async_track_state_change_event(
            self.hass,
            self._sensor_ids,
            self._handle_state_change,
        )
        # Start time-based data collection
        self._unsub_time_interval = async_track_time_interval(
            self.hass,
            self._collect_data_point,
            timedelta(minutes=self._data_interval_minutes),
        )
        self._recalculate()
        # Load existing history from disk
        await self._load_history_from_disk()

    async def async_will_remove_from_hass(self) -> None:
        if self._unsub:
            self._unsub()
        if self._unsub_time_interval:
            self._unsub_time_interval()

    async def async_update_options(self, entry: ConfigEntry) -> None:
        """Called when options are updated via the options flow."""
        if self._unsub:
            self._unsub()
        if self._unsub_time_interval:
            self._unsub_time_interval()

        data = {**entry.data, **entry.options}
        self._update_from_data(data)

        self._unsub = async_track_state_change_event(
            self.hass,
            self._sensor_ids,
            self._handle_state_change,
        )
        self._unsub_time_interval = async_track_time_interval(
            self.hass,
            self._collect_data_point,
            timedelta(minutes=self._data_interval_minutes),
        )

        self._recalculate()
        self.async_write_ha_state()

    @callback
    def _handle_state_change(self, event) -> None:
        self._recalculate()
        self.async_write_ha_state()

    # ------------------------------------------------------------------ #
    # Core calculation
    # ------------------------------------------------------------------ #

    def _recalculate(self) -> None:
        """Collect values, apply filter, compute average."""
        raw_values: list[float] = []

        for entity_id in self._sensor_ids:
            state = self.hass.states.get(entity_id)
            if state is None or state.state in ("unavailable", "unknown", ""):
                continue
            try:
                raw_values.append(float(state.state))
            except (ValueError, TypeError):
                continue

        _LOGGER.debug(
            "[%s] Raw values before filter (%d): %s",
            self._name, len(raw_values), raw_values,
        )

        if len(raw_values) < self._min_sensors:
            _LOGGER.debug("[%s] Not enough valid sensors (%d < %d)", self._name, len(raw_values), self._min_sensors)
            self._attr_native_value = None
            self._attr_extra_state_attributes = self._build_attributes(raw_values, [], "too_few_sensors")
            return

        filtered = self._apply_filter(raw_values)

        _LOGGER.debug(
            "[%s] Values after filter (%d): %s",
            self._name, len(filtered), filtered,
        )

        if not filtered:
            self._attr_native_value = None
            self._attr_extra_state_attributes = self._build_attributes(raw_values, filtered, "all_filtered")
            return

        avg = sum(filtered) / len(filtered)
        self._attr_native_value = round(avg, self._round_digits)
        self._attr_extra_state_attributes = self._build_attributes(raw_values, filtered, "ok")

    def _apply_filter(self, values: list[float]) -> list[float]:
        """Apply the configured outlier filter."""
        if self._filter_method == FILTER_METHOD_NONE:
            return values

        if self._filter_method == FILTER_METHOD_FIXED:
            return [v for v in values if v >= self._filter_threshold]

        if self._filter_method == FILTER_METHOD_IQR:
            return self._iqr_filter(values)

        return values

    @staticmethod
    def _iqr_filter(values: list[float]) -> list[float]:
        """IQR-based outlier removal. Needs at least 4 values to be meaningful."""
        if len(values) < 4:
            # Not enough data for IQR – return all values as-is
            return values

        sorted_vals = sorted(values)
        n = len(sorted_vals)

        q1 = statistics.median(sorted_vals[: n // 2])
        q3 = statistics.median(sorted_vals[(n + 1) // 2 :])
        iqr = q3 - q1

        if iqr == 0:
            # All values are identical or nearly so – no outliers possible
            return values

        lower = q1 - 1.5 * iqr
        upper = q3 + 1.5 * iqr

        return [v for v in values if lower <= v <= upper]

    def _build_attributes(
        self,
        raw: list[float],
        filtered: list[float],
        status: str,
    ) -> dict[str, Any]:
        """Build extra state attributes for diagnostics."""
        excluded = [v for v in raw if v not in filtered]
        attrs: dict[str, Any] = {
            "filter_method": self._filter_method,
            "sensor_count_total": len(self._sensor_ids),
            "sensor_count_valid": len(raw),
            "sensor_count_used": len(filtered),
            "sensor_count_excluded": len(excluded),
            "status": status,
        }

        if raw:
            attrs["raw_min"] = round(min(raw), self._round_digits)
            attrs["raw_max"] = round(max(raw), self._round_digits)

        if filtered:
            attrs["used_min"] = round(min(filtered), self._round_digits)
            attrs["used_max"] = round(max(filtered), self._round_digits)

        if excluded:
            attrs["excluded_values"] = [round(v, self._round_digits) for v in excluded]

        if self._filter_method == FILTER_METHOD_FIXED:
            attrs["filter_threshold"] = self._filter_threshold

        return attrs

    # ------------------------------------------------------------------ #
    # Data collection and storage
    # ------------------------------------------------------------------ #

    @callback
    def _collect_data_point(self, now=None) -> None:
        """Collect current average and raw values, save to history."""
        if not self._sensor_ids:
            return

        # Collect raw values
        raw_values: dict[str, float] = {}
        for entity_id in self._sensor_ids:
            state = self.hass.states.get(entity_id)
            if state and state.state not in ("unavailable", "unknown", ""):
                try:
                    raw_values[entity_id] = float(state.state)
                except (ValueError, TypeError):
                    continue

        # Get current average
        avg = self._attr_native_value

        # Add to in-memory history
        data_point = {
            "timestamp": datetime.now(datetime.now().astimezone().tzinfo).isoformat(),
            "avg": avg,
            "raw_values": raw_values,
        }
        self._history_data.append(data_point)

        # Keep only last 60 minutes in memory (based on interval)
        max_points = max(12, int(60 / self._data_interval_minutes))
        if len(self._history_data) > max_points:
            self._history_data = self._history_data[-max_points:]

        # Save to disk
        self.hass.async_create_task(self._save_to_disk())

        # Update attributes with history
        self._attr_extra_state_attributes["history_data"] = self._build_history_data()
        self.async_write_ha_state()

    async def _load_history_from_disk(self) -> None:
        """Load existing data from disk."""
        data_file = self._get_data_file_path()
        if not data_file.exists():
            _LOGGER.debug("[%s] No history data file found", self._name)
            return

        try:
            with open(data_file, "r") as f:
                data = json.load(f)
                self._history_data = data.get("data_points", [])
                _LOGGER.debug("[%s] Loaded %d data points from disk", self._name, len(self._history_data))
        except (json.JSONDecodeError, OSError) as e:
            _LOGGER.warning("[%s] Failed to load history: %s", self._name, e)

    async def _save_to_disk(self) -> None:
        """Save history to disk (JSON)."""
        data_file = self._get_data_file_path()
        data_file.parent.mkdir(parents=True, exist_ok=True)

        try:
            # Cleanup old entries before saving
            await self._cleanup_old_data()

            data = {
                "entity_id": self.entity_id,
                "data_points": self._history_data,
            }
            with open(data_file, "w") as f:
                json.dump(data, f, indent=2)
        except OSError as e:
            _LOGGER.error("[%s] Failed to save history: %s", self._name, e)

    async def _cleanup_old_data(self) -> None:
        """Remove data points older than retention period."""
        if not self._history_data:
            return

        cutoff_date = datetime.now(datetime.now().astimezone().tzinfo) - timedelta(
            days=self._data_retention_days
        )

        original_len = len(self._history_data)
        self._history_data = [
            point for point in self._history_data
            if datetime.fromisoformat(point["timestamp"]) > cutoff_date
        ]

        if len(self._history_data) < original_len:
            _LOGGER.debug(
                "[%s] Cleaned up %d old data points",
                self._name,
                original_len - len(self._history_data),
            )

    def _build_history_data(self) -> list[dict]:
        """Build history data for the frontend card."""
        return self._history_data[-144:]  # Last 144 points (12 hours @ 5min interval)

    def _get_data_file_path(self) -> Path:
        """Get the path for the data file."""
        config_dir = self.hass.config.path()
        data_dir = Path(config_dir) / "sensor_optimiser_data"
        # Use entity_id as filename
        entity_name = self.entity_id.replace(".", "_") if self.entity_id else "unknown"
        return data_dir / f"{entity_name}.json"

    # ------------------------------------------------------------------ #
    # Device info (groups all sensor_optimiser entities under one device)
    # ------------------------------------------------------------------ #

    @property
    def device_info(self):
        return {
            "identifiers": {(DOMAIN, self._entry.entry_id)},
            "name": self._name,
            "manufacturer": "SensorOptimiser",
            "model": DEVICE_CLASS_CONFIG.get(self._device_class_key, {}).get("label", "Sensor"),
        }
