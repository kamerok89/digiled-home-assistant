"""Add digiLed from Settings > Devices & services."""
import voluptuous as vol
from homeassistant import config_entries
from homeassistant.const import CONF_HOST, CONF_TOKEN
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import DigiLedApi, DigiLedAuthError, DigiLedError
from .const import DOMAIN


class DigiLedConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_reauth(self, entry_data):
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(self, user_input=None):
        entry = self._get_reauth_entry()
        errors = {}
        if user_input is not None:
            try:
                api = DigiLedApi(async_get_clientsession(self.hass), entry.data[CONF_HOST], user_input[CONF_TOKEN])
                info = await api.identify()
            except DigiLedAuthError:
                errors["base"] = "invalid_auth"
            except DigiLedError:
                errors["base"] = "cannot_connect"
            else:
                if info["device_id"] != entry.unique_id:
                    return self.async_abort(reason="wrong_device")
                return self.async_update_reload_and_abort(entry, data_updates={CONF_TOKEN: api.token})
        return self.async_show_form(step_id="reauth_confirm", data_schema=vol.Schema({
            vol.Required(CONF_TOKEN): str,
        }), errors=errors)

    async def async_step_user(self, user_input=None):
        errors = {}
        if user_input is not None:
            try:
                api = DigiLedApi(async_get_clientsession(self.hass),
                                user_input[CONF_HOST], user_input.get(CONF_TOKEN, ""))
                info = await api.identify()
            except ValueError:
                errors["base"] = "invalid_host"
            except DigiLedAuthError:
                errors["base"] = "invalid_auth"
            except DigiLedError:
                errors["base"] = "cannot_connect"
            else:
                await self.async_set_unique_id(info["device_id"])
                self._abort_if_unique_id_configured()
                return self.async_create_entry(
                    title=info.get("hostname") or "digiLed",
                    data={CONF_HOST: api.host, CONF_TOKEN: api.token},
                )
        return self.async_show_form(step_id="user", data_schema=vol.Schema({
            vol.Required(CONF_HOST): str,
            vol.Optional(CONF_TOKEN, default=""): str,
        }), errors=errors)

    async def async_step_reconfigure(self, user_input=None):
        entry = self._get_reconfigure_entry()
        errors = {}
        if user_input is not None:
            try:
                api = DigiLedApi(async_get_clientsession(self.hass),
                                user_input[CONF_HOST], user_input.get(CONF_TOKEN, ""))
                info = await api.identify()
            except ValueError:
                errors["base"] = "invalid_host"
            except DigiLedAuthError:
                errors["base"] = "invalid_auth"
            except DigiLedError:
                errors["base"] = "cannot_connect"
            else:
                if info["device_id"] != entry.unique_id:
                    return self.async_abort(reason="wrong_device")
                return self.async_update_reload_and_abort(entry, data_updates={
                    CONF_HOST: api.host, CONF_TOKEN: api.token,
                })
        return self.async_show_form(step_id="reconfigure", data_schema=vol.Schema({
            vol.Required(CONF_HOST, default=entry.data[CONF_HOST]): str,
            vol.Optional(CONF_TOKEN, default=entry.data.get(CONF_TOKEN, "")): str,
        }), errors=errors)
