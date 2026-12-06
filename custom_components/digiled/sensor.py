"""Device and scheme runtime sensors."""
from homeassistant.components.sensor import SensorEntity, SensorDeviceClass, SensorStateClass
from homeassistant.helpers.entity import EntityCategory
from .const import DOMAIN
from .entity import DigiLedEntity
from .telemetry import DigiLedTelemetryCoordinator

SENSORS = {
    "activeSceneCount": ("Aktywne sceny", "Active scenes", None),
    "scheme_name": ("Schemat", "Scheme", None),
    "scheme_phase": ("Faza schematu", "Scheme phase", None),
    "scheme_step": ("Krok schematu", "Scheme step", None),
    "scheme_remainingMs": ("Pozostały czas kroku", "Step remaining time", "ms"),
}

async def async_setup_entry(hass, entry, async_add_entities):
    c = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([DigiLedSensor(c, key) for key in SENSORS if not key.startswith("scheme_") or "schemes.read" in c.info.get("capabilities", [])])
    telemetry = DigiLedTelemetryCoordinator(hass, entry, c)
    await telemetry.async_config_entry_first_refresh()
    async_add_entities([DigiLedTelemetrySensor(telemetry, key) for key in TELEMETRY])

class DigiLedSensor(DigiLedEntity, SensorEntity):
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_icon = "mdi:information-outline"
    def __init__(self, coordinator, key):
        super().__init__(coordinator)
        self.key = key
        self._attr_unique_id = f"{coordinator.info['device_id']}_sensor_{key}"
        self._attr_native_unit_of_measurement = SENSORS[key][2]

    @property
    def name(self):
        return SENSORS[self.key][0 if self.coordinator.data.get("lang") == "pl" else 1]

    @property
    def native_value(self):
        state = self.coordinator.data["state"]
        if self.key.startswith("scheme_"):
            return state.get("scheme", {}).get(self.key[7:])
        return state.get(self.key)

    @property
    def extra_state_attributes(self):
        return self.coordinator.data["state"].get("scheme", {}) if self.key == "scheme_name" else None


# key: Polish name, English name, native unit, device class
TELEMETRY = {
    "uptime": ("Czas pracy", "Uptime", "s", SensorDeviceClass.DURATION),
    "temperature": ("Temperatura procesora", "CPU temperature", "°C", SensorDeviceClass.TEMPERATURE),
    "cpu0": ("Obciążenie CPU 0", "CPU 0 load", "%", None),
    "cpu1": ("Obciążenie CPU 1", "CPU 1 load", "%", None),
    "cpu_frequency": ("Taktowanie CPU", "CPU frequency", "MHz", SensorDeviceClass.FREQUENCY),
    "firmware_used": ("Rozmiar firmware", "Firmware size", "B", SensorDeviceClass.DATA_SIZE),
    "firmware_free": ("Wolne miejsce na firmware", "Firmware free space", "B", SensorDeviceClass.DATA_SIZE),
}
for group, pl, en in (("heap", "RAM", "RAM"), ("psram", "PSRAM", "PSRAM"),
                      ("fs", "Pliki portalu", "Portal filesystem"), ("config_fs", "Pliki konfiguracji", "Configuration filesystem")):
    TELEMETRY[f"{group}_used"] = (f"{pl} zajęte", f"{en} used", "B", SensorDeviceClass.DATA_SIZE)
    TELEMETRY[f"{group}_free"] = (f"{pl} wolne", f"{en} free", "B", SensorDeviceClass.DATA_SIZE)
    TELEMETRY[f"{group}_percent"] = (f"{pl} wykorzystanie", f"{en} usage", "%", None)


class DigiLedTelemetrySensor(DigiLedEntity, SensorEntity):
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, coordinator, key):
        super().__init__(coordinator)
        self.key = key
        spec = TELEMETRY[key]
        self._attr_unique_id = f"{coordinator.info['device_id']}_telemetry_{key}"
        self._attr_native_unit_of_measurement, self._attr_device_class = spec[2:]
        self._attr_icon = "mdi:clock-outline" if key == "uptime" else "mdi:memory" if key.startswith(("heap_", "psram_")) else "mdi:chip" if key.startswith("cpu") else "mdi:harddisk"
        if key == "temperature":
            self._attr_icon = "mdi:thermometer"

    @property
    def name(self):
        return TELEMETRY[self.key][0 if self.coordinator.parent.data.get("lang") == "pl" else 1]

    @property
    def available(self):
        return super().available and self.key in (self.coordinator.data or {})

    @property
    def native_value(self):
        return (self.coordinator.data or {}).get(self.key)

    @property
    def extra_state_attributes(self):
        group = self.key.rsplit("_", 1)[0]
        total = (self.coordinator.data or {}).get(f"{group}_total")
        return {"total_bytes": total} if total is not None else None
