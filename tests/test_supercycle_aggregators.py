"""Tests for the supercycle aggregator."""

from pathlib import Path

from mtg.aggregators import AggregatorContext
from mtg.aggregators.supercycle_aggregators import SupercycleTimeAggregator
from tests.helpers import feed

SUPERCYCLES_FILE = Path(__file__).parent.parent / "data" / "manual" / "supercycles.yaml"


def make_card(name, released_at):
    return {"name": name, "set": "tst", "released_at": released_at}


def test_delver_evolution_matches_double_faced_cards():
    aggregator = SupercycleTimeAggregator(AggregatorContext(supercycles_file=SUPERCYCLES_FILE))
    feed(
        aggregator,
        make_card("Delver of Secrets // Insectile Aberration", "2011-09-30"),
        make_card("Aberrant Researcher // Perfected Form", "2016-04-08"),
        make_card("Docent of Perfection // Final Iteration", "2016-07-22"),
    )
    (row,) = aggregator.get_sorted_data()
    assert row["supercycle"] == "Delver Evolution"
    assert row["startDate"] == "September 30, 2011"
    assert row["endDate"] == "July 22, 2016"


def test_warns_when_no_card_matches(tmp_path):
    supercycles = tmp_path / "supercycles.yaml"
    supercycles.write_text(
        "supercycles:\n  - name: Lost Cycle\n    finished: true\n    cards: [Nonexistent Card]\n"
    )
    aggregator = SupercycleTimeAggregator(AggregatorContext(supercycles_file=supercycles))
    assert aggregator.get_sorted_data() == []
    assert any("Lost Cycle" in warning for warning in aggregator.warnings)
