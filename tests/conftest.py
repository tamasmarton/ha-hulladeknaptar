"""A made-up calendar in the provider's format."""

from http import HTTPStatus
from unittest.mock import patch

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.hulladeknaptar.const import CALENDAR_URL, DEFAULT_OPTIONS, DOMAIN, SZELEKTIV_LIST, URL

DATA = {
    "year": 2027,
    "towns": [
        {"n": "Egyfalva", "s": 0},
        {"n": "Utcás", "u": [["Fő utca", [1]], ["Tó utca", [0, 1]], *([f"{n}. utca", [0]] for n in range(1, 6))]},
    ],
    "sch": [
        {"k": "Falu", "d": {"v": [105, 112, 119], "s": [105, 122], "z": [305], "f": [108]}},
        {"k": "Társasházak", "d": {"v": [104, 107], "s": [], "z": [], "f": []}},
    ],
}


@pytest.fixture(autouse=True)
def _integration(enable_custom_integrations):
    """Load the integration; the frontend itself is not needed."""
    with patch("custom_components.hulladeknaptar.add_extra_js_url") as add:
        yield add


@pytest.fixture(autouse=True)
async def _hass(hass):
    await hass.config.async_set_time_zone("Europe/Budapest")
    hass.config.components.add("frontend")


LOCAL_FILE = """
town: Körzetes
year: 2027
provider: Minta Kft.
page: https://example.com/naptar
collections:
  fenyo: {dates: {1: [8]}}
zonings:
  - name: Vegyes
    districts:
      - name: I. (szerda)
        collections: {vegyes: {weekly: szerda}}
        streets: [Fő utca, Hosszú utca, Tó utca (páros oldal)]
      - name: II. (csütörtök)
        collections: {vegyes: {weekly: csütörtök, except: {1: [7]}, dates: {1: [9]}}}
        streets: [Ág utca, Kettős utca]
  - name: Papír és műanyag
    districts:
      - name: Észak
        collections: {papir: {dates: {1: [7]}}, muanyag: {dates: {1: [14]}}}
        streets: [Ág utca, Hosszú utca (1. szakasz), Kettős utca, Tó utca]
      - name: Dél
        collections: {papir: {dates: {1: [6]}}, muanyag: {dates: {1: [13]}}}
        streets: [Fő utca, Hosszú utca (2. szakasz), Kettős utca]
"""


@pytest.fixture(autouse=True)
def calendars(tmp_path):
    """The folder of the town files: empty unless a test puts something there."""
    with patch("custom_components.hulladeknaptar.local.FOLDER", tmp_path):
        yield tmp_path


@pytest.fixture
def local(calendars, aioclient_mock):
    """A town with two independent zonings, and nothing newer in the repository."""
    for year in (2027, 2028):
        aioclient_mock.get(CALENDAR_URL.format(year=year, name="korzetes"), status=HTTPStatus.NOT_FOUND)
    path = calendars / "2027" / "korzetes.yaml"
    path.parent.mkdir()
    path.write_text(LOCAL_FILE, encoding="utf-8")
    return path


@pytest.fixture
def source(aioclient_mock):
    """The provider's site: only the file of 2027."""
    for year in (2026, 2028):
        aioclient_mock.get(URL.format(year=year), status=HTTPStatus.NOT_FOUND)
    aioclient_mock.get(URL.format(year=2027), json=DATA)
    return aioclient_mock


@pytest.fixture
def entry(hass):
    """A place in the village."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Egyfalva",
        data={"town": "Egyfalva", "street": None, "district": None},
        options=DEFAULT_OPTIONS,
        entry_id="egy",
    )
    entry.add_to_hass(hass)
    return entry


@pytest.fixture(autouse=True)
def szelektiv_list(aioclient_mock):
    """The towns of Szelektív Nonprofit Kft., for the setup of the others."""
    aioclient_mock.get(SZELEKTIV_LIST, text='<a href="/telepules/masfalva" data-settlement-name="Másfalva">Másfalva</a>')
