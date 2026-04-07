DOMAIN = "sensor_optimiser"

CONF_SENSOR_IDS = "sensor_ids"
CONF_DEVICE_CLASS = "device_class"
CONF_FILTER_METHOD = "filter_method"
CONF_FILTER_THRESHOLD = "filter_threshold"
CONF_MIN_SENSORS = "min_sensors"
CONF_DATA_INTERVAL = "data_interval"
CONF_DATA_RETENTION = "data_retention_days"

FILTER_METHOD_IQR = "iqr"
FILTER_METHOD_FIXED = "fixed"
FILTER_METHOD_NONE = "none"

FILTER_METHOD_OPTIONS = {
    FILTER_METHOD_IQR: "IQR – automatisch (empfohlen)",
    FILTER_METHOD_FIXED: "Fester Schwellenwert",
    FILTER_METHOD_NONE: "Kein Filter",
}

# All supported device classes with unit and icon
DEVICE_CLASS_CONFIG = {
    "temperature": {
        "label": "Temperatur",
        "unit": "°C",
        "icon": "mdi:thermometer",
        "round": 1,
    },
    "humidity": {
        "label": "Luftfeuchtigkeit",
        "unit": "%",
        "icon": "mdi:water-percent",
        "round": 1,
    },
    "pressure": {
        "label": "Luftdruck",
        "unit": "hPa",
        "icon": "mdi:gauge",
        "round": 1,
    },
    "co2": {
        "label": "CO₂ / Luftqualität",
        "unit": "ppm",
        "icon": "mdi:molecule-co2",
        "round": 0,
    },
    "illuminance": {
        "label": "Helligkeit / Lux",
        "unit": "lx",
        "icon": "mdi:brightness-5",
        "round": 0,
    },
    "power": {
        "label": "Leistung",
        "unit": "W",
        "icon": "mdi:lightning-bolt",
        "round": 1,
    },
    "energy": {
        "label": "Energie",
        "unit": "kWh",
        "icon": "mdi:transmission-tower",
        "round": 2,
    },
    "voltage": {
        "label": "Spannung",
        "unit": "V",
        "icon": "mdi:sine-wave",
        "round": 2,
    },
    "current": {
        "label": "Stromstärke",
        "unit": "A",
        "icon": "mdi:current-ac",
        "round": 2,
    },
    "pm25": {
        "label": "Feinstaub PM2.5",
        "unit": "µg/m³",
        "icon": "mdi:air-filter",
        "round": 1,
    },
    "pm10": {
        "label": "Feinstaub PM10",
        "unit": "µg/m³",
        "icon": "mdi:air-filter",
        "round": 1,
    },
    "volatile_organic_compounds": {
        "label": "VOC",
        "unit": "µg/m³",
        "icon": "mdi:chemical-weapon",
        "round": 0,
    },
    "noise": {
        "label": "Lärmpegel",
        "unit": "dB",
        "icon": "mdi:volume-high",
        "round": 1,
    },
    "generic": {
        "label": "Generisch (alle numerischen Sensoren)",
        "unit": "",
        "icon": "mdi:chart-line",
        "round": 2,
    },
}

DEFAULT_MIN_SENSORS = 1
DEFAULT_FILTER_METHOD = FILTER_METHOD_IQR
DEFAULT_FILTER_THRESHOLD = 5.0
DEFAULT_DATA_INTERVAL = 5
DEFAULT_DATA_RETENTION = 7

# Data collection interval options (in minutes)
DATA_INTERVAL_OPTIONS = {
    5: "5 Minuten",
    10: "10 Minuten",
    15: "15 Minuten",
    30: "30 Minuten",
    60: "1 Stunde",
}
