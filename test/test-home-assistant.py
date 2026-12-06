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
            "/i18n/pl.json": ({"scene_fx_start_name_1": "Rozjaśnienie całości",
                "scene_fx_run_name_201": "Kolor stały", "scene_fx_stop_name_51": "Wygaszenie całości"}, 200),
            "/i18n/en.json": ({"scene_fx_run_name_201": "Solid color"}, 200),
        }

    async def test_polish_catalog_and_fallback_preserve_ids(self):
        self.configure_effects()
        effects = await self.client.effects_for_language("pl")
        self.assertEqual(effects["start"][0], {"index": 1, "name": "Rozjaśnienie całości"})
        self.assertEqual(effects["run"][0], {"index": 201, "name": "Kolor stały"})
        self.assertEqual(effects["stop"][0]["name"], "Wygaszenie całości")
        self.assertEqual(effects["run"][1]["name"], "Fallback")
        await self.client.effects_for_language("pl")
        self.assertEqual(len(self.requests), 2)

    async def test_language_change_refreshes_catalog(self):
        self.configure_effects()
        await self.client.effects_for_language("pl")
        effects = await self.client.effects_for_language("en")
        self.assertEqual(effects["run"][0]["name"], "Solid color")
        effects = await self.client.effects_for_language("pl")
        self.assertEqual(effects["run"][0]["name"], "Kolor stały")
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
        self.assertEqual(effects["run"][0]["name"], "Kolor stały")

    async def test_invalid_language_never_becomes_a_path(self):
        self.configure_effects()
        await self.client.effects_for_language("../../unknown")
        self.assertEqual(self.requests[-1][0], "/i18n/en.json")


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
