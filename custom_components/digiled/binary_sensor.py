"""Scheme execution and failure status."""
from homeassistant.components.binary_sensor import BinarySensorEntity, BinarySensorDeviceClass
from homeassistant.helpers.entity import EntityCategory
from .const import DOMAIN
from .entity import DigiLedEntity

async def async_setup_entry(hass, entry, async_add_entities):
    c = hass.data[DOMAIN][entry.entry_id]
    if "schemes.read" in c.info.get("capabilities", []):
        async_add_entities([DigiLedSchemeStatus(c, key) for key in ("running", "failed")])

class DigiLedSchemeStatus(DigiLedEntity, BinarySensorEntity):
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    def __init__(self, coordinator, key):
        super().__init__(coordinator)
        self.key = key
        self._attr_unique_id = f"{coordinator.info['device_id']}_scheme_{key}"
        if key == "failed":
            self._attr_device_class = BinarySensorDeviceClass.PROBLEM
        else:
            self._attr_icon = "mdi:playlist-play"

    @property
    def name(self):
        pl = self.coordinator.data.get("lang") == "pl"
        return ("Schemat aktywny" if pl else "Scheme running") if self.key == "running" else ("Błąd schematu" if pl else "Scheme problem")

    @property
    def is_on(self):
        return bool(self.coordinator.data["state"].get("scheme", {}).get(self.key))
