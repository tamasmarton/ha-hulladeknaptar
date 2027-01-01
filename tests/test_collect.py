"""The script that looks for next year's calendars, without the internet."""

from datetime import date
import importlib
from pathlib import Path
import sys
from urllib.error import HTTPError, URLError

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "tools/calendars"))
collect = importlib.import_module("collect")
convert = collect.convert

HEAD = "town: {town}\nyear: 2027\nprovider: Minta\npage: https://example.com\n"
OLD = "# Forrás: https://example.com/2027/minta-2027.pdf\n" + HEAD + "collections: {{vegyes: {{weekly: kedd}}}}\n"
NEW = {"provider": "Minta", "page": "https://example.com", "collections": {"vegyes": {"weekly": "szerda"}}}


@pytest.fixture
def folder(tmp_path, monkeypatch):
    """One town with a file of 2027."""
    monkeypatch.setattr(convert, "CALENDARS", tmp_path)
    monkeypatch.setattr(collect.time, "sleep", lambda seconds: None)
    (tmp_path / "2027").mkdir()
    (tmp_path / "2027/minta.yaml").write_text(OLD.format(town="Minta"), encoding="utf-8")
    return tmp_path


@pytest.fixture
def pdf(monkeypatch):
    """The answer of the site, and what is read from it."""
    data = {"town": "Minta", "year": 2028, **NEW}
    monkeypatch.setattr(collect, "fetch", lambda url, *args: (url, b"%PDF-1.7"))
    monkeypatch.setattr(convert, "read_text", lambda path: "")
    monkeypatch.setattr(convert, "parse_mohu_budapest", lambda text: data)
    return data


def _collect(folder):
    [path] = collect.newest_files(2028)
    return collect.collect(path, collect.Finder(2028))


@pytest.mark.parametrize(("today", "year"), [(date(2027, 11, 30), 2027), (date(2027, 12, 1), 2028), (date(2028, 1, 2), 2028)])
def test_target_year(today, year):
    assert collect.target_year(today) == year


@pytest.mark.parametrize(
    ("old", "new"),
    [
        ("https://a.hu/pdf/2027/2051_Bia_Naptar2027.pdf", "https://a.hu/pdf/2028/2051_Bia_Naptar2028.pdf"),
        ("https://a.hu/pdf/2027/2027_Domos_Naptar2027.pdf", "https://a.hu/pdf/2028/2027_Domos_Naptar2028.pdf"),  # postal code
        ("https://a.hu/uploads/2026/12/naptar_2027.pdf", "https://a.hu/uploads/2027/12/naptar_2028.pdf"),
        ("https://a.hu/2027%20naptar/x.pdf", "https://a.hu/2028%20naptar/x.pdf"),
        ("https://a.hu/naptar.pdf", None),
    ],
)
def test_same_address(old, new):
    assert collect.same_address(old, 2028) == new


def test_dtkh_link():
    """The title decides, not the name of the file."""
    page = """<a href="/dl/city/1/x_Hulladeknaptar2025.pdf" target="_blank" class="dl-link" title="Hulladéknaptár 2026">
        <a href="/dl/city/2/LOM_2027.pdf" class="dl-link" title="Lomtalanítás 2027">
        <a href="/dl/city/3/Hulladéknaptár2027.pdf" class="dl-link" title="Hulladéknaptár 2027">"""
    assert collect.dtkh_link(page, 2027) == "https://www.dtkh.hu/dl/city/3/Hulladéknaptár2027.pdf"
    assert collect.dtkh_link(page, 2028) is None


def test_szelektiv_link():
    page = """<a class="d" href="https://s.hu/megtekintes/1"><span class="document-title">M – 2026. évi hulladéknaptár</span></a>
        <a class="d" href="https://s.hu/megtekintes/2"><span class="document-title">M – 2027. évi hulladéknaptár</span></a>"""
    assert collect.szelektiv_link(page, 2027) == "https://s.hu/megtekintes/2"
    assert collect.szelektiv_link(page, 2028) is None


def test_out_by_is_kept(folder, pdf):
    path = folder / "2027/minta.yaml"
    path.write_text(path.read_text(encoding="utf-8") + 'out_by: "4:00"\n', encoding="utf-8")
    assert "4:00" in _collect(folder).notes[0]
    assert "out_by: '4:00'\n" in (folder / "2028/minta.yaml").read_text(encoding="utf-8")


def test_done(folder, pdf):
    assert _collect(folder).state == collect.DONE
    text = (folder / "2028/minta.yaml").read_text(encoding="utf-8")
    assert text.startswith("# Forrás: https://example.com/2028/minta-2028.pdf\n")
    # The next run leaves it alone, but still lists it
    assert collect.newest_files(2028) == []
    [result] = collect.ready(2028)
    assert (result.town, result.state, result.url) == ("Minta", collect.READY, "https://example.com/2028/minta-2028.pdf")


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        ({"town": "Más"}, "erről szól: Más, 2028"),
        ({"year": 2027}, "erről szól: Minta, 2027"),
        ({"collections": {"vegyes": {"weekly": "kedd"}, "uveg": {"weekly": "kedd"}}}, "más hulladékfajták"),
        (
            {"zonings": [{"name": "Z", "districts": [{"name": "Új", "collections": {"uveg": {"weekly": "kedd"}}}]}]},
            "a körzetek vagy az utcák mások",
        ),
        ({"collections": {"vegyes": {"weekly": "holnap"}}}, "weekly"),
    ],
)
def test_by_hand(folder, pdf, change, reason):
    """What is not sure is not written."""
    pdf.update(change)
    result = _collect(folder)
    assert (result.state, result.url) == (collect.BY_HAND, "https://example.com/2028/minta-2028.pdf")
    assert reason in result.notes[0]
    assert not (folder / "2028").exists()


@pytest.mark.parametrize(
    ("error", "state"),
    [
        (HTTPError("https://example.com", 404, "Not Found", None, None), collect.MISSING),
        (HTTPError("https://example.com", 503, "Unavailable", None, None), collect.FAILED),
        (URLError("timed out"), collect.FAILED),
    ],
)
def test_not_found(folder, monkeypatch, error, state):
    def fetch(url, *args):
        raise error

    monkeypatch.setattr(collect, "fetch", fetch)
    assert _collect(folder).state == state


def test_front_page_instead_of_the_file(folder, monkeypatch):
    monkeypatch.setattr(collect, "fetch", lambda url, *args: ("https://example.com/", b"<html>"))
    assert _collect(folder).state == collect.MISSING


def test_report():
    results = [
        collect.Result("Érd", collect.MISSING),
        collect.Result("Ács", collect.MISSING),
        collect.Result("Bag", collect.DONE, "https://example.com/b.pdf", ["gyanús\nnap"]),
    ]
    text = collect.report(results, 2028)
    assert "## Elkészült, átnézésre vár (1)\n\n- [Bag](https://example.com/b.pdf): gyanús nap\n" in text
    assert text.endswith("(2)\n\nÁcs, Érd\n")
