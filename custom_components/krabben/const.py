"""Constants for the Krabben integration."""

from datetime import timedelta

DOMAIN = "krabben"

CONF_API_KEY = "api_key"
CONF_LOCATION_SOURCE = "location_source"
CONF_LOCATION_ENTITY = "location_entity"
CONF_LATITUDE = "latitude"
CONF_LONGITUDE = "longitude"

SOURCE_ENTITY = "entity"
SOURCE_CUSTOM = "custom"
LOCATION_DOMAINS = ["zone", "device_tracker", "person"]
CONF_SITE = "site"
CONF_PARK_FROM = "park_from"
CONF_DEPART = "depart"
CONF_NOTIFY_EARLIEST = "notify_earliest"
CONF_NOTIFY_LATEST = "notify_latest"
CONF_NOTIFY_SERVICE = "notify_service"
CONF_THRESHOLD = "threshold"

DEFAULT_NAME = "Krabben"
DEFAULT_SITE = "open"
DEFAULT_LOCATION_ENTITY = "zone.home"
DEFAULT_PARK_FROM = "18:00:00"
DEFAULT_DEPART = "08:00:00"
DEFAULT_NOTIFY_EARLIEST = "15:00:00"
DEFAULT_NOTIFY_LATEST = "22:00:00"
DEFAULT_THRESHOLD = 30  # percent

UPDATE_INTERVAL = timedelta(hours=1)

API_KEY_URL = "https://platform.infoplaza.com/account/api-keys"


def osm_url(lat: float, lon: float) -> str:
    """openstreetmap.org link with a marker on the location."""
    return f"https://www.openstreetmap.org/?mlat={lat:.5f}&mlon={lon:.5f}#map=17/{lat:.5f}/{lon:.5f}"

NOTIFY_TITLE = "Scherm op de auto"
