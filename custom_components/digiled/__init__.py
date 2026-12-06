"""digiLed local integration."""
from copy import deepcopy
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
                         update_interval=timedelta(seconds=2))
        self.api = api
        self.info = info
        self.effects = {}
        self.command_lock = asyncio.Lock()
        self._command_revision = 0
        self._refresh_task = None

    async def _async_update_data(self):
        revision = self._command_revision
        try:
            data = await self.api.get("/api/ext/scenes")
            self.effects = await self.api.effects_for_language(data.get("lang", "en"))
            if not isinstance(data.get("scenes"), list) or not isinstance(data.get("state"), dict):
                raise DigiLedError("Invalid scenes response")
            if "schemes.read" in self.info.get("capabilities", []):
                data["schemes"] = (await self.api.get("/api/ext/schemes"))["items"]
            if revision != self._command_revision and self.data is not None:
                return self.data
            return data
        except DigiLedAuthError as err:
            raise ConfigEntryAuthFailed("Update the External API token using Reconfigure") from err
        except (DigiLedError, KeyError) as err:
            raise UpdateFailed("Cannot read digiLed state") from err

    async def command(self, path, **params):
        try:
            async with self.command_lock:
                response = await self.api.get(f"/api/ext/{path}", **params)
                self._apply_command_response(response, path, params)
        except DigiLedError as err:
            raise HomeAssistantError("digiLed command failed; check connectivity and API access") from err
        self._request_refresh_in_background()

    async def set_parameter(self, scene_id, kind, value):
        try:
            async with self.command_lock:
                response = await self.api.set_parameter(scene_id, kind, value)
                self._apply_command_response(response)
        except (DigiLedError, KeyError) as err:
            raise HomeAssistantError("Cannot update digiLed parameter") from err
        self._request_refresh_in_background()

    def _apply_command_response(self, response, path="", params=None):
        """Publish the acknowledged command before accepting another toggle."""
        self._command_revision += 1
        if self.data is None:
            return
        data = deepcopy(self.data)
        if isinstance(response.get("state"), dict):
            data["state"].update(response["state"])
        if path in ("scene/on", "scene/off", "scenes/on", "scenes/off"):
            params = params or {}
            selected = {int(i) for i in str(params["ids"]).split(",")} if params.get("ids") else None
            for scene in data["scenes"]:
                if path.startswith("scene/") and scene["id"] != params.get("id"):
                    continue
                if selected is not None and scene["id"] not in selected:
                    continue
                scene["desiredOn"] = path.endswith("/on")
        self.async_set_updated_data(data)

    def _request_refresh_in_background(self):
        """A slow/debounced diagnostic read must not hold HA's service queue."""
        if self._refresh_task is None or self._refresh_task.done():
            self._refresh_task = self.config_entry.async_create_background_task(
                self.hass, self.async_request_refresh(), name="digiLed command refresh",
            )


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
