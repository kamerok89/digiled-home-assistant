"""Shared device identity."""
from homeassistant.helpers.entity import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from .const import DOMAIN


class DigiLedEntity(CoordinatorEntity):
    _attr_has_entity_name = True

    @property
    def device_info(self):
        info = self.coordinator.info
        return DeviceInfo(identifiers={(DOMAIN, info["device_id"])},
                          name=info.get("hostname") or "digiLed", manufacturer="digiLed",
                          model="digiLed", sw_version=info.get("version"),
                          configuration_url=self.coordinator.api.host)
