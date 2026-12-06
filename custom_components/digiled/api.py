"""Local digiLed External API client. Never log credentials."""
import asyncio
import re
from time import monotonic
from urllib.parse import urlsplit

import aiohttp


class DigiLedError(Exception):
    """Device unavailable or response invalid."""


class DigiLedAuthError(DigiLedError):
    """External API token rejected."""


def normalize_host(value):
    """Accept a local HTTP(S) origin, including an optional port."""
    value = value.strip()
    parsed = urlsplit(value if "://" in value else f"http://{value}")
    if (parsed.scheme not in ("http", "https") or not parsed.hostname
            or parsed.username or parsed.password or parsed.path not in ("", "/")
            or parsed.query or parsed.fragment):
        raise ValueError("Enter an IP address or HTTP(S) origin")
    _ = parsed.port
    return f"{parsed.scheme}://{parsed.netloc}"


class DigiLedApi:
    def __init__(self, session, host, token=""):
        self.session = session
        self.host = normalize_host(host)
        self.token = token
        self._effects_language = None
        self._effects = None
        self._effects_retry_at = 0

    async def get(self, path, *, require_ok=True, timeout_seconds=10, **params):
        headers = {"Authorization": f"Bearer {self.token}"} if self.token else {}
        try:
            async with self.session.get(
                f"{self.host}{path}", params=params, headers=headers,
                timeout=aiohttp.ClientTimeout(total=timeout_seconds), allow_redirects=False,
            ) as response:
                if response.status in (401, 403):
                    raise DigiLedAuthError("Token rejected or API access denied")
                try:
                    data = await response.json()
                except (aiohttp.ClientError, ValueError):
                    data = None
                if response.status >= 400 or not isinstance(data, dict) or (require_ok and data.get("ok") is not True):
                    details = []
                    # Do not expose raw bodies, URLs, credentials or arbitrary text.
                    for key in ("error", "parameter"):
                        value = (data or {}).get(key) if isinstance(data, dict) else None
                        if isinstance(value, str) and re.fullmatch(r"[a-zA-Z0-9_/-]{1,48}", value):
                            details.append(f"{key}={value}")
                    suffix = ", ".join(details)
                    raise DigiLedError(f"HTTP {response.status}" + (f": {suffix}" if suffix else ": invalid API response"))
                return data
        except (aiohttp.ClientError, asyncio.TimeoutError, ValueError) as err:
            raise DigiLedError("Cannot communicate with digiLed") from err

    async def identify(self):
        info = await self.get("/api/search")
        if info.get("product") != "digiLed" or not info.get("device_id"):
            raise DigiLedError("Not a supported digiLed controller")
        await self.get("/api/ext/scenes")
        return info

    async def effects_for_language(self, language):
        """Use the controller's own portal dictionary, retaining numeric IDs."""
        language = language if language in ("pl", "en") else "en"
        if (self._effects is not None and language == self._effects_language
                and monotonic() < self._effects_retry_at):
            return self._effects
        catalog = (await self.get("/api/ext/effects"))["effects"]
        if not isinstance(catalog, dict):
            raise DigiLedError("Invalid effect catalog")
        try:
            names = await self.get(f"/i18n/{language}.json", require_ok=False)
        except DigiLedError:
            # Missing/older filesystem must not disable light control.
            names = {}
            retry_at = monotonic() + 60
        else:
            retry_at = float("inf")
        localized = {}
        for phase in ("start", "run", "stop"):
            localized[phase] = []
            for effect in catalog.get(phase, []):
                name = names.get(f"scene_fx_{phase}_name_{effect['index']}")
                localized[phase].append({**effect, "name": name if isinstance(name, str) and name.strip() else effect["name"]})
        self._effects = localized
        self._effects_language = language
        self._effects_retry_at = retry_at
        return localized

    async def set_parameter(self, scene_id, kind, value):
        """Read current values before writing APIs that require whole groups.

        The coordinator serializes this complete read/modify/write operation.
        """
        if scene_id:
            source = (await self.get("/api/ext/scene", id=scene_id))["scene"]
            target, params = "scene", {"id": scene_id}
        else:
            source = (await self.get("/api/ext/global"))["global"]
            target, params = "global", {}
        if kind.startswith("speed_"):
            phase = kind.removeprefix("speed_")
            params.update({p: source[f"{p}Speed"] for p in ("start", "run", "stop")})
            params[phase] = value
            if scene_id:
                params["mode"] = "local"
            endpoint = "speed"
        elif kind.startswith("delay_"):
            phase = kind.removeprefix("delay_")
            params.update({p: source[f"{p}Delay"] for p in ("start", "stop")})
            params[phase] = value
            endpoint = "delay"
        elif kind in ("range_start", "range_count"):
            params.update(start=source["startLed"], count=source["ledCount"])
            params["start" if kind == "range_start" else "count"] = value
            endpoint = "range"
        elif kind == "global_speed":
            params["mode"] = "global" if value else "local"
            if not value:
                params.update({p: source[f"{p}Speed"] for p in ("start", "run", "stop")})
            endpoint = "speed"
        elif kind == "global_color":
            params["mode"] = "global" if value else "local"
            if not value and source.get("kelvin"):
                endpoint = "white"
                params.pop("mode")
                params.update(kelvin=source["kelvin"], bri=source["bri"])
            else:
                endpoint = "color"
                if not value:
                    params.update({p: source[p] for p in ("hue", "sat", "bri")})
        else:
            raise ValueError("Unsupported parameter")
        return await self.get(f"/api/ext/{target}/{endpoint}", **params)
