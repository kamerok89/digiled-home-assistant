"""digiLed local integration."""
from datetime import timedelta
import asyncio
import logging

from homeassistant.const import CONF_HOST, CONF_TOKEN
from homeassistant.exceptions import ConfigEntryAuthFailed, HomeAssistantError
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import DigiLedApi, DigiLedAuthError, DigiLedError
from .const import DOMAIN, PLATFORMS

_LOGGER = logging.getLogger(__name__)


class DigiLedCoordinator(DataUpdateCoordinator):
    def __init__(self, hass, entry, api, info):
        super().__init__(hass, _LOGGER, name=DOMAIN, config_entry=entry,
                         update_interval=timedelta(seconds=5))
        self.api = api
        self.info = info
        self.effects = {}
        self.command_lock = asyncio.Lock()

    async def _async_update_data(self):
        try:
            data = await self.api.get("/api/ext/scenes")
            self.effects = await self.api.effects_for_language(data.get("lang", "en"))
            if not isinstance(data.get("scenes"), list) or not isinstance(data.get("state"), dict):
                raise DigiLedError("Invalid scenes response")
            if "schemes.read" in self.info.get("capabilities", []):
                data["schemes"] = (await self.api.get("/api/ext/schemes"))["items"]
            return data
        except DigiLedAuthError as err:
            raise ConfigEntryAuthFailed("Update the External API token using Reconfigure") from err
        except (DigiLedError, KeyError) as err:
            raise UpdateFailed("Cannot read digiLed state") from err

    async def command(self, path, **params):
        try:
            async with self.command_lock:
                await self.api.get(f"/api/ext/{path}", **params)
        except DigiLedError as err:
            raise HomeAssistantError("digiLed command failed; check connectivity and API access") from err
        await self.async_request_refresh()

    async def set_parameter(self, scene_id, kind, value):
        try:
            async with self.command_lock:
                await self.api.set_parameter(scene_id, kind, value)
        except (DigiLedError, KeyError) as err:
            raise HomeAssistantError("Cannot update digiLed parameter") from err
        await self.async_request_refresh()


async def async_setup_entry(hass, entry):
    api = DigiLedApi(async_get_clientsession(hass), entry.data[CONF_HOST], entry.data.get(CONF_TOKEN, ""))
    try:
        info = await api.identify()
        if info["device_id"] != entry.unique_id:
            raise DigiLedError("Address belongs to a different controller")
    except DigiLedAuthError as err:
        raise ConfigEntryAuthFailed("Check External API access") from err
    except DigiLedError as err:
        from homeassistant.exceptions import ConfigEntryNotReady
        raise ConfigEntryNotReady("Cannot identify digiLed") from err
    coordinator = DigiLedCoordinator(hass, entry, api, info)
    await coordinator.async_config_entry_first_refresh()
    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass, entry):
    if await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        hass.data[DOMAIN].pop(entry.entry_id)
        return True
    return False
