"""Tests for the planeswalker subtype aggregator."""

from mtg.aggregators.planeswalker_aggregators import PlaneswalkerTypeCountAggregator
from tests.helpers import feed


def make_walker(**overrides):
    base = {
        "name": "Jace Beleren",
        "type_line": "Legendary Planeswalker — Jace",
        "set_type": "expansion",
        "layout": "normal",
        "border_color": "black",
        "set": "lrw",
        "collector_number": "71",
        "released_at": "2007-10-12",
        "mana_cost": "{1}{U}{U}",
        "oracle_text": "+2: Each player draws a card.",
        "loyalty": "3",
        "colors": ["U"],
    }
    base.update(overrides)
    return base


def rows(*cards):
    aggregator = PlaneswalkerTypeCountAggregator()
    feed(aggregator, *cards)
    return aggregator.get_sorted_data()


def test_reprints_count_once_and_first_printing_is_shown():
    result = rows(
        make_walker(set="m10", released_at="2009-07-17"),
        make_walker(),
    )
    assert len(result) == 1
    assert result[0]["planeswalkerType"] == "Jace"
    assert result[0]["count"] == 1
    assert result[0]["set"] == "lrw"


def test_mechanically_different_cards_count_separately():
    result = rows(
        make_walker(),
        make_walker(name="Jace, the Mind Sculptor", mana_cost="{2}{U}{U}"),
    )
    assert [(r["planeswalkerType"], r["count"]) for r in result] == [("Jace", 2)]


def test_double_faced_card_counts_for_planeswalker_face():
    vryn = make_walker(
        name="Jace, Vryn's Prodigy // Jace, Telepath Unbound",
        type_line="Legendary Creature — Human Wizard // Legendary Planeswalker — Jace",
        layout="transform",
        card_faces=[
            {
                "name": "Jace, Vryn's Prodigy",
                "type_line": "Legendary Creature — Human Wizard",
                "mana_cost": "{1}{U}",
                "image_uris": {"normal": "front.jpg"},
            },
            {
                "name": "Jace, Telepath Unbound",
                "type_line": "Legendary Planeswalker — Jace",
                "loyalty": "5",
                "image_uris": {"normal": "back.jpg"},
            },
        ],
    )
    result = rows(vryn)
    assert [(r["planeswalkerType"], r["count"]) for r in result] == [("Jace", 1)]
    assert result[0]["image_uri"] == "back.jpg"


def test_non_planeswalkers_and_rebalanced_cards_are_skipped():
    result = rows(
        make_walker(name="Jace's Erasure", type_line="Enchantment", loyalty=None),
        make_walker(name="A-Jace Beleren", promo_types=["rebalanced"], oracle_text="+3"),
        make_walker(name="Jace Beleren", set_type="funny", oracle_text="Silly"),
    )
    assert result == []


def test_functional_reprints_with_different_names_count_separately():
    result = rows(make_walker(), make_walker(name="Jace Beleren (Alt)"))
    assert [(r["planeswalkerType"], r["count"]) for r in result] == [("Jace", 2)]


def test_sorted_by_count_then_type():
    result = rows(
        make_walker(name="Chandra A", type_line="Legendary Planeswalker — Chandra"),
        make_walker(name="Ajani A", type_line="Legendary Planeswalker — Ajani"),
        make_walker(name="Ajani B", type_line="Legendary Planeswalker — Ajani"),
        make_walker(name="Bolas A", type_line="Legendary Planeswalker — Bolas"),
    )
    assert [r["planeswalkerType"] for r in result] == ["Ajani", "Bolas", "Chandra"]
