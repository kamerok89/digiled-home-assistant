"""Device and scheme runtime sensors."""
from homeassistant.components.sensor import SensorEntity
from homeassistant.helpers.entity import EntityCategory
from .const import DOMAIN
from .entity import DigiLedEntity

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
