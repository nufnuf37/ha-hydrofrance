"""Constants for HydroFrance."""

DOMAIN = "hydrofrance"
DEFAULT_SEARCH_RADIUS_KM = 20
DEFAULT_GROUNDWATER_INTERVAL_SECONDS = 10_800
DEFAULT_GROUNDWATER_STALE_HOURS = 48

CONF_SCAN_INTERVAL_MINUTES = "scan_interval_minutes"
CONF_STALE_HOURS = "stale_hours"
DEFAULT_SCAN_INTERVAL_MINUTES = DEFAULT_GROUNDWATER_INTERVAL_SECONDS // 60
MIN_SCAN_INTERVAL_MINUTES = 60
MAX_SCAN_INTERVAL_MINUTES = 1440
MIN_STALE_HOURS = 6
MAX_STALE_HOURS = 168

CONF_ADES_TRENDS = "ades_trends"

# Rainfall totals, from a Home Assistant sensor or a Météo-France station (#11).
RAINFALL_ENTRY_TYPE = "rainfall"
RAIN_SOURCE_SENSOR = "ha_sensor"
RAIN_SOURCE_METEOFRANCE = "meteofrance"

HYDROMETRY_ENTRY_TYPE = "hydrometry"
# Hub'Eau publishes river data every 5 minutes; one request per station.
DEFAULT_HYDROMETRY_SCAN_INTERVAL_MINUTES = 30
MIN_HYDROMETRY_SCAN_INTERVAL_MINUTES = 15
MAX_HYDROMETRY_SCAN_INTERVAL_MINUTES = 1440
DEFAULT_HYDROMETRY_STALE_HOURS = 6
MIN_HYDROMETRY_STALE_HOURS = 1
MAX_HYDROMETRY_STALE_HOURS = 72

# A place (commune) whose VigiEau water-use profiles are subentries (#54).
LOCATION_ENTRY_TYPE = "location"
RESTRICTIONS_SUBENTRY_TYPE = "restrictions"
# Flood-vigilance sections of a place (#58); at most one per place.
VIGILANCE_SUBENTRY_TYPE = "vigilance"
# VigiEau collection (#55): fixed 6 h cadence, no option yet (ADR-0007).
# The bounds of docs/CONFIG_FLOW.md are kept for a future option.
DEFAULT_VIGIEAU_SCAN_INTERVAL_MINUTES = 360
MIN_VIGIEAU_SCAN_INTERVAL_MINUTES = 60
MAX_VIGIEAU_SCAN_INTERVAL_MINUTES = 1440
# Without a successful collection for this long, every state is unknown.
VIGIEAU_STALE_HOURS = 24
