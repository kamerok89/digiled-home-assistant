"""Local digiLed External API client. Never log credentials."""
import asyncio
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

    async def get(self, path, **params):
        headers = {"Authorization": f"Bearer {self.token}"} if self.token else {}
        try:
            async with self.session.get(
                f"{self.host}{path}", params=params, headers=headers,
                timeout=aiohttp.ClientTimeout(total=10), allow_redirects=False,
            ) as response:
                if response.status in (401, 403):
                    raise DigiLedAuthError("Token rejected or API access denied")
                response.raise_for_status()
                data = await response.json()
                if not isinstance(data, dict) or data.get("ok") is not True:
                    raise DigiLedError("API disabled or command rejected")
                return data
        except (aiohttp.ClientError, asyncio.TimeoutError, ValueError) as err:
            raise DigiLedError("Cannot communicate with digiLed") from err

    async def identify(self):
        info = await self.get("/api/search")
        if info.get("product") != "digiLed" or not info.get("device_id"):
            raise DigiLedError("Not a supported digiLed controller")
        await self.get("/api/ext/scenes")
        return info
