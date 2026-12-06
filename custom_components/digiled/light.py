"""Global and individual scene lights."""
from homeassistant.components.light import (
    LightEntity, ColorMode, ATTR_BRIGHTNESS, ATTR_HS_COLOR, ATTR_COLOR_TEMP_KELVIN,
)
from homeassistant.core import callback
from .const import DOMAIN
from .entity import DigiLedEntity

PARALLEL_UPDATES = 1


def scene_requested_on(scene):
    """Stopping is logically off, even while LEDs are still fading."""
    return bool(scene.get("desiredOn", scene.get("running", False)))


async def async_setup_entry(hass, entry, async_add_entities):
    coordinator = hass.data[DOMAIN][entry.entry_id]
    known = set()

    @callback
    def add_scenes():
        entities = []
        for scene in coordinator.data["scenes"]:
            if scene["id"] not in known:
                known.add(scene["id"])
                entities.append(DigiLedLight(coordinator, scene["id"]))
        async_add_entities(entities)

    async_add_entities([DigiLedLight(coordinator, 0)])
    add_scenes()
    entry.async_on_unload(coordinator.async_add_listener(add_scenes))


class DigiLedLight(DigiLedEntity, LightEntity):
    _attr_min_color_temp_kelvin = 2200
    _attr_max_color_temp_kelvin = 6500

    def __init__(self, coordinator, scene_id):
        super().__init__(coordinator)
        self.scene_id = scene_id
        self._attr_unique_id = f"{coordinator.info['device_id']}_light_{scene_id}"
        self._attr_supported_color_modes = {ColorMode.HS}
        if "white.temperature" in coordinator.info.get("capabilities", []):
            self._attr_supported_color_modes.add(ColorMode.COLOR_TEMP)

    @property
    def scene(self):
        return next((s for s in self.coordinator.data["scenes"] if s["id"] == self.scene_id), None)

    @property
    def available(self):
        return super().available and (self.scene_id == 0 or self.scene is not None)

    @property
    def name(self):
        return (self.scene or {}).get("name", f"Scene {self.scene_id}") if self.scene_id else "LED"

    @property
    def color(self):
        return self.scene if self.scene_id else self.coordinator.data["state"]["global"]

    @property
    def is_on(self):
        if self.scene_id:
            return scene_requested_on(self.scene or {})
        return any(scene_requested_on(s) for s in self.coordinator.data["scenes"])

    @property
    def brightness(self):
        return round((self.color or {}).get("bri", 100) * 255 / 100)

    @property
    def hs_color(self):
        c = self.color or {}
        return (c.get("hue", 0), c.get("sat", 100))

    @property
    def color_temp_kelvin(self):
        return (self.color or {}).get("kelvin") or None

    @property
    def color_mode(self):
        return ColorMode.COLOR_TEMP if self.color_temp_kelvin and ColorMode.COLOR_TEMP in self.supported_color_modes else ColorMode.HS

    @property
    def extra_state_attributes(self):
        s = self.scene or {}
        return {key: s[key] for key in ("state", "activeEffectName", "useGlobalColor") if key in s}

    async def async_turn_on(self, **kwargs):
        target = "scene" if self.scene_id else "global"
        params = {"id": self.scene_id} if self.scene_id else {}
        bri = round(kwargs.get(ATTR_BRIGHTNESS, self.brightness) * 100 / 255)
        if ATTR_COLOR_TEMP_KELVIN in kwargs:
            await self.coordinator.command(f"{target}/white", **params,
                                           kelvin=kwargs[ATTR_COLOR_TEMP_KELVIN], bri=bri)
        elif ATTR_HS_COLOR in kwargs or ATTR_BRIGHTNESS in kwargs:
            if ATTR_HS_COLOR not in kwargs and self.color_temp_kelvin:
                await self.coordinator.command(f"{target}/white", **params,
                                               kelvin=self.color_temp_kelvin, bri=bri)
            else:
                h, s = kwargs.get(ATTR_HS_COLOR, self.hs_color)
                if self.scene_id:
                    params["mode"] = "local"
                await self.coordinator.command(f"{target}/color", **params,
                                               hue=round(h), sat=round(s), bri=bri)
        await self.coordinator.command("scene/on" if self.scene_id else "scenes/on",
                                       **({"id": self.scene_id} if self.scene_id else {}))

    async def async_turn_off(self, **kwargs):
        await self.coordinator.command("scene/off" if self.scene_id else "scenes/off",
                                       **({"id": self.scene_id} if self.scene_id else {}))
