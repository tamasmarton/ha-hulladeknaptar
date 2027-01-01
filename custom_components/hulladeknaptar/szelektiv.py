"""The calendars of Szelektív Nonprofit Kft.: a page and a yearly PDF for each town.

The PDF is turned into the format of `schedule.YearFile`. Strict on purpose, as with the bills: a calendar that is not
understood, or that has several districts, is refused. Nothing is guessed.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from html.parser import HTMLParser
from io import BytesIO
import re
from typing import Any

from aiohttp import ClientError, ClientTimeout
from yarl import URL

from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.util import dt as dt_util

from .const import DOMAIN, LOGGER, PROVIDER_SZELEKTIV, SZELEKTIV_LIST, SZELEKTIV_TOWN
from .schedule import InvalidFile, Place, YearFile
from .source import Source

TIMEOUT = ClientTimeout(total=60)
MAX_BYTES = 10 * 1024 * 1024
MAX_PAGES = 10
# The PDF has no validators, so the same address is downloaded again only this often
KEEP = timedelta(days=7)
KEEP_REFUSED = timedelta(days=1)
NOT_READ = YearFile({"year": 0, "towns": [], "sch": []}, 0)

MONTHS = [
    "január",
    "február",
    "március",
    "április",
    "május",
    "június",
    "július",
    "augusztus",
    "szeptember",
    "október",
    "november",
    "december",
]
WEEKDAYS = ["hétfő", "kedd", "szerda", "csütörtök", "péntek", "szombat", "vasárnap"]
TITLE = re.compile(r"(\d{4})\. ?évi hulladéknaptár")
CELL = re.compile(r"\d{1,2}(?:[,;.]\d{1,2})*[,;.]?")
# In these months only Christmas trees are taken from the row of the garden waste; "fenyőfákat is": trees as well
TREES = re.compile(r"januári(.{0,30}?februári)?.{0,60}?kizárólag.{0,90}?fenyőfákat(is)?")


@dataclass(frozen=True, slots=True)
class Item:
    """A piece of text on the page, in points from the bottom left corner."""

    x: float
    y: float
    text: str

    @property
    def plain(self) -> str:
        """Without spaces and capitals: both differ from file to file."""
        return _plain(self.text)


def _plain(text: str) -> str:
    return "".join(text.split()).casefold()


def read_pdf(content: bytes) -> list[Item]:
    """The pieces of text of the first page; the others are lists of streets. Slow: not for the event loop."""
    from pypdf import PdfReader  # noqa: PLC0415 - only needed when there is a new file

    items: list[Item] = []

    def visit(text: str, cm: list[float], tm: list[float], font: Any, size: Any) -> None:
        if text.strip():
            x, y = tm[4] * cm[0] + tm[5] * cm[2] + cm[4], tm[4] * cm[1] + tm[5] * cm[3] + cm[5]
            items.append(Item(x, y, text.strip()))

    try:
        reader = PdfReader(BytesIO(content))
        if not 0 < len(reader.pages) <= MAX_PAGES:
            raise InvalidFile("unexpected number of pages")
        reader.pages[0].extract_text(visitor_text=visit)
    except InvalidFile:
        raise
    except Exception as err:  # a damaged file can fail in any way
        raise InvalidFile(f"not a readable PDF: {err!r}") from err
    return items


def parse(items: Iterable[Item], town: str, year: int) -> dict[str, Any]:
    """The calendar of a town in the format of `YearFile`."""
    items = sorted(items, key=lambda i: (-round(i.y), i.x))
    text = "".join(i.plain for i in items)
    if f"{year}.évihulladéknaptár" not in text or _plain(town) not in text:
        raise InvalidFile(f"not the calendar of {town} for {year}")

    heads = [[i for i in items if i.plain == month] for month in MONTHS]
    if any(len(found) != 1 for found in heads):
        raise InvalidFile("the names of the months are not found")
    columns = [found[0] for found in heads]
    top, left = min(i.y for i in columns), columns[0].x
    if max(i.y for i in columns) - top > 5 or columns != sorted(columns, key=lambda i: i.x):
        raise InvalidFile("the months are not in one row")

    labels = [i for i in items if top - 120 < i.y < top - 5 and i.x < left - 20]
    rows = {key: [i for i in labels if i.plain.startswith(name)] for key, name in (("s", "szelektív"), ("z", "zöld"))}
    if any(len(found) != 1 for found in rows.values()):
        raise InvalidFile("not exactly one row of each kind: the town may have several districts")
    days = {key: _row(items, found[0], columns, rows, year) for key, found in rows.items()}

    days["f"] = []
    if match := TREES.search(text):
        months = (1, 2) if match[1] else (1,)
        days["f"] = [n for n in days["z"] if n // 100 in months]
        if not match[2]:
            days["z"] = [n for n in days["z"] if n // 100 not in months]
    first = date(year, 1, 1)
    start = first + timedelta(days=(_weekday(items) - first.weekday()) % 7)
    every = (start + timedelta(days=7 * week) for week in range(53))
    days["v"] = [d.month * 100 + d.day for d in every if d.year == year]
    return {"year": year, "towns": [{"n": town, "s": 0}], "sch": [{"k": "", "d": days}]}


def _row(items: list[Item], label: Item, columns: list[Item], rows: dict[str, list[Item]], year: int) -> list[int]:
    """The days in the row of this label, as month * 100 + day."""
    others = [found[0] for found in rows.values() if found[0] is not label]
    cells: dict[int, list[Item]] = {}
    for item in items:
        off = abs(item.y - label.y)
        if item.x < columns[0].x - 20 or off > 18 or any(abs(item.y - other.y) < off for other in others):
            continue
        if not re.search(r"\d", item.plain):
            continue  # a remark, such as "fenyőfa szállítás"
        if not re.fullmatch(r"[\d,;.]+", item.plain):
            raise InvalidFile(f"unknown remark: {item.text}")
        month = min(range(12), key=lambda m: abs(columns[m].x - item.x))
        if abs(columns[month].x - item.x) > 30:
            raise InvalidFile(f"a day outside of the months: {item.text}")
        cells.setdefault(month + 1, []).append(item)
    found: list[date] = []
    for month, parts in sorted(cells.items()):
        cell = " ".join(i.plain for i in sorted(parts, key=lambda i: i.x))
        cell = re.sub(r"(?<=[,;.]) | (?=[,;.])", "", cell)  # a space left between two numbers is refused
        if max(i.y for i in parts) - min(i.y for i in parts) > 3 or not CELL.fullmatch(cell):
            raise InvalidFile(f"unknown days in month {month}: {cell}")
        try:
            found += [date(year, month, int(n)) for n in re.findall(r"\d+", cell)]
        except ValueError as err:
            raise InvalidFile(f"no such day in month {month}: {cell}") from err
    if len(cells) < 9 or found != sorted(set(found)):
        raise InvalidFile(f"the row of {label.text} is not complete")
    # Nearly always the same weekday. It would not be, if a day got under another month
    if Counter(d.weekday() for d in found).most_common(1)[0][1] < 0.7 * len(found):
        raise InvalidFile(f"the row of {label.text} has too many different weekdays")
    return [d.month * 100 + d.day for d in found]


def _weekday(items: list[Item]) -> int:
    """The weekday of the general waste. It is beside or under its title, which may be in several lines."""
    titles = [i for i in items if re.match(r"vegyes(hulladékgyűjtésinap|$)", i.plain)]
    if len(titles) != 1:
        raise InvalidFile("the day of the general waste is not found")
    title = titles[0]
    near = [i for i in items if -40 < i.y - title.y < 3 and -5 < i.x - title.x < 310]
    found = set(re.findall("|".join(WEEKDAYS), " ".join(i.plain for i in near)))
    if len(found) != 1:
        raise InvalidFile("not exactly one day for the general waste: the town may have several districts")
    return WEEKDAYS.index(found.pop())


class _Links(HTMLParser):
    """The links of a page: attributes and text."""

    def __init__(self, page: str) -> None:
        super().__init__()
        self.links: list[tuple[dict[str, str | None], str]] = []
        self._open = False
        self.feed(page)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "a":
            self.links.append((dict(attrs), ""))
            self._open = True

    def handle_endtag(self, tag: str) -> None:
        if tag == "a":
            self._open = False

    def handle_data(self, data: str) -> None:
        if self._open:
            attrs, text = self.links[-1]
            self.links[-1] = (attrs, text + data)


def parse_towns(page: str) -> dict[str, str]:
    """The towns and the last part of the address of their pages."""
    towns = {}
    for attrs, _ in _Links(page).links:
        name, slug = attrs.get("data-settlement-name"), (attrs.get("href") or "").rstrip("/").rpartition("/")[2]
        if name and re.fullmatch(r"[a-z0-9-]+", slug):
            towns[name] = slug
    return towns


def parse_calendars(page: str) -> dict[int, list[str]]:
    """The addresses of the calendars on the page of a town, by year."""
    found: dict[int, list[str]] = {}
    for attrs, text in _Links(page).links:
        href = attrs.get("href") or ""
        if (title := TITLE.search(" ".join(text.split()))) and re.search(r"/megtekintes/\d+$", href):
            url = URL(SZELEKTIV_LIST).join(URL(href))
            if url.host == URL(SZELEKTIV_LIST).host and str(url) not in found.setdefault(int(title[1]), []):
                found[int(title[1])].append(str(url))
    return found


async def async_get_towns(hass: HomeAssistant) -> dict[str, str]:
    """Download the list of the towns."""
    async with async_get_clientsession(hass).get(SZELEKTIV_LIST, timeout=ClientTimeout(total=30)) as response:
        response.raise_for_status()
        towns = parse_towns(await response.text())
    if not towns:
        raise InvalidFile("the list of the towns is empty")
    return towns


class SzelektivSource(Source):
    """The list of the towns for the setup, then the calendars of one town. Not shared: a town can only be added once."""

    key = PROVIDER_SZELEKTIV
    name = "Szelektív Nonprofit Kft."

    def __init__(self, hass: HomeAssistant) -> None:
        """Start without a town."""
        super().__init__(hass)
        self._slugs: dict[str, str] = {}
        self._town = ""
        self._refused: dict[str, tuple[datetime, str]] = {}

    def _open(self, town: str, slug: str) -> None:
        """Turn to this town: each has its own copy on the disk."""
        if slug != self.slug:
            super().__init__(self._hass, f"{DOMAIN}.szelektiv.{slug}")
            self._town, self.slug = town, slug

    async def async_check(self, place: Place | None = None) -> None:
        """Without a place, get the list of the towns."""
        if place:
            self._open(place.town, place.slug or "")
            await super().async_check(place)
            return
        try:
            self._slugs = await async_get_towns(self._hass)
        except (ClientError, TimeoutError, ValueError, InvalidFile) as err:
            LOGGER.warning("The towns of %s are not available: %s", self.name, str(err) or type(err).__name__)

    async def async_prepare(self, town: str) -> str | None:
        """The calendar is only known now: there may be none, or one that cannot be read."""
        self._open(town, self._slugs[town])
        await super().async_check()
        if self.files:
            return None
        await self.async_remove()
        return "not_understood" if self.refused else "no_calendar" if self.answered else "cannot_connect"

    async def async_forget(self, place: Place) -> None:
        """Delete the copy of a place."""
        self._open(place.town, place.slug or "")
        await self.async_remove()

    def towns(self) -> dict[str, YearFile]:
        """All the towns on the list; only the prepared one has its calendar."""
        return dict.fromkeys(self._slugs, self.files[max(self.files)] if self.files else NOT_READ)

    def credit(self, place: Place) -> tuple[str, str]:
        """Who publishes the days, and where."""
        return self.name, SZELEKTIV_TOWN.format(slug=place.slug)

    async def _check_year(self, year: int) -> bool:
        """Get the PDF if its address changed, or if our copy is a week old. False when there is none and never was."""
        saved = self._saved.get(str(year))
        session = async_get_clientsession(self._hass)
        async with session.get(SZELEKTIV_TOWN.format(slug=self.slug), timeout=TIMEOUT) as response:
            response.raise_for_status()
            urls = parse_calendars(await response.text()).get(year, [])
        if not urls and not saved:
            return False
        if len(urls) != 1:
            raise InvalidFile(f"{len(urls)} calendars instead of one")
        url, now = urls[0], dt_util.utcnow()
        if saved and saved["url"] == url and now - datetime.fromisoformat(saved["downloaded"]) < KEEP:
            return True
        if (refused := self._refused.get(url)) and now - refused[0] < KEEP_REFUSED:
            raise InvalidFile(refused[1])
        async with session.get(url, timeout=TIMEOUT) as response:
            response.raise_for_status()
            if int(response.headers.get("Content-Length", 0)) > MAX_BYTES:
                raise InvalidFile("the file is too big")
            content = await response.read()
        try:
            data = await self._hass.async_add_executor_job(lambda: parse(read_pdf(content), self._town, year))
            file = YearFile(data, year)
        except InvalidFile as err:
            self._refused[url] = (now, str(err))
            raise
        self._keep(year, file, {"url": url, "downloaded": now.isoformat(), "data": data})
        return True
