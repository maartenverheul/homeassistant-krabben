"""Constants for the Krabben integration."""

DOMAIN = "krabben"

# The forecast comes from this integration's entries.
WEERONLINE_DOMAIN = "weeronline"
CONF_WEERONLINE_ENTRY = "weeronline_entry"

CONF_SITE = "site"
CONF_PARK_FROM = "park_from"
CONF_DEPART = "depart"
CONF_NOTIFY_EARLIEST = "notify_earliest"
CONF_NOTIFY_LATEST = "notify_latest"
CONF_NOTIFY_SERVICE = "notify_service"
CONF_THRESHOLD = "threshold"

DEFAULT_NAME = "Krabben"
DEFAULT_SITE = "open"
DEFAULT_PARK_FROM = "18:00:00"
DEFAULT_DEPART = "08:00:00"
DEFAULT_NOTIFY_EARLIEST = "15:00:00"
DEFAULT_NOTIFY_LATEST = "22:00:00"
DEFAULT_THRESHOLD = 30  # percent

NOTIFY_TITLE = "Scherm op de auto"
