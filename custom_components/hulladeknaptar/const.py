"""Names shared by the integration."""

from __future__ import annotations

from datetime import timedelta
import logging

DOMAIN = "hulladeknaptar"
LOGGER = logging.getLogger(__package__)

URL = "https://ugyfelszolgalat-vertikalgroup.hu/media/hulladeknaptar/data-{year}.json"
PAGE = "https://ugyfelszolgalat-vertikalgroup.hu/hulladeknaptar"
# The calendar files of the towns: a new one gets to the users without a new version of the integration
CALENDAR_URL = "https://raw.githubusercontent.com/namenyi/ha-hulladeknaptar/main/custom_components/hulladeknaptar/calendars/{year}/{name}.yaml"
SZELEKTIV_LIST = "https://szelektivkft.hu/telepulesek"
SZELEKTIV_TOWN = "https://szelektivkft.hu/telepules/{slug}"
UPDATE_INTERVAL = timedelta(hours=12)
RETRY_INTERVAL = timedelta(hours=1)  # while the site is not available

CONF_PROVIDER = "provider"  # missing from the places of VERTIKAL Group
CONF_SLUG = "slug"
PROVIDER_SZELEKTIV = "szelektiv"

CONF_TOWN = "town"
CONF_STREET = "street"
CONF_DISTRICT = "district"
CONF_DISTRICTS = "districts"
CONF_SOURCE = "source"

CONF_BILL = "bill"
CONF_BILLS = "bills"

CONF_EVENING = "evening"
CONF_EVENING_TIME = "evening_time"
CONF_MORNING = "morning"
CONF_MORNING_TIME = "morning_time"
CONF_TARGETS = "targets"
# Where the calendar does not tell when the bins have to be out
OUT_BY = "5:00"
DEFAULT_OPTIONS = {
    CONF_EVENING: True,
    CONF_EVENING_TIME: "19:00:00",
    CONF_MORNING: False,
    CONF_MORNING_TIME: "04:45:00",
    CONF_TARGETS: [],
}

# Every kind of waste, in the order they are listed. A new one also needs its texts in reminder.py, icons.json, the translations
# and the card
KINDS = ("vegyes", "szelektiv", "papir", "muanyag", "uveg", "zold", "fenyo")
# The kinds VERTIKAL knows, and their keys in its file
VERTIKAL_KINDS = {"vegyes": "v", "szelektiv": "s", "zold": "z", "fenyo": "f"}
