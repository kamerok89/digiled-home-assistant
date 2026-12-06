"""Run saved schemes and stop their execution."""
from homeassistant.components.button import ButtonEntity
from homeassistant.core import callback
from .const import DOMAIN
from .entity import DigiLedEntity

PARALLEL_UPDATES = 1


async def async_setup_entry(hass, entry, async_add_entities):
    coordinator = hass.data[DOMAIN][entry.entry_id]
    if "schemes.control" not in coordinator.info.get("capabilities", []):
        return
    known = set()

    @callback
    def add_schemes():
        entities = []
        for item in coordinator.data.get("schemes", []):
            if item["id"] not in known:
                known.add(item["id"])
                entities.append(DigiLedSchemeButton(coordinator, item["id"]))
        async_add_entities(entities)

    add_schemes()
    async_add_entities([DigiLedSchemeButton(coordinator, 0), DigiLedSchemeButton(coordinator, -1)])
    entry.async_on_unload(coordinator.async_add_listener(add_schemes))


class DigiLedSchemeButton(DigiLedEntity, ButtonEntity):
    _attr_icon = "mdi:playlist-play"

    def __init__(self, coordinator, scheme_id):
        super().__init__(coordinator)
        self.scheme_id = scheme_id
        self._attr_unique_id = f"{coordinator.info['device_id']}_scheme_{scheme_id}"

    @property
    def item(self):
        return next((s for s in self.coordinator.data.get("schemes", []) if s["id"] == self.scheme_id), None)

    @property
    def name(self):
        if self.scheme_id <= 0:
            if self.coordinator.data.get("lang") == "pl":
                return "Zatrzymaj schematy" if self.scheme_id == 0 else "Zatrzymaj schematy natychmiast"
            return "Stop schemes" if self.scheme_id == 0 else "Stop schemes immediately"
        return (self.item or {}).get("name", f"Scheme {self.scheme_id}")

    @property
    def available(self):
        return super().available and (self.scheme_id <= 0 or self.item is not None)

    async def async_press(self):
        if self.scheme_id > 0:
            await self.coordinator.command("scheme/start", id=self.scheme_id)
        else:
            await self.coordinator.command("scheme/stop", immediate=int(self.scheme_id == -1))
