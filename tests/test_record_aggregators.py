"""Tests for the CardRecordsAggregator."""

import pytest

from mtg.aggregators.record_aggregators import (
    CardRecordsAggregator,
    letters,
    longest_palindrome,
    mana_value,
)
from tests.helpers import feed


def make_card(name, **overrides):
    return {
        "name": name,
        "set": "tst",
        "set_type": "expansion",
        "layout": "normal",
        "border_color": "black",
        "collector_number": "1",
        "released_at": "2010-01-01",
        "rarity": "common",
        "type_line": "Artifact",
        "scryfall_uri": f"https://scryfall.com/{name}",
        "image_uris": {"normal": f"https://example.com/{name}.jpg"},
        **overrides,
    }


def rows(*cards):
    aggregator = CardRecordsAggregator()
    feed(aggregator, *cards)
    return {row["record"]: row for row in aggregator.get_sorted_data()}, aggregator.warnings


@pytest.mark.parametrize(
    ("cost", "expected"),
    [("", 0), ("{0}", 0), ("{12}{U}{U}", 14), ("{X}{X}{R}", 1), ("{2/W}{W/U}{G/P}", 4)],
)
def test_mana_value(cost, expected):
    assert mana_value(cost) == expected


def test_letters_drops_accents_and_punctuation():
    assert letters("Æther Vial, Séance!") == "aethervialseance"


def test_longest_palindrome():
    assert longest_palindrome("gildedlight") == "gildedlig"
    assert longest_palindrome("") == ""


def test_highest_score_wins_and_names_the_runner_up():
    found, _ = rows(
        make_card("Big", type_line="Instant", mana_cost="{9}{U}"),
        make_card("Medium", type_line="Instant", mana_cost="{4}{U}"),
        make_card("Also Medium", type_line="Instant", mana_cost="{5}", collector_number="2"),
        make_card("Huge Sorcery", type_line="Sorcery", mana_cost="{20}"),
    )
    row = found["Highest mana value of an instant"]
    assert row["cards"] == "Big"
    assert row["result"] == "10 mana"
    assert row["runnerUp"] == "Medium, 5 mana (tied with 1 more)"


def test_tied_cards_share_a_row():
    found, _ = rows(
        make_card("One", type_line="Instant", mana_cost="{5}"),
        make_card("Two", type_line="Instant", mana_cost="{5}", collector_number="2"),
    )
    row = found["Highest mana value of an instant"]
    assert [card["name"] for card in row["cardObjects"]] == ["One", "Two"]
    assert row["runnerUp"] == ""


def test_reprints_link_the_first_printing_and_are_not_runners_up():
    late = make_card("Bolt", type_line="Instant", mana_cost="{R}", scryfall_uri="late")
    early = {**late, "released_at": "1993-08-05", "scryfall_uri": "early"}
    found, _ = rows(late, early)
    row = found["Highest mana value of an instant"]
    assert row["cardObjects"][0]["scryfall_uri"] == "early"
    assert row["runnerUp"] == ""


def test_faces_are_scored_separately():
    face = {"type_line": "Instant", "power": "", "toughness": ""}
    split = make_card(
        "Left // Right",
        layout="split",
        type_line="Instant // Instant",
        card_faces=[
            {**face, "name": "Left", "mana_cost": "{3}"},
            {**face, "name": "Right", "mana_cost": "{4}"},
        ],
    )
    found, _ = rows(split)
    assert found["Highest mana value of an instant"]["result"] == "4 mana"


def test_only_cards_need_exactly_one_match():
    quote = {"flavor_text": '"Call me Ishmael."\n—Herman Melville, *Moby Dick*'}
    found, warnings = rows(make_card("Whale", **quote))
    assert found["Only card that quotes Herman Melville"]["cards"] == "Whale"
    assert warnings == []

    found, warnings = rows(make_card("Whale", **quote), make_card("Ship", **quote))
    assert "Only card that quotes Herman Melville" not in found
    assert "Whale, Ship" in warnings[0]


def test_reversed_and_hidden_names():
    found, _ = rows(make_card("Tinker"), make_card("Reknit"), make_card("Tinkerbox"))
    row = found["Card names that are each other spelled backwards"]
    assert row["cards"] == "Reknit, Tinker"
    hidden = found["Artifact name hiding the most other card names"]
    assert (hidden["cards"], hidden["result"]) == ("Tinkerbox", "1 name: Tinker")


def test_land_with_one_picture_drops_out_when_repainted():
    record = "Land in the most sets with only one picture"
    spire = make_card("Spire", type_line="Land", illustration_id="a")
    reprint = {**spire, "set": "two"}
    assert rows(spire, reprint)[0][record]["result"] == "2 sets"
    assert record not in rows(spire, reprint, {**reprint, "illustration_id": "b"})[0]


def test_wait_between_one_artists_pictures():
    record = "Longest wait before an artist painted the same common again"
    first = make_card("Search", artist="A. Painter", illustration_id="a", released_at="1999-02-15")
    again = {**first, "illustration_id": "b", "released_at": "2023-02-15"}
    other = {**again, "artist": "B. Painter", "released_at": "2024-02-15"}
    found, _ = rows(first, again, other)
    assert found[record]["result"] == "24 years, by A. Painter"
