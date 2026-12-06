"""Scene and global controls exposed as native HA numbers."""
from homeassistant.components.number import NumberEntity, NumberMode
from homeassistant.core import callback
from homeassistant.helpers.entity import EntityCategory
from homeassistant.exceptions import HomeAssistantError
from .const import DOMAIN
from .entity import DigiLedEntity

PARALLEL_UPDATES = 1
PHASES = ("start", "run", "stop")
CONTROLS = {
    **{f"speed_{p}": (f"{p}Speed", 0, 1000, 1, None) for p in PHASES},
    **{f"delay_{p}": (f"{p}Delay", 0, 60000, 1, "ms") for p in ("start", "stop")},
    "range_start": ("startLed", 0, 9999, 1, None),
    "range_count": ("ledCount", 1, 10000, 1, None),
    "led_count": ("ledCount", 1, 10000, 1, None),
}

async def async_setup_entry(hass, entry, async_add_entities):
    coordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([DigiLedNumber(coordinator, 0, kind) for kind in CONTROLS if not kind.startswith("range_")])
    known = set()
    @callback
    def add_scenes():
        entities = []
        for scene in coordinator.data["scenes"]:
            if scene["id"] not in known:
                known.add(scene["id"])
                entities.extend(DigiLedNumber(coordinator, scene["id"], kind) for kind in CONTROLS if kind != "led_count")
        async_add_entities(entities)
    add_scenes()
    entry.async_on_unload(coordinator.async_add_listener(add_scenes))

class DigiLedNumber(DigiLedEntity, NumberEntity):
    def __init__(self, coordinator, scene_id, kind):
        super().__init__(coordinator)
        self.scene_id, self.kind = scene_id, kind
        self.field, low, high, step, unit = CONTROLS[kind]
        self._attr_unique_id = f"{coordinator.info['device_id']}_number_{scene_id}_{kind}"
        self._attr_native_min_value, self._attr_native_max_value = low, high
        self._attr_native_step, self._attr_native_unit_of_measurement = step, unit
        self._attr_mode = NumberMode.SLIDER if kind.startswith("speed_") else NumberMode.BOX
        self._attr_icon = "mdi:speedometer" if kind.startswith("speed_") else "mdi:timer-outline" if kind.startswith("delay_") else "mdi:led-strip-variant"
        if kind.startswith("range_") or kind == "led_count":
            self._attr_entity_category = EntityCategory.CONFIG

    @property
    def source(self):
        if not self.scene_id:
            return self.coordinator.data["state"]["global"]
        return next((s for s in self.coordinator.data["scenes"] if s["id"] == self.scene_id), {})

    @property
    def name(self):
        pl = self.coordinator.data.get("lang") == "pl"
        prefix = self.source.get("name", str(self.scene_id)) if self.scene_id else ("Globalne" if pl else "Global")
        if self.kind.startswith("speed_"):
            label = ("Szybkość " if pl else "Speed ") + self.kind[6:].capitalize()
        elif self.kind.startswith("delay_"):
            label = ("Opóźnienie " if pl else "Delay ") + self.kind[6:].capitalize()
        else:
            label = {"range_start": "Początek LED" if pl else "LED start", "range_count": "Liczba LED" if pl else "LED count", "led_count": "Liczba LED" if pl else "LED count"}[self.kind]
        return f"{prefix} {label}"

    @property
    def native_value(self):
        return self.source.get(self.field)

    @property
    def available(self):
        return super().available and self.field in self.source

    async def async_set_native_value(self, value):
        if not self._attr_native_min_value <= value <= self._attr_native_max_value or int(value) != value:
            raise HomeAssistantError("Value outside digiLed range")
        if self.kind == "led_count":
            await self.coordinator.command("global/ledcount", set=int(value))
        else:
            await self.coordinator.set_parameter(self.scene_id, self.kind, int(value))
