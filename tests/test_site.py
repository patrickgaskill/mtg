"""Tests for writing the report site."""

import json
from datetime import UTC, datetime, timedelta, timezone

from mtg.aggregators.count_aggregators import FinishesByNameAggregator
from mtg.aggregators.type_aggregators import MaximalPrintedTypesAggregator
from mtg.pipeline import Report
from mtg.site import encode_rows, write_site


def test_writes_manifest_data_and_redirects(tmp_path):
    rows = [{"name": "Opt", "count": 2}]
    reports = [
        Report(FinishesByNameAggregator(), rows),
        Report(MaximalPrintedTypesAggregator(), []),
    ]

    eastern = timezone(timedelta(hours=-5))
    write_site(
        tmp_path,
        reports,
        generated_at=datetime(2026, 1, 2, 3, 4, 5, tzinfo=eastern),
        data_date="2026-01-01",
    )

    manifest = json.loads((tmp_path / "manifest.json").read_text())
    assert manifest["generatedAt"] == "2026-01-02 08:04 UTC"
    assert manifest["dataDate"] == "2026-01-01"
    finishes, maximal = manifest["reports"]
    assert finishes["name"] == "count_finishes_by_name"
    assert finishes["dataFile"] == "count_finishes_by_name.json"
    assert finishes["rowCount"] == 1
    assert finishes["columnDefs"] == FinishesByNameAggregator().column_defs
    assert finishes["explanationHtml"].startswith("<p>")
    assert maximal["typeFilters"] == MaximalPrintedTypesAggregator.type_filters

    assert json.loads((tmp_path / "count_finishes_by_name.json").read_text()) == encode_rows(rows)

    redirect = (tmp_path / "count_finishes_by_name.html").read_text()
    assert "index.html#/count_finishes_by_name" in redirect
    assert "location.search" in redirect  # keeps old ?field:keyword=0 filter links


def test_markdown_explanations_are_rendered(tmp_path):
    class Bold(FinishesByNameAggregator):
        explanation = "A **bold** claim."

    write_site(tmp_path, [Report(Bold(), [])], generated_at=datetime(2026, 1, 1, tzinfo=UTC))

    (entry,) = json.loads((tmp_path / "manifest.json").read_text())["reports"]
    assert entry["explanationHtml"] == "<p>A <strong>bold</strong> claim.</p>"


IMAGE_ID = "62a983b4-ac73-4949-9317-05a75a8ce164"


def test_encode_rows_shortens_scryfall_links():
    encoded = encode_rows(
        [
            {
                "name": "Rabaroo Troop",
                "scryfall_uri": "https://scryfall.com/card/tla/32/rabaroo-troop?utm_source=api",
                "image_uri": f"https://cards.scryfall.io/normal/back/6/2/{IMAGE_ID}.jpg?1783904995",
            }
        ]
    )
    assert encoded == {
        "fields": ["name", "scryfall_uri", "image_uri"],
        "rows": [["Rabaroo Troop", "tla/32", f"b{IMAGE_ID}"]],
    }


def test_encode_rows_keeps_unusual_links_and_fills_missing_fields():
    foreign = "https://scryfall.com/card/psal/C60/es/bosque?utm_source=api"
    assert encode_rows([{"scryfall_uri": foreign}, {"image_uri": ""}]) == {
        "fields": ["scryfall_uri", "image_uri"],
        "rows": [[foreign, None], [None, ""]],
    }
