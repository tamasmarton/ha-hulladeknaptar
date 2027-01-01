"""Looks for next year's calendars at the providers, and makes the files of those convert.py understands.

    python tools/calendars/collect.py [--year 2028] [--report report.md]

It goes through the towns that have a file from an earlier year but none from this one. Nothing is guessed: a calendar that is
not understood, or divides the town in another way than before, is only listed for a person. Run by the workflow calendars.yml.

Needs Python 3.13 or newer, and: pip install pyyaml pypdf pdfplumber
"""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import date
from html import unescape
from http.cookiejar import CookieJar
from pathlib import Path
import re
import sys
import tempfile
import time
from urllib.error import HTTPError
from urllib.parse import quote, unquote, urlencode, urljoin, urlsplit
from urllib.request import HTTPCookieProcessor, OpenerDirector, Request, build_opener

import convert

SOURCE = re.compile(r"^# Forrás: (https?://\S+)$", re.MULTILINE)
DTKH = "https://www.dtkh.hu"
SZELEKTIV = "https://szelektivkft.hu/telepulesek"
AGENT = {"User-Agent": "Mozilla/5.0 (compatible; hulladeknaptar)"}
MAX_BYTES = 30_000_000
MADE_BY = "# A tools/calendars/collect.py készítette."

DONE, READY, BY_HAND, MISSING, FAILED = "done", "ready", "by hand", "missing", "failed"
HEADINGS = {
    DONE: "Elkészült, átnézésre vár",
    READY: "Korábbról már megvan",
    BY_HAND: "Megjelent, de kézzel kell elkészíteni",
    FAILED: "Nem sikerült megnézni",
    MISSING: "Még nem találtam",
}


@dataclass(frozen=True, slots=True)
class Result:
    """What became of a town."""

    town: str
    state: str
    url: str = ""
    notes: list[str] = field(default_factory=list)


def target_year(today: date) -> int:
    """In December the next one, otherwise this one."""
    return today.year + (today.month == 12)


def fetch(url: str, opener: OpenerDirector | None = None, form: dict[str, str] | None = None) -> tuple[str, bytes]:
    """The final address and the content."""
    address = quote(url, safe="/:?&=%#+,;@()'!~*$")
    request = Request(address, data=urlencode(form).encode() if form else None, headers=AGENT)
    for last in (False, True):  # a lost connection is tried once more
        try:
            with (opener or build_opener()).open(request, timeout=40) as response:
                content = response.read(MAX_BYTES + 1)
                if len(content) > MAX_BYTES:
                    raise ValueError("túl nagy fájl")
                return response.url, content
        except OSError as err:
            if last or isinstance(err, HTTPError):
                raise
            time.sleep(2)
    raise AssertionError


def dtkh_link(page: str, year: int) -> str | None:
    """The calendar on the page of a town. The title decides: the files of a year may be named after another."""
    for href, title in re.findall(r'<a href="(/dl/city/[^"]+)"[^>]*title="([^"]*)"', page):
        if re.fullmatch(rf"Hulladéknaptár\s+{year}\.?", unescape(title).strip(), re.IGNORECASE):
            return urljoin(DTKH, unescape(href))
    return None


def szelektiv_link(page: str, year: int) -> str | None:
    """The calendar on the page of a town."""
    links = re.findall(r'<a [^>]*href="([^"]*/megtekintes/\d+)"[^>]*>\s*<span class="document-title">([^<]*)<', page)
    return next((href for href, title in links if f"{year}. évi hulladéknaptár" in unescape(title)), None)


def same_address(url: str, year: int) -> str | None:
    """Last year's address with this year in it. The folder of the uploads is of the year before."""
    changed = url.replace(f"/uploads/{year - 2}/", f"/uploads/{year - 1}/")
    changed = re.sub(rf"(?<!\d){year - 1}(?!\d|_)", str(year), changed.replace(f"/uploads/{year - 1}/", "/uploads/#/"))
    changed = changed.replace("/uploads/#/", f"/uploads/{year - 1}/")
    return changed if str(year) in unquote(changed) else None


class Finder:
    """Finds the address of a town's calendar."""

    def __init__(self, year: int) -> None:
        """The lists of the towns are read when they are first needed."""
        self.year = year
        self._dtkh: dict[str, str] | None = None
        self._szelektiv: dict[str, str] | None = None

    def prepare(self, sources: list[str]) -> None:
        """Read the lists of the providers in use. A failure is reported at their towns."""
        if any("dtkh.hu" in url for url in sources):
            try:
                page = fetch(f"{DTKH}/telepules")[1].decode("utf-8", "replace")
                self._dtkh = {unescape(n).strip(): i for i, n in re.findall(r'<option value="(\d+)">([^<]+)<', page)}
            except OSError as err:
                print(f"{DTKH}: {err}", file=sys.stderr)
        if any("szelektivkft.hu" in url for url in sources):
            try:
                page = fetch(SZELEKTIV)[1].decode("utf-8", "replace")
                links = re.findall(r'<a href="([^"]+)" data-settlement-name="([^"]+)"', page)
                self._szelektiv = {unescape(name).strip(): href for href, name in links}
            except OSError as err:
                print(f"{SZELEKTIV}: {err}", file=sys.stderr)

    def find(self, town: str, source: str) -> str | None:
        """The address, or None when it is not published. Raises OSError when the site cannot tell."""
        host = urlsplit(source).hostname or ""
        if host.endswith("dtkh.hu"):
            if not self._dtkh or town not in self._dtkh:
                raise OSError("a település nincs a DTkH listáján")
            opener = build_opener(HTTPCookieProcessor(CookieJar()))  # the site remembers the chosen town
            form = {"referer": f"{DTKH}/telepules", "id_city": self._dtkh[town]}
            return dtkh_link(fetch(f"{DTKH}/city", opener, form)[1].decode("utf-8", "replace"), self.year)
        if host.endswith("szelektivkft.hu"):
            if not self._szelektiv or town not in self._szelektiv:
                raise OSError("a település nincs a Szelektív Nonprofit Kft. listáján")
            return szelektiv_link(fetch(self._szelektiv[town])[1].decode("utf-8", "replace"), self.year)
        if not (url := same_address(source, self.year)):
            return None
        try:
            final, _ = fetch(url)
        except HTTPError as err:
            if err.code in (404, 410):
                return None
            raise
        return url if str(self.year) in unquote(final) else None  # some sites send a missing file to the front page


def shape(calendar) -> list[tuple[str, frozenset[str]]]:
    """The districts with their streets: the places that are set up are found by these."""
    return sorted((d.name, frozenset(d.streets)) for z in calendar.zonings for d in z.districts)


def make(town: str, url: str, content: bytes, year: int, before) -> tuple[str, list[str]]:
    """The text of the file and the remarks. Raises NotUnderstood or InvalidFile when a person has to do it."""
    if not content.startswith(b"%PDF"):
        raise convert.NotUnderstood("nem PDF")
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "calendar.pdf"
        path.write_bytes(content)
        try:
            text = convert.read_text(path)
            data = convert.parse_dtkh(text, convert.read_tables(path)) if "dtkh.hu" in text else convert.parse_mohu_budapest(text)
        except Exception as err:  # a damaged or an unusual PDF can fail in any way
            print(f"{town}: {type(err).__name__}: {err}", file=sys.stderr)
            raise convert.NotUnderstood("ezt az elrendezést a program nem ismeri") from err
    if before.out_by != convert.calendar_file.OUT_BY:  # convert.py does not read it
        data = {k: data[k] for k in ("town", "year", "provider", "page")} | {"out_by": before.out_by} | data
    result = f"# Forrás: {url}\n{MADE_BY}\n{convert.dump(data)}"
    calendar = convert.calendar_file.TownCalendar.from_text(result)
    if (calendar.town, calendar.year) != (town, year):
        raise convert.NotUnderstood(f"a naptár erről szól: {calendar.town}, {calendar.year}")
    if shape(calendar) != shape(before):
        raise convert.NotUnderstood("a körzetek vagy az utcák mások, mint a tavalyi fájlban")
    kinds, old = ({k for z in c.zonings for d in z.districts for k in d.days} for c in (calendar, before))
    if kinds != old:
        raise convert.NotUnderstood(f"más hulladékfajták, mint tavaly: {', '.join(sorted(kinds ^ old))}")
    changed = calendar.out_by != convert.calendar_file.OUT_BY
    note = [f"a {calendar.out_by}-s kitételi határidő a tavalyi fájlból való"] if changed else []
    return result, note + convert.remarks(calendar)


def collect(path: Path, finder: Finder) -> Result:
    """Look for the next calendar of the town in this file."""
    text = path.read_text(encoding="utf-8")
    before = convert.calendar_file.TownCalendar.from_text(text)
    town = before.town
    if not (source := SOURCE.search(text)):
        return Result(town, BY_HAND, before.page, ["a tavalyi fájlban nincs letölthető forrás, magadnak kell megkeresned"])
    try:
        if not (url := finder.find(town, source[1])):
            return Result(town, MISSING, before.page)
        content = fetch(url)[1]
    except (OSError, ValueError) as err:
        return Result(town, FAILED, before.page, [str(err) or type(err).__name__])
    url = quote(unquote(url), safe="/:?&=#+,;@()'!~*$")
    try:
        result, remarks = make(town, url, content, finder.year, before)
    except (convert.NotUnderstood, convert.InvalidFile) as err:
        return Result(town, BY_HAND, url, [str(err)])
    place = convert.CALENDARS / str(finder.year) / path.name
    place.parent.mkdir(parents=True, exist_ok=True)
    place.write_text(result, encoding="utf-8")
    return Result(town, DONE, url, remarks)


def newest_files(year: int) -> list[Path]:
    """The newest earlier file of each town that has none from this year."""
    files: dict[str, Path] = {}
    for path in sorted(convert.CALENDARS.glob("*/*.yaml")):
        if int(path.parent.name) <= year:
            files[path.name] = path
    return [path for path in files.values() if int(path.parent.name) < year]


def ready(year: int) -> list[Result]:
    """The files of this year that are there already, from an earlier run or by hand."""
    found = []
    for path in sorted((convert.CALENDARS / str(year)).glob("*.yaml")):
        text = path.read_text(encoding="utf-8")
        calendar = convert.calendar_file.TownCalendar.from_text(text)
        source = SOURCE.search(text)
        notes = convert.remarks(calendar) if MADE_BY in text else []
        found.append(Result(calendar.town, READY, source[1] if source else calendar.page, notes))
    return found


def report(results: list[Result], year: int) -> str:
    """For the pull request."""
    lines = [
        f"A szolgáltatók {year}-es naptárai, amelyeket a `tools/calendars/collect.py` talált. **Beolvasztás előtt nézd át őket "
        "az eredeti mellett.** A kézzel elkészített fájlokat is erre az ágra teheted: a következő futás nem írja felül őket.",
    ]
    for state, heading in HEADINGS.items():
        found = sorted((r for r in results if r.state == state), key=lambda r: convert.calendar_file.sort_key(r.town))
        if not found:
            continue
        lines += ["", f"## {heading} ({len(found)})", ""]
        if state == MISSING:
            lines.append(", ".join(r.town for r in found))
            continue
        for r in found:
            lines.append(f"- [{r.town}]({r.url})" + (f": {'; '.join(' '.join(n.split()) for n in r.notes)}" if r.notes else ""))
    return "\n".join(lines) + "\n"


def main() -> int:
    """Go through the towns."""
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--year", type=int, default=target_year(date.today()))
    parser.add_argument("--report", type=Path, help="write the summary here too")
    args = parser.parse_args()
    before = ready(args.year)
    paths = newest_files(args.year)
    finder = Finder(args.year)
    finder.prepare([m[1] for path in paths if (m := SOURCE.search(path.read_text(encoding="utf-8")))])
    with ThreadPoolExecutor(4) as pool:  # a few at a time, to be polite
        results = before + list(pool.map(lambda path: collect(path, finder), paths))
    text = report(results, args.year)
    print(text)
    if args.report:
        args.report.write_text(text, encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
