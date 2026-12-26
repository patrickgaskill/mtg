"""Browser tests for the single-page report site, using Playwright and Chromium.

The site is generated from the fixture dataset and served locally. The page loads
AG Grid and Tippy from CDNs; each file is downloaded once per run, with retries, so
a brief CDN failure doesn't fail the tests. Set MTG_CDN_MIRROR to a folder of unpacked npm
packages (see `_CDN_FILES`) to serve them locally when offline. Set
CHROMIUM_EXECUTABLE to use a specific browser binary. A browser is required:
install one with `uv run playwright install chromium`.
"""

import http.server
import json
import os
import re
import shutil
import threading
from functools import lru_cache, partial
from pathlib import Path
from typing import Any, override
from urllib.parse import urlencode

import pytest
import requests
from playwright.sync_api import sync_playwright
from requests.adapters import HTTPAdapter
from urllib3.util import Retry

from mtg import cli
from mtg.aggregators import AGGREGATOR_CLASSES, REPORT_CATEGORIES
from mtg.config import Paths
from mtg.site import encode_rows

FIXTURES = Path(__file__).parent / "fixtures"

# CDN URL suffix -> path inside MTG_CDN_MIRROR (unpacked `npm pack` tarballs).
_CDN_FILES = {
    "ag-grid-community@33.2.1/dist/ag-grid-community.min.js": (
        "ag-grid-community-33.2.1/package/dist/ag-grid-community.min.js"
    ),
    "ag-grid-community@33.2.1/styles/ag-grid.css": (
        "ag-grid-community-33.2.1/package/styles/ag-grid.css"
    ),
    "ag-grid-community@33.2.1/styles/ag-theme-quartz.css": (
        "ag-grid-community-33.2.1/package/styles/ag-theme-quartz.css"
    ),
    "@popperjs/core@2.11.8/dist/umd/popper.min.js": (
        "popperjs-core-2.11.8/package/dist/umd/popper.min.js"
    ),
    "tippy.js@6.3.7/dist/tippy.css": "tippy.js-6.3.7/package/dist/tippy.css",
    "tippy.js@6.3.7": "tippy.js-6.3.7/package/dist/tippy-bundle.umd.min.js",
}

# The fixture cards point at a fake image host; failures loading them are expected.
_FAKE_IMAGE_HOST = "https://img.test/"


@lru_cache
def download_from_cdn(url: str) -> tuple[bytes, str] | None:
    """A CDN file's body and content type, or None if it still fails after retries."""
    retry = Retry(total=5, backoff_factor=1, status_forcelist=[429, 500, 502, 503, 504])
    with requests.Session() as session:
        session.mount("https://", HTTPAdapter(max_retries=retry))
        try:
            response = session.get(url, timeout=15)
            response.raise_for_status()
        except requests.RequestException:
            return None
    return response.content, response.headers["Content-Type"]


def serve_from_cdn(route):
    downloaded = download_from_cdn(route.request.url)
    if downloaded is None:
        return route.abort()
    body, content_type = downloaded
    return route.fulfill(body=body, content_type=content_type)


@pytest.fixture(scope="module")
def site_url(tmp_path_factory):
    paths = Paths(tmp_path_factory.mktemp("spa"))
    paths.types_file.parent.mkdir(parents=True)
    paths.manual.mkdir()
    shutil.copy(FIXTURES / "types.json", paths.types_file)
    shutil.copy(FIXTURES / "supercycles.yaml", paths.supercycles_file)
    site = paths.root / "site"
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(cli._State, "paths", paths)
        cli.generate(FIXTURES / "sample_cards.jsonl", site)

    handler = partial(QuietHandler, directory=str(site))
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{server.server_address[1]}/"
    server.shutdown()
    server.server_close()


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    @override
    def log_message(self, format: str, *args: Any) -> None:
        pass


@pytest.fixture(scope="module")
def browser():
    with sync_playwright() as p:
        executable = os.environ.get("CHROMIUM_EXECUTABLE")
        browser = p.chromium.launch(executable_path=executable or None)
        yield browser
        browser.close()


@pytest.fixture
def page(browser):
    context = browser.new_context(viewport={"width": 1280, "height": 900})
    mirror = os.environ.get("MTG_CDN_MIRROR")
    serve = serve_from_cdn
    if mirror:

        def serve_from_mirror(route):
            url = route.request.url
            for suffix, local in _CDN_FILES.items():
                if url.endswith(suffix):
                    return route.fulfill(path=str(Path(mirror) / local))
            return route.abort()

        serve = serve_from_mirror
    context.route(re.compile(r"cdn\.jsdelivr\.net|unpkg\.com"), serve)

    page = context.new_page()
    errors: list[str] = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on(
        "requestfailed",
        lambda r: None if r.url.startswith(_FAKE_IMAGE_HOST) else errors.append(r.url),
    )
    yield page
    context.close()
    assert errors == [], f"Page errors: {errors}"


def rows(page):
    return page.locator(".ag-center-cols-container .ag-row")


def wait_for_row_count(page, count):
    page.wait_for_function(
        "n => document.querySelectorAll('.ag-center-cols-container .ag-row').length === n",
        arg=count,
    )


def test_home_lists_every_report(page, site_url):
    page.goto(site_url)
    page.wait_for_selector("#report-list li")

    assert page.locator("#report-list li").count() == len(AGGREGATOR_CLASSES)
    assert re.fullmatch(
        r"Reports generated \d{4}-\d\d-\d\d \d\d:\d\d UTC\.", page.text_content("#generated-at")
    )
    assert page.title() == "MTG Card Data Reports"


def test_home_groups_reports_by_category(page, site_url):
    page.goto(site_url)
    page.wait_for_selector("#report-list li")

    assert page.locator("#report-list h2").all_text_contents() == list(REPORT_CATEGORIES)
    assert page.locator("#nav-select optgroup").count() == len(REPORT_CATEGORIES)


def test_home_search_filters_reports_and_sections(page, site_url):
    page.goto(site_url)
    page.wait_for_selector("#report-list li")

    page.fill("#report-search", "LEGENDARY first")
    assert page.locator("#report-list li:visible a").all_text_contents() == [
        "First Legendary by Creature Type"
    ]
    assert page.locator("#report-list h2:visible").all_text_contents() == ["Firsts"]

    page.fill("#report-search", "zzz")
    assert page.is_visible("#no-matches")

    page.fill("#report-search", "")
    assert page.locator("#report-list li:visible").count() == len(AGGREGATOR_CLASSES)
    assert page.is_hidden("#no-matches")


def test_home_shows_the_card_data_date(page, site_url):
    manifest = {
        "generatedAt": "2026-01-02 08:04 UTC",
        "dataDate": "2026-01-01",
        "reports": [],
        "setNames": {},
    }
    page.route("**/manifest.json", lambda route: route.fulfill(json=manifest))
    page.goto(site_url)
    page.wait_for_selector("#home-view:not([hidden])")

    assert page.text_content("#generated-at") == (
        "Scryfall card data from 2026-01-01. Reports generated 2026-01-02 08:04 UTC."
    )


def test_report_page(page, site_url):
    page.goto(site_url)
    page.click('#report-list a:text("Cards with the Most Functional Reprints")')
    page.wait_for_selector(".ag-row")

    assert page.url.endswith("#/most_functional_reprints")
    assert page.title() == "Cards with the Most Functional Reprints"
    assert "<strong>functional reprint</strong>" in page.inner_html("#report-explanation")
    assert page.input_value("#nav-select") == "most_functional_reprints"
    assert "Traditional cards only" in page.text_content("#report-scope")
    link = page.locator(".ag-row a.card-link").first
    assert link.get_attribute("href").startswith("https://scryfall.com/card/")


def test_switching_reports_replaces_the_grid(page, site_url):
    page.goto(site_url + "#/most_functional_reprints")
    page.wait_for_selector(".ag-row")

    page.select_option("#nav-select", "promo_types_by_name")
    page.wait_for_function(
        "document.querySelector('#report-title').textContent === 'Promo Types by Card Name'"
    )
    page.wait_for_selector(".ag-row")

    assert page.locator(".ag-root-wrapper").count() == 1
    assert page.is_hidden("#report-explanation")


def test_type_filters_hide_rows_and_persist_in_url(page, site_url):
    page.goto(site_url + "#/maximal_printed_types")
    page.wait_for_selector(".ag-row")
    before = rows(page).count()
    planeswalkers = page.locator("#report-filters label", has_text="Planeswalkers").locator("input")

    planeswalkers.uncheck()
    wait_for_row_count(page, before - 2)

    assert page.url.endswith("#/maximal_printed_types?types%3APlaneswalker=0")
    page.reload()
    page.wait_for_selector(".ag-row")
    assert not planeswalkers.is_checked()
    wait_for_row_count(page, before - 2)


def test_old_report_urls_redirect(page, site_url):
    page.goto(site_url + "maximal_printed_types.html?types:Planeswalker=0")
    page.wait_for_selector(".ag-row")

    assert "index.html#/maximal_printed_types" in page.url
    planeswalkers = page.locator("#report-filters label", has_text="Planeswalkers").locator("input")
    assert not planeswalkers.is_checked()


def test_back_button_returns_home(page, site_url):
    page.goto(site_url + "#/")
    page.wait_for_selector("#home-view:not([hidden])")
    page.goto(site_url + "#/supercycle_completion_time")
    page.wait_for_selector(".ag-row")

    page.go_back()
    page.wait_for_selector("#home-view:not([hidden])")

    assert page.is_hidden("#report-view")


def test_supercycle_rows_link_each_card(page, site_url):
    page.goto(site_url + "#/supercycle_completion_time")
    page.wait_for_selector(".ag-row")

    assert page.locator(".ag-row a.card-link", has_text="Dryad Arbor").count() == 1


def test_supercycle_cards_missing_from_scryfall_are_marked(page, site_url):
    page.goto(site_url + "#/supercycle_completion_time")
    page.wait_for_selector(".ag-row")

    assert page.locator(".card-missing").all_text_contents() == [
        "Nonexistent Card (not on Scryfall)"
    ]


@pytest.mark.parametrize("name", ["nope", "%"])
def test_unknown_report_shows_error_and_report_list(page, site_url, name):
    page.goto(f"{site_url}#/{name}")
    page.wait_for_selector("#app-error:not([hidden])")

    assert page.text_content("#app-error") == f'Unknown report "{name}".'
    assert page.locator("#report-list li").first.is_visible()


def test_no_horizontal_scroll_on_phones(page, site_url):
    page.set_viewport_size({"width": 375, "height": 800})
    page.goto(site_url + "#/first_creature_type_by_color")
    page.wait_for_selector(".ag-row")

    overflow = page.evaluate(
        "document.documentElement.scrollWidth - document.documentElement.clientWidth"
    )
    assert overflow <= 0


def sorted_column(page, field):
    """Sort by a column (ascending) and return its values from top to bottom."""
    page.click(f'.ag-header-cell[col-id="{field}"] .ag-header-cell-label')
    page.wait_for_selector(f'.ag-header-cell[col-id="{field}"][aria-sort="ascending"]')
    return visible_values(page, field)


def test_power_sorts_as_a_number(page, site_url):
    data = [{"power": p, "toughness": "1", "name": p} for p in ("10", "*", "2", "-1", "1+*", "1")]
    page.route(
        "**/first_card_by_power_toughness.json", lambda route: route.fulfill(json=encode_rows(data))
    )
    page.goto(site_url + "#/first_card_by_power_toughness")
    page.wait_for_selector(".ag-row")

    assert sorted_column(page, "power") == ["-1", "1", "1+*", "2", "10", "*"]


def test_supercycle_time_and_dates_sort_chronologically(page, site_url):
    data = [
        {"supercycle": "B", "time": "10 years", "days": 3652, "startDate": "2003-04-01"},
        {"supercycle": "A", "time": "9 months", "days": 270, "startDate": "1993-08-05"},
        {"supercycle": "C", "time": "2 years", "days": 730, "startDate": "2011-02-04"},
    ]
    page.route(
        "**/supercycle_completion_time.json", lambda route: route.fulfill(json=encode_rows(data))
    )
    page.goto(site_url + "#/supercycle_completion_time")
    page.wait_for_selector(".ag-row")

    assert sorted_column(page, "time") == ["9 months", "2 years", "10 years"]
    assert sorted_column(page, "startDate") == ["1993-08-05", "2003-04-01", "2011-02-04"]


def test_long_card_lists_wrap_and_leave_other_columns_visible(page, site_url):
    names = [f"Card With a Fairly Long Name {i}" for i in range(10)]
    row = {
        "supercycle": "Long",
        "status": "Finished",
        "cards": ", ".join(names),
        "cardObjects": [{"name": name} for name in names],
        "time": "10 years, 11 months, 30 days",
        "days": 4016,
        "startDate": "2003-04-01",
        "endDate": "2014-03-31",
    }
    page.route(
        "**/supercycle_completion_time.json", lambda route: route.fulfill(json=encode_rows([row]))
    )
    page.goto(site_url + "#/supercycle_completion_time")
    page.wait_for_selector(".ag-row")

    # Columns past the right edge aren't rendered, or stick out of the grid.
    page.wait_for_function(
        """() => {
            const header = document.querySelector('.ag-header-cell[col-id="endDate"]');
            const grid = document.querySelector('#myGrid').getBoundingClientRect();
            return header && header.getBoundingClientRect().right <= grid.right;
        }""",
        timeout=5000,
    )


def test_sets_show_their_name_and_code(page, site_url):
    page.goto(site_url + "#/first_card_by_power_toughness")
    page.wait_for_selector(".ag-row")

    sets = page.locator('.ag-row [col-id="set"]').all_text_contents()
    assert "Limited Edition Alpha (LEA)" in sets


def test_explains_when_the_grid_library_is_blocked(browser, site_url):
    context = browser.new_context()
    context.route(re.compile(r"cdn\.jsdelivr\.net|unpkg\.com"), lambda route: route.abort())
    page = context.new_page()
    page.goto(site_url + "#/count_cards_by_name")
    page.wait_for_selector("#app-error:not([hidden])")

    assert "AG Grid" in page.text_content("#app-error")
    page.click(".home-link")
    page.wait_for_selector("#report-list li")
    assert page.is_hidden("#app-error")
    context.close()


def test_shortened_links_are_restored(page, site_url):
    image_id = "62a983b4-ac73-4949-9317-05a75a8ce164"
    image = f"https://cards.scryfall.io/normal/back/6/2/{image_id}.jpg"
    foreign = "https://scryfall.com/card/psal/C60/es/bosque?utm_source=api"
    data = [
        {
            "name": "Rabaroo Troop",
            "count": 2,
            "scryfall_uri": "https://scryfall.com/card/tla/32/rabaroo-troop?utm_source=api",
            "image_uri": f"{image}?1783904995",
        },
        {"name": "Forest", "count": 1, "scryfall_uri": foreign, "image_uri": ""},
    ]
    page.route("**/count_cards_by_name.json", lambda route: route.fulfill(json=encode_rows(data)))
    page.route("https://cards.scryfall.io/**", lambda route: route.fulfill(body=""))
    with page.expect_request(image, timeout=5000):
        page.goto(site_url + "#/count_cards_by_name")
    page.wait_for_selector(".ag-row")

    links = page.locator(".ag-row a.card-link")
    assert [link.get_attribute("href") for link in links.all()] == [
        "https://scryfall.com/card/tla/32?utm_source=api",
        foreign,
    ]


def visible_values(page, field):
    return page.evaluate(
        """field => [...document.querySelectorAll('.ag-center-cols-container .ag-row')]
            .sort((a, b) => a.getAttribute('row-index') - b.getAttribute('row-index'))
            .map(row => row.querySelector(`[col-id="${field}"]`).textContent)""",
        field,
    )


def test_sorting_is_kept_in_the_url(page, site_url):
    page.goto(site_url + "#/first_card_by_creature_type")
    page.wait_for_selector(".ag-row")
    expected = sorted_column(page, "creatureType")
    assert expected == sorted(expected)

    # The grid announces a sort shortly after showing it.
    page.wait_for_url("**?sort=creatureType%3Aasc")
    page.reload()
    page.wait_for_selector('.ag-header-cell[col-id="creatureType"][aria-sort="ascending"]')
    assert visible_values(page, "creatureType") == expected


def test_sorting_while_leaving_a_report_keeps_the_new_page(page, site_url):
    page.goto(site_url + "#/first_card_by_creature_type")
    page.wait_for_selector(".ag-row")
    page.evaluate(
        """() => {
            document.querySelector('[col-id="creatureType"] .ag-header-cell-label').click();
            location.hash = '#/';
        }"""
    )
    page.wait_for_selector("#report-list li")
    page.wait_for_timeout(200)

    assert page.url.endswith("#/")


def test_filters_in_a_shared_link_are_applied(page, site_url):
    filters = {
        "name": {"filterType": "text", "type": "contains", "filter": "elves"},
        "releaseDate": {
            "filterType": "date",
            "type": "lessThan",
            "dateFrom": "1994-01-01 00:00:00",
            "dateTo": None,
        },
    }
    query = urlencode({"filters": json.dumps(filters)})
    page.goto(f"{site_url}#/first_card_by_creature_type?{query}")
    page.wait_for_selector(".ag-row")
    wait_for_row_count(page, 2)

    assert set(visible_values(page, "name")) == {"Llanowar Elves"}
    assert "filters=" in page.url


@pytest.mark.parametrize("query", ["filters=%7Bbroken", "filters=null&sort=nope:asc", "sort=x"])
def test_damaged_view_links_still_open_the_report(page, site_url, query):
    page.goto(f"{site_url}#/first_card_by_creature_type?{query}")
    page.wait_for_selector(".ag-row")

    page.wait_for_url(re.compile(r"#/first_card_by_creature_type(\?sort=none)?$"))


def test_clearing_a_default_sort_is_kept_in_the_url(page, site_url):
    page.goto(site_url + "#/creature_type_count?sort=none")
    page.wait_for_selector(".ag-row")

    assert page.locator('.ag-header-cell[aria-sort="ascending"]').count() == 0
    assert page.url.endswith("?sort=none")


def test_csv_download_has_the_filtered_rows(page, site_url):
    filters = {"name": {"filterType": "text", "type": "contains", "filter": "dryad"}}
    query = urlencode({"filters": json.dumps(filters)})
    page.goto(f"{site_url}#/first_card_by_creature_type?{query}")
    page.wait_for_selector("#download-csv:enabled")

    with page.expect_download() as download:
        page.click("#download-csv")

    assert download.value.suggested_filename == "first_card_by_creature_type.csv"
    header, *lines = Path(download.value.path()).read_text(encoding="utf-8-sig").splitlines()
    assert header == '"Creature Type","First Card","Set","Release Date"'
    assert lines
    assert all("Dryad Arbor" in line for line in lines)


@pytest.mark.parametrize("report", ["count_cards_by_set_name", "count_card_illustrations_by_set"])
def test_card_name_comes_before_set(page, site_url, report):
    # Set names are long enough to push the card name off a phone screen.
    page.goto(f"{site_url}#/{report}")
    page.wait_for_selector(".ag-row")

    assert page.locator('.ag-header-cell[col-id="name"]').get_attribute("aria-colindex") == "1"
