"""Run the Krabben frost model outside Home Assistant, for testing.

    python tools/krabben_cli.py --lat 52.09 --lon 5.12 --site street

The API key comes from --api-key, the PLATFORM_KEY environment variable or a .env
file in the repository root.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import os
import sys
import urllib.parse
import urllib.request
from datetime import datetime, time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
API_URL = "https://api.infoplaza.com/v1/weather/forecast"

# Load model.py directly: importing the package would pull in Home Assistant.
_spec = importlib.util.spec_from_file_location("krabben_model", ROOT / "custom_components" / "krabben" / "model.py")
model = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(model)


def load_api_key(explicit: str | None) -> str:
    if explicit:
        return explicit
    if os.environ.get("PLATFORM_KEY"):
        return os.environ["PLATFORM_KEY"]
    env_file = ROOT / ".env"
    if env_file.exists():
        for line in env_file.read_text(encoding="utf-8").splitlines():
            key, sep, value = line.partition("=")
            if sep and key.strip() == "PLATFORM_KEY":
                return value.strip().strip('"').strip("'")
    raise SystemExit("PLATFORM_KEY not found (pass --api-key, set the env var or add it to .env)")


def fetch_forecast(lat: float, lon: float, api_key: str) -> dict:
    query = urllib.parse.urlencode({
        "lat": f"{lat:.3f}", "lon": f"{lon:.3f}",
        "max_hourly": 48, "max_minutely": 0, "max_daily": 0, "max_daypartly": 0,
    })
    req = urllib.request.Request(f"{API_URL}?{query}", headers={"X-API-Key": api_key, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.load(resp)["data"]


def main() -> None:
    ap = argparse.ArgumentParser(description="Krabben frost model for the coming night")
    ap.add_argument("--lat", type=float, required=True)
    ap.add_argument("--lon", type=float, required=True)
    ap.add_argument("--site", choices=model.SITES, default="open")
    ap.add_argument("--from", dest="park_from", default="18:00", help="HH:MM")
    ap.add_argument("--depart", default="08:00", help="HH:MM")
    ap.add_argument("--threshold", type=float, default=model.PROTECT_PROBABILITY)
    ap.add_argument("--api-key")
    args = ap.parse_args()

    forecast = fetch_forecast(args.lat, args.lon, load_api_key(args.api_key))
    result = model.analyse(
        forecast,
        datetime.now().astimezone(),
        args.site,
        time.fromisoformat(args.park_from),
        time.fromisoformat(args.depart),
        args.threshold,
    )
    sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
