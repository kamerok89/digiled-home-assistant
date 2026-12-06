"""Choose whether scenes follow global colors and speeds."""
from homeassistant.components.switch import SwitchEntity
from homeassistant.core import callback
from .const import DOMAIN
from .entity import DigiLedEntity

PARALLEL_UPDATES = 1

async def async_setup_entry(hass, entry, async_add_entities):
    coordinator = hass.data[DOMAIN][entry.entry_id]
    known = set()
    @callback
    def add_scenes():
        entities = []
        for scene in coordinator.data["scenes"]:
            if scene["id"] not in known:
                known.add(scene["id"])
                entities.extend(DigiLedGlobalSwitch(coordinator, scene["id"], kind) for kind in ("color", "speed"))
        async_add_entities(entities)
    add_scenes()
    entry.async_on_unload(coordinator.async_add_listener(add_scenes))

class DigiLedGlobalSwitch(DigiLedEntity, SwitchEntity):
    _attr_icon = "mdi:link-variant"
    def __init__(self, coordinator, scene_id, kind):
        super().__init__(coordinator)
        self.scene_id, self.kind = scene_id, kind
        self._attr_unique_id = f"{coordinator.info['device_id']}_global_{kind}_{scene_id}"

    @property
    def scene(self):
        return next((s for s in self.coordinator.data["scenes"] if s["id"] == self.scene_id), {})

    @property
    def name(self):
        pl = self.coordinator.data.get("lang") == "pl"
        label = ("Kolor globalny" if self.kind == "color" else "Szybkość globalna") if pl else f"Global {self.kind}"
        return f"{self.scene.get('name', self.scene_id)} {label}"

    @property
    def available(self):
        return super().available and bool(self.scene)

    @property
    def is_on(self):
        return self.scene.get("useGlobalColor" if self.kind == "color" else "useGlobalSpeed")

    async def async_turn_on(self, **kwargs):
        await self.coordinator.set_parameter(self.scene_id, f"global_{self.kind}", True)

    async def async_turn_off(self, **kwargs):
        await self.coordinator.set_parameter(self.scene_id, f"global_{self.kind}", False)
