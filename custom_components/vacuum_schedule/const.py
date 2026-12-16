"""Constants for Vacuum Schedule."""

DOMAIN = "vacuum_schedule"

CONF_VACUUM = "vacuum"
CONF_RUN_BUFFER = "run_buffer"
DEFAULT_RUN_BUFFER = 15
MIN_RUN_BUFFER = 5
MAX_RUN_BUFFER = 240

DEFAULT_RUN_WINDOW = 60

STORAGE_VERSION = 1

CARDS_FILE = "vacuum-schedule-cards.js"
CARDS_URL = f"/{DOMAIN}/{CARDS_FILE}"

EVENT_RUN = "vacuum_schedule_run"
EVENT_ANNOUNCE = "vacuum_schedule_announce"

ATTR_SCHEDULES = "schedules"

SERVICE_ADD_SCHEDULE = "add_schedule"
SERVICE_UPDATE_SCHEDULE = "update_schedule"
SERVICE_DELETE_SCHEDULE = "delete_schedule"
SERVICE_HAS_RUN = "has_run"
SERVICE_HAS_ANNOUNCED = "has_announced"
SERVICE_GET_ROOM_NAMES = "get_room_names"
SERVICE_GET_ROOMS = "get_rooms"
SERVICE_ADD_ROOM = "add_room"
SERVICE_UPDATE_ROOM = "update_room"
SERVICE_DELETE_ROOM = "delete_room"


def storage_key(entry_id: str) -> str:
    """Return the storage key for one config entry."""
    return f"{DOMAIN}.{entry_id}"
