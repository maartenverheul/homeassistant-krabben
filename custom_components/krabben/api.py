"""Infoplaza Platform forecast client."""

from __future__ import annotations

import aiohttp

API_URL = "https://api.infoplaza.com/v1/weather/forecast"


class InvalidAuth(Exception):
    """The API key was rejected."""


class ApiError(Exception):
    """The forecast could not be retrieved."""


async def fetch_forecast(session: aiohttp.ClientSession, lat: float, lon: float, api_key: str) -> dict:
    """Return the `data` object of v1/weather/forecast with 48 hourly steps (1 credit)."""
    params = {
        "lat": f"{lat:.3f}",
        "lon": f"{lon:.3f}",
        "max_hourly": 48,
        "max_minutely": 0,
        "max_daily": 0,
        "max_daypartly": 0,
    }
    try:
        async with session.get(
            API_URL,
            params=params,
            headers={"X-API-Key": api_key, "Accept": "application/json"},
            timeout=aiohttp.ClientTimeout(total=20),
        ) as resp:
            if resp.status in (401, 403):
                raise InvalidAuth
            if resp.status != 200:
                raise ApiError(f"HTTP {resp.status}")
            body = await resp.json()
    except (aiohttp.ClientError, TimeoutError) as err:
        raise ApiError(str(err)) from err
    if not body.get("success", True) or "data" not in body:
        raise ApiError("Unexpected response")
    return body["data"]
