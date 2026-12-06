"""Select configured Start/Run/Stop effects per scene."""
from homeassistant.components.select import SelectEntity
from homeassistant.core import callback
from homeassistant.helpers.entity import EntityCategory
from .const import DOMAIN
from .entity import DigiLedEntity

PARALLEL_UPDATES = 1


async def async_setup_entry(hass, entry, async_add_entities):
    coordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([DigiLedColorOrder(coordinator)])
    known = set()

    @callback
    def add_scenes():
        entities = []
        for scene in coordinator.data["scenes"]:
            if scene["id"] not in known:
                known.add(scene["id"])
                entities.extend(DigiLedEffect(coordinator, scene["id"], phase) for phase in ("start", "run", "stop"))
        async_add_entities(entities)

    add_scenes()
    entry.async_on_unload(coordinator.async_add_listener(add_scenes))


class DigiLedEffect(DigiLedEntity, SelectEntity):
    _attr_icon = "mdi:animation-play"

    def __init__(self, coordinator, scene_id, phase):
        super().__init__(coordinator)
        self.scene_id, self.phase = scene_id, phase
        self._attr_unique_id = f"{coordinator.info['device_id']}_effect_{scene_id}_{phase}"

    @property
    def scene(self):
        return next((s for s in self.coordinator.data["scenes"] if s["id"] == self.scene_id), None)

    @property
    def name(self):
        return f"{(self.scene or {}).get('name', self.scene_id)} {self.phase.capitalize()}"

    @property
    def available(self):
        return super().available and self.scene is not None

    @property
    def effect_options(self):
        return {f"{e['index']}: {e['name']}": e["index"] for e in self.coordinator.effects.get(self.phase, [])}

    @property
    def options(self):
        return list(self.effect_options)

    @property
    def current_option(self):
        current = (self.scene or {}).get(f"fx{self.phase.capitalize()}")
        return next((name for name, value in self.effect_options.items() if value == current), None)

    async def async_select_option(self, option):
        await self.coordinator.command("scene/fx", id=self.scene_id,
                                       **{self.phase: self.effect_options[option]})


class DigiLedColorOrder(DigiLedEntity, SelectEntity):
    _attr_entity_category = EntityCategory.CONFIG
    _attr_options = ["RGB", "RBG", "GRB", "GBR", "BRG", "BGR"]
    _attr_icon = "mdi:palette"

    def __init__(self, coordinator):
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.info['device_id']}_color_order"

    @property
    def name(self):
        return "Kolejność kolorów" if self.coordinator.data.get("lang") == "pl" else "Color order"

    @property
    def current_option(self):
        return self.coordinator.data["state"]["global"].get("colorOrder")

    async def async_select_option(self, option):
        await self.coordinator.command("global/colororder", set=option)
