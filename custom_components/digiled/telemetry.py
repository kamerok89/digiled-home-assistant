"""Optional device telemetry, isolated from the light command coordinator."""
import asyncio
from datetime import timedelta
import logging
import math
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator
from .api import DigiLedError


def normalize_telemetry(live, storage):
    """Convert firmware telemetry to finite native sensor values; never invent zero."""
    result = {}
    def put(key, value):
        if isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value) and value >= 0:
            result[key] = value
    if live:
        uptime = live.get("uptime_ms")
        if isinstance(uptime, (int, float)):
            put("uptime", uptime / 1000)
        cpu = live.get("cpu", {})
        for source, target in (("core0_pct", "cpu0"), ("core1_pct", "cpu1"), ("freq_mhz", "cpu_frequency")):
            if target == "cpu1" and cpu.get("core_count", 2) < 2:
                continue
            put(target, cpu.get(source))
        if cpu.get("temp_valid") is True:
            value = cpu.get("temp_c")
            if isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value):
                result["temperature"] = value
    for payload, groups in ((live, ("heap", "psram")), (storage, ("fs", "config_fs"))):
        for group in groups:
            values = (payload or {}).get(group, {})
            total = values.get("total")
            if not isinstance(total, (int, float)) or total <= 0:
                continue
            for key in ("total", "used", "free"):
                put(f"{group}_{key}", values.get(key))
            used = result.get(f"{group}_used")
            if used is not None and used <= total:
                put(f"{group}_percent", round(used * 100 / total, 1))
    flash = (storage or {}).get("flash", {})
    put("firmware_used", flash.get("sketch_size"))
    put("firmware_free", flash.get("sketch_free"))
    return result


class DigiLedTelemetryCoordinator(DataUpdateCoordinator):
    def __init__(self, hass, entry, parent):
        super().__init__(hass, logging.getLogger(__name__), name="digiLed telemetry",
                         config_entry=entry, update_interval=timedelta(seconds=30))
        self.api, self.info, self.parent = parent.api, parent.info, parent

    async def _async_update_data(self):
        async def read(path):
            try:
                return await self.api.get(path, timeout_seconds=3)
            except DigiLedError:
                # Disabled diagnostics, old firmware, or portal-only access must
                # not mark working light entities as unavailable or request reauth.
                return None
        live, storage = await asyncio.gather(read("/api/diag/perf/live"), read("/api/diag/perf/storage"))
        return normalize_telemetry(live, storage)
