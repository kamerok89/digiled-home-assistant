"""Exercise the actual integration client against an HTTP server, without HA."""
import importlib.util
import json
from pathlib import Path
import unittest

import aiohttp
from aiohttp import web

ROOT = Path(__file__).resolve().parents[1]
COMPONENT = ROOT / "custom_components/digiled"
spec = importlib.util.spec_from_file_location("digiled_api", COMPONENT / "api.py")
api = importlib.util.module_from_spec(spec)
spec.loader.exec_module(api)


class ClientTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.requests = []
        self.status = 200
        self.routes = {}
        self.payload = {"ok": True, "product": "digiLed", "device_id": "test-id"}

        async def handler(request):
            self.requests.append((request.path, request.headers.get("Authorization"), dict(request.query)))
            if request.path == "/redirect":
                raise web.HTTPFound("/api/search")
            if request.path == "/invalid-json":
                return web.Response(text="invalid", content_type="application/json")
            payload, status = self.routes.get(request.path, (self.payload, self.status))
            return web.json_response(payload, status=status)

        app = web.Application()
        app.router.add_get("/{path:.*}", handler)
        self.runner = web.AppRunner(app)
        await self.runner.setup()
        site = web.TCPSite(self.runner, "127.0.0.1", 0)
        await site.start()
        port = site._server.sockets[0].getsockname()[1]
        self.session = aiohttp.ClientSession()
        self.client = api.DigiLedApi(self.session, f"127.0.0.1:{port}", "test-token")

    async def asyncTearDown(self):
        await self.session.close()
        await self.runner.cleanup()

    async def test_identification_checks_authenticated_api(self):
        info = await self.client.identify()
        self.assertEqual(info["device_id"], "test-id")
        self.assertEqual([r[0] for r in self.requests], ["/api/search", "/api/ext/scenes"])
        self.assertTrue(all(r[1] == "Bearer test-token" for r in self.requests))

    async def test_command_parameters_and_token(self):
        await self.client.get("/api/ext/scene/color", id=2, mode="local", hue=210, sat=80, bri=50)
        self.assertEqual(self.requests[0][2], {"id": "2", "mode": "local", "hue": "210", "sat": "80", "bri": "50"})
        self.assertNotIn("token", self.requests[0][2])

    async def test_auth_errors(self):
        for status in (401, 403):
            self.status = status
            with self.assertRaises(api.DigiLedAuthError):
                await self.client.identify()

    async def test_invalid_or_disabled_device(self):
        for payload in ({"ok": False}, {"ok": True, "product": "other"}, [], {"ok": True, "product": "digiLed"}):
            self.payload = payload
            with self.assertRaises(api.DigiLedError):
                await self.client.identify()

    async def test_network_and_protocol_errors(self):
        for status in (404, 503):
            self.status = status
            with self.assertRaises(api.DigiLedError):
                await self.client.get("/api/ext/scenes")
        self.status = 200
        for path in ("/redirect", "/invalid-json"):
            with self.assertRaises(api.DigiLedError):
                await self.client.get(path)

    def configure_effects(self):
        self.routes = {
            "/api/ext/effects": ({"ok": True, "effects": {
                "start": [{"index": 1, "name": "Dim All In"}],
                "run": [{"index": 201, "name": "Solid Static"}, {"index": 202, "name": "Fallback"}],
                "stop": [{"index": 51, "name": "Dim All Out"}],
            }}, 200),
            "/i18n/pl.json": ({"scene_fx_start_name_1": "RozjaĹ›nienie caĹ‚oĹ›ci",
                "scene_fx_run_name_201": "Kolor staĹ‚y", "scene_fx_stop_name_51": "Wygaszenie caĹ‚oĹ›ci"}, 200),
            "/i18n/en.json": ({"scene_fx_run_name_201": "Solid color"}, 200),
        }

    async def test_polish_catalog_and_fallback_preserve_ids(self):
        self.configure_effects()
        effects = await self.client.effects_for_language("pl")
        self.assertEqual(effects["start"][0], {"index": 1, "name": "RozjaĹ›nienie caĹ‚oĹ›ci"})
        self.assertEqual(effects["run"][0], {"index": 201, "name": "Kolor staĹ‚y"})
        self.assertEqual(effects["stop"][0]["name"], "Wygaszenie caĹ‚oĹ›ci")
        self.assertEqual(effects["run"][1]["name"], "Fallback")
        await self.client.effects_for_language("pl")
        self.assertEqual(len(self.requests), 2)

    async def test_language_change_refreshes_catalog(self):
        self.configure_effects()
        await self.client.effects_for_language("pl")
        effects = await self.client.effects_for_language("en")
        self.assertEqual(effects["run"][0]["name"], "Solid color")
        effects = await self.client.effects_for_language("pl")
        self.assertEqual(effects["run"][0]["name"], "Kolor staĹ‚y")
        self.assertEqual(len(self.requests), 6)

    async def test_dictionary_failure_keeps_control_and_retries(self):
        self.configure_effects()
        translated = self.routes["/i18n/pl.json"]
        self.routes["/i18n/pl.json"] = ({}, 404)
        effects = await self.client.effects_for_language("pl")
        self.assertEqual(effects["run"][0]["name"], "Solid Static")
        await self.client.effects_for_language("pl")
        self.assertEqual(len(self.requests), 2)
        self.client._effects_retry_at = 0
        self.routes["/i18n/pl.json"] = translated
        effects = await self.client.effects_for_language("pl")
        self.assertEqual(effects["run"][0]["name"], "Kolor staĹ‚y")

    async def test_invalid_language_never_becomes_a_path(self):
        self.configure_effects()
        await self.client.effects_for_language("../../unknown")
        self.assertEqual(self.requests[-1][0], "/i18n/en.json")

    def configure_parameters(self):
        scene = {"id": 2, "startSpeed": 100, "runSpeed": 200, "stopSpeed": 300,
                 "startDelay": 1234, "stopDelay": 5678, "startLed": 10, "ledCount": 90,
                 "hue": 210, "sat": 80, "bri": 70, "kelvin": 3000}
        self.routes["/api/ext/scene"] = ({"ok": True, "scene": scene}, 200)
        self.routes["/api/ext/global"] = ({"ok": True, "global": scene}, 200)

    async def test_speed_changes_preserve_other_phases(self):
        self.configure_parameters()
        for phase in ("start", "run", "stop"):
            await self.client.set_parameter(2, f"speed_{phase}", 999)
            expected = {"id": "2", "mode": "local", "start": "100", "run": "200", "stop": "300"}
            expected[phase] = "999"
            self.assertEqual(self.requests[-1], ("/api/ext/scene/speed", "Bearer test-token", expected))
        await self.client.set_parameter(0, "speed_run", 0)
        self.assertEqual(self.requests[-1][2], {"start": "100", "run": "0", "stop": "300"})

    async def test_delays_and_ranges_preserve_other_fields(self):
        self.configure_parameters()
        await self.client.set_parameter(2, "delay_stop", 60000)
        self.assertEqual(self.requests[-1][2], {"id": "2", "start": "1234", "stop": "60000"})
        await self.client.set_parameter(2, "range_start", 20)
        self.assertEqual(self.requests[-1][2], {"id": "2", "start": "20", "count": "90"})
        await self.client.set_parameter(2, "range_count", 50)
        self.assertEqual(self.requests[-1][2], {"id": "2", "start": "10", "count": "50"})

    async def test_global_switches_preserve_effective_color_and_speed(self):
        self.configure_parameters()
        await self.client.set_parameter(2, "global_speed", True)
        self.assertEqual(self.requests[-1][2], {"id": "2", "mode": "global"})
        await self.client.set_parameter(2, "global_speed", False)
        self.assertEqual(self.requests[-1][2], {"id": "2", "mode": "local", "start": "100", "run": "200", "stop": "300"})
        await self.client.set_parameter(2, "global_color", False)
        self.assertEqual(self.requests[-1][0], "/api/ext/scene/white")
        self.assertEqual(self.requests[-1][2], {"id": "2", "kelvin": "3000", "bri": "70"})
        self.routes["/api/ext/scene"][0]["scene"]["kelvin"] = 0
        await self.client.set_parameter(2, "global_color", False)
        self.assertEqual(self.requests[-1][2], {"id": "2", "mode": "local", "hue": "210", "sat": "80", "bri": "70"})

    async def test_failed_parameter_read_never_writes(self):
        self.routes["/api/ext/scene"] = ({"ok": False}, 503)
        with self.assertRaises(api.DigiLedError):
            await self.client.set_parameter(2, "speed_run", 500)
        self.assertEqual([r[0] for r in self.requests], ["/api/ext/scene"])

    async def test_effect_256_is_sent_without_truncation(self):
        await self.client.get("/api/ext/scene/fx", id=2, run=256)
        self.assertEqual(self.requests[-1][2], {"id": "2", "run": "256"})

    async def test_device_error_details_are_safe_and_actionable(self):
        self.payload = {"ok": False, "error": "invalid_parameter", "parameter": "run"}
        self.status = 400
        with self.assertRaisesRegex(api.DigiLedError, "HTTP 400: error=invalid_parameter, parameter=run"):
            await self.client.get("/api/ext/scene/fx", id=2, run=256)
        self.payload = {"ok": False, "error": "token=secret value", "parameter": "http://secret"}
        with self.assertRaises(api.DigiLedError) as caught:
            await self.client.get("/api/ext/scene/fx", id=2, run=256)
        self.assertNotIn("secret", str(caught.exception))


class PackageTests(unittest.TestCase):
    def test_origins(self):
        self.assertEqual(api.normalize_host(" digiled.local/ "), "http://digiled.local")
        self.assertEqual(api.normalize_host("https://[::1]:8443/"), "https://[::1]:8443")
        for value in ("", "http://", "ftp://host", "host/path", "http://user:pass@host", "host?token=secret", "host:invalid"):
            with self.assertRaises(ValueError, msg=value):
                api.normalize_host(value)

    def test_package(self):
        for path in COMPONENT.glob("*.py"):
            compile(path.read_text(encoding="utf-8"), str(path), "exec")
        manifest = json.loads((COMPONENT / "manifest.json").read_text())
        self.assertEqual(manifest["name"], "digiLed")
        self.assertTrue(manifest["config_flow"])
        for language in ("pl", "en"):
            texts = json.loads((COMPONENT / "translations" / f"{language}.json").read_text(encoding="utf-8"))
            self.assertEqual(set(texts["config"]["step"]), {"user", "reconfigure", "reauth_confirm"})


if __name__ == "__main__":
    unittest.main(verbosity=2)
