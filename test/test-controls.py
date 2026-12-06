"""Entity behavior tests using minimal HA interfaces (not a full HA runtime)."""
import asyncio
import importlib.util
from pathlib import Path
import sys
import types
import unittest
from unittest.mock import AsyncMock, patch

ROOT = Path(__file__).resolve().parents[1] / "custom_components/digiled"

class BaseEntity:
    def __init__(self, coordinator): self.coordinator = coordinator
    @property
    def available(self): return self.coordinator.last_update_success

class NumberEntity: pass
class SelectEntity: pass
class SwitchEntity: pass
class SensorEntity: pass
class BinarySensorEntity: pass
class HAError(Exception): pass
class LightEntity: pass

class CoordinatorStub:
    def __init__(self, hass, logger, **kwargs):
        self.hass = hass
        self.config_entry = kwargs["config_entry"]
        self.data = None
        self.last_update_success = True
        self.refresh_started = asyncio.Event()
        self.release_refresh = asyncio.Event()
    def async_set_updated_data(self, data): self.data = data
    async def async_request_refresh(self):
        self.refresh_started.set()
        await self.release_refresh.wait()


def load_modules():
    modules = {}
    def module(name, **attrs):
        item = types.ModuleType(name)
        item.__dict__.update(attrs)
        modules[name] = item
        return item
    module("ha_test_components", __path__=[str(ROOT)])
    module("ha_test_components.entity", DigiLedEntity=BaseEntity)
    module("homeassistant.components.number", NumberEntity=NumberEntity, NumberMode=types.SimpleNamespace(SLIDER="slider", BOX="box"))
    module("homeassistant.components.select", SelectEntity=SelectEntity)
    module("homeassistant.components.switch", SwitchEntity=SwitchEntity)
    module("homeassistant.components.sensor", SensorEntity=SensorEntity)
    module("homeassistant.components.binary_sensor", BinarySensorEntity=BinarySensorEntity, BinarySensorDeviceClass=types.SimpleNamespace(PROBLEM="problem"))
    module("homeassistant.core", callback=lambda f: f)
    module("homeassistant.components.light", LightEntity=LightEntity,
           ColorMode=types.SimpleNamespace(HS="hs", COLOR_TEMP="color_temp"),
           ATTR_BRIGHTNESS="brightness", ATTR_HS_COLOR="hs_color", ATTR_COLOR_TEMP_KELVIN="color_temp_kelvin")
    module("homeassistant.const", CONF_HOST="host", CONF_TOKEN="token")
    module("homeassistant.helpers.aiohttp_client", async_get_clientsession=lambda hass: None)
    module("homeassistant.helpers.update_coordinator", DataUpdateCoordinator=CoordinatorStub, UpdateFailed=HAError)
    module("homeassistant.helpers.entity", EntityCategory=types.SimpleNamespace(CONFIG="config", DIAGNOSTIC="diagnostic"))
    module("homeassistant.exceptions", HomeAssistantError=HAError, ConfigEntryAuthFailed=HAError)
    result = {}
    with patch.dict(sys.modules, modules):
        for name in ("const", "number", "switch", "sensor", "binary_sensor", "select", "light", "__init__"):
            spec = importlib.util.spec_from_file_location(f"ha_test_components.{name}", ROOT / f"{name}.py")
            item = importlib.util.module_from_spec(spec)
            sys.modules[spec.name] = item
            spec.loader.exec_module(item)
            result[name] = item
    return result

M = load_modules()

class ControlsTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.scene = {"id": 2, "name": "Noc", "startSpeed": 100, "runSpeed": 200, "stopSpeed": 300,
                      "startDelay": 0, "stopDelay": 100, "startLed": 10, "ledCount": 90,
                      "useGlobalSpeed": True, "useGlobalColor": True}
        self.c = types.SimpleNamespace(info={"device_id": "test", "capabilities": ["schemes.read"]},
            data={"lang": "pl", "scenes": [self.scene], "state": {"global": {"ledCount": 500, "colorOrder": "GRB"},
            "scheme": {"running": True, "name": "Wieczór", "step": 2, "remainingMs": 1200}}},
            last_update_success=True, set_parameter=AsyncMock(), command=AsyncMock())

    async def test_sliders_range_name_readback_and_write(self):
        for phase in ("start", "run", "stop"):
            e = M["number"].DigiLedNumber(self.c, 2, f"speed_{phase}")
            self.assertEqual(e._attr_mode, "slider")
            self.assertEqual((e._attr_native_min_value, e._attr_native_max_value), (0, 1000))
            self.assertIn("Szybkość", e.name)
            self.assertEqual(e.native_value, self.scene[f"{phase}Speed"])
            await e.async_set_native_value(777)
            self.c.set_parameter.assert_awaited_with(2, f"speed_{phase}", 777)
        self.scene["runSpeed"] = 888
        self.assertEqual(M["number"].DigiLedNumber(self.c, 2, "speed_run").native_value, 888)

    async def test_invalid_values_do_not_write(self):
        e = M["number"].DigiLedNumber(self.c, 2, "speed_run")
        for value in (-1, 1001, 0.5):
            with self.assertRaises(HAError): await e.async_set_native_value(value)
        self.c.set_parameter.assert_not_awaited()

    async def test_hardware_controls_and_category(self):
        e = M["number"].DigiLedNumber(self.c, 0, "led_count")
        self.assertEqual(e._attr_entity_category, "config")
        await e.async_set_native_value(1000)
        self.c.command.assert_awaited_with("global/ledcount", set=1000)
        order = M["select"].DigiLedColorOrder(self.c)
        self.assertEqual(order.current_option, "GRB")
        await order.async_select_option("RGB")
        self.c.command.assert_awaited_with("global/colororder", set="RGB")

    async def test_switches_and_diagnostics(self):
        e = M["switch"].DigiLedGlobalSwitch(self.c, 2, "speed")
        self.assertTrue(e.is_on)
        await e.async_turn_off()
        self.c.set_parameter.assert_awaited_with(2, "global_speed", False)
        running = M["binary_sensor"].DigiLedSchemeStatus(self.c, "running")
        self.assertTrue(running.is_on)
        remaining = M["sensor"].DigiLedSensor(self.c, "scheme_remainingMs")
        self.assertEqual(remaining.native_value, 1200)

    async def test_missing_scene_and_network_unavailable(self):
        e = M["number"].DigiLedNumber(self.c, 2, "speed_run")
        self.c.last_update_success = False
        self.assertFalse(e.available)
        self.c.last_update_success = True
        self.c.data["scenes"] = []
        self.assertFalse(e.available)
        self.assertIsNone(e.native_value)

    async def test_dynamic_scenes_no_duplicates(self):
        listeners, added = [], []
        self.c.async_add_listener = lambda cb: listeners.append(cb) or (lambda: None)
        entry = types.SimpleNamespace(entry_id="entry", async_on_unload=lambda cb: None)
        hass = types.SimpleNamespace(data={"digiled": {"entry": self.c}})
        await M["number"].async_setup_entry(hass, entry, added.extend)
        initial = len(added)
        listeners[0]()
        self.assertEqual(len(added), initial)
        self.c.data["scenes"].append({**self.scene, "id": 3})
        listeners[0]()
        self.assertEqual(len(added), initial + 7)
        self.assertEqual(len({e._attr_unique_id for e in added}), len(added))


class CommandLatencyTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.tasks = []
        def create_background(hass, coro, name):
            task = asyncio.create_task(coro)
            self.tasks.append(task)
            return task
        entry = types.SimpleNamespace(async_create_background_task=create_background)
        self.api = types.SimpleNamespace(get=AsyncMock(return_value={"ok": True, "state": {}}),
                                         effects_for_language=AsyncMock(return_value={}))
        self.c = M["__init__"].DigiLedCoordinator(None, entry, self.api, {"device_id": "test"})
        self.c.data = {"scenes": [{"id": 2, "running": True, "desiredOn": True},
                                 {"id": 3, "running": False, "desiredOn": False}],
                       "state": {"global": {}}}

    async def asyncTearDown(self):
        for task in self.tasks: task.cancel()
        await asyncio.gather(*self.tasks, return_exceptions=True)

    async def test_stopping_scene_is_off_and_can_be_turned_on_again(self):
        light = M["light"].DigiLedLight(self.c, 2)
        await light.async_turn_off()
        self.assertFalse(light.is_on)
        self.assertTrue(light.scene["running"])
        await light.async_turn_on()
        self.assertTrue(light.is_on)
        self.assertEqual([call.args[0] for call in self.api.get.await_args_list],
                         ["/api/ext/scene/off", "/api/ext/scene/on"])

    async def test_commands_finish_even_when_refresh_is_blocked(self):
        await asyncio.wait_for(self.c.command("scene/off", id=2), 0.2)
        await self.c.refresh_started.wait()
        await asyncio.wait_for(self.c.command("scene/on", id=2), 0.2)
        self.assertEqual(len(self.tasks), 1)
        self.assertTrue(self.c.data["scenes"][0]["desiredOn"])

    async def test_global_toggle_uses_requested_state_not_animation(self):
        light = M["light"].DigiLedLight(self.c, 0)
        await light.async_turn_off()
        self.assertFalse(light.is_on)
        self.assertTrue(self.c.data["scenes"][0]["running"])
        await light.async_turn_on()
        self.assertTrue(light.is_on)
        self.assertTrue(all(s["desiredOn"] for s in self.c.data["scenes"]))

    async def test_old_poll_cannot_undo_new_command(self):
        started, release = asyncio.Event(), asyncio.Event()
        old = {"scenes": [{"id": 2, "running": True, "desiredOn": True}], "state": {"global": {}}}
        async def get(path, **params):
            if path == "/api/ext/scenes":
                started.set()
                await release.wait()
                return old
            return {"ok": True, "state": {}}
        self.api.get = get
        poll = asyncio.create_task(self.c._async_update_data())
        await started.wait()
        await self.c.command("scene/off", id=2)
        release.set()
        data = await poll
        self.assertFalse(data["scenes"][0]["desiredOn"])

    async def test_failed_command_does_not_change_switch(self):
        # Import uses the same class loaded by the coordinator's relative import.
        error_class = M["__init__"].DigiLedError
        self.api.get.side_effect = error_class("offline")
        with self.assertRaises(HAError): await self.c.command("scene/off", id=2)
        self.assertTrue(self.c.data["scenes"][0]["desiredOn"])
        self.assertEqual(self.tasks, [])

    async def test_legacy_state_fallback(self):
        requested = M["light"].scene_requested_on
        self.assertTrue(requested({"running": True}))
        self.assertFalse(requested({"running": True, "desiredOn": False}))

if __name__ == "__main__": unittest.main(verbosity=2)
