"""Tests for creature type extraction and the creature type aggregators."""

import pytest

from mtg.aggregators.creature_type_aggregators import (
    CreatureTypeCombinationCountAggregator,
    CreatureTypeCountAggregator,
    FirstCreatureTypeByColorAggregator,
    RulesOnlyCreatureTypesAggregator,
    TokenOnlyCreatureTypesAggregator,
)
from mtg.card_utils import extract_creature_subtypes
from tests.helpers import feed, type_context


def make_card(**overrides):
    base = {
        "name": "Test Card",
        "type_line": "Creature — Elf",
        "set_type": "expansion",
        "layout": "normal",
        "border_color": "black",
        "set": "tst",
        "collector_number": "1",
        "released_at": "2020-01-01",
    }
    base.update(overrides)
    return base


class TestExtractCreatureSubtypes:
    @pytest.mark.parametrize(
        ("type_line", "expected"),
        [
            ("Creature — Human Wizard", {"Human", "Wizard"}),
            ("Creature — Time Lord Human", {"Time Lord", "Human"}),
            ("Artifact Creature — Equipment Lizard", {"Lizard"}),
            ("Artifact Creature — Vehicle Construct", {"Construct"}),
            ("Kindred Instant — Elf", {"Elf"}),
            ("Tribal Artifact — Warrior Equipment", {"Warrior"}),
            ("Kindred Enchantment — Faerie Aura", {"Faerie"}),
            ("Land Creature — Forest Dryad", {"Dryad"}),
            ("Enchantment — Aura", set()),
            ("Instant", set()),
            ("Creature — Human // Creature — Human Insect", {"Human", "Insect"}),
        ],
    )
    def test_extracts_only_creature_types(self, type_line, expected):
        assert extract_creature_subtypes(type_line) == expected


class TestCreatureTypeCount:
    def test_kindred_cards_are_counted(self):
        aggregator = CreatureTypeCountAggregator()
        feed(aggregator, make_card(type_line="Kindred Instant — Elf"))
        assert aggregator.counts == {"Elf": 1}

    def test_equipment_is_not_a_creature_type(self):
        aggregator = CreatureTypeCountAggregator()
        feed(aggregator, make_card(type_line="Artifact Creature — Equipment Lizard"))
        assert aggregator.counts == {"Lizard": 1}

    @pytest.mark.parametrize(
        "aggregator_class", [CreatureTypeCountAggregator, CreatureTypeCombinationCountAggregator]
    )
    def test_reprints_count_once(self, aggregator_class):
        aggregator = aggregator_class()
        feed(
            aggregator,
            make_card(name="A", set="one"),
            make_card(name="A", set="two"),
            make_card(name="B"),
        )
        assert [row["count"] for row in aggregator.get_sorted_data()] == [2]

    def test_rarest_types_come_first_by_distinct_cards(self):
        aggregator = CreatureTypeCountAggregator()
        feed(
            aggregator,
            make_card(name="A"),
            make_card(name="B"),
            *(make_card(name="C", set=s, type_line="Creature — Atog") for s in "xyz"),
        )
        rows = [(row["creatureType"], row["count"]) for row in aggregator.get_sorted_data()]
        assert rows == [("Atog", 1), ("Elf", 2)]


class TestFirstCreatureTypeByColor:
    @staticmethod
    def rows(*cards):
        aggregator = FirstCreatureTypeByColorAggregator()
        feed(aggregator, *cards)
        return {
            (row["creatureType"], row["color"]): row["image_uri"]
            for row in aggregator.get_sorted_data()
        }

    def test_double_faced_card_uses_each_faces_colors(self):
        # Scryfall puts colors only on the faces of transform and modal cards.
        card = make_card(
            name="Plargg, Dean of Chaos // Augusta, Dean of Order",
            type_line="Legendary Creature — Orc Shaman // Legendary Creature — Human Cleric",
            layout="modal_dfc",
            card_faces=[
                {
                    "type_line": "Legendary Creature — Orc Shaman",
                    "colors": ["R"],
                    "image_uris": {"normal": "front.jpg"},
                },
                {
                    "type_line": "Legendary Creature — Human Cleric",
                    "colors": ["W"],
                    "image_uris": {"normal": "back.jpg"},
                },
            ],
        )
        assert self.rows(card) == {
            ("Orc", "Red"): "front.jpg",
            ("Shaman", "Red"): "front.jpg",
            ("Human", "White"): "back.jpg",
            ("Cleric", "White"): "back.jpg",
        }

    def test_colorless_face_stays_colorless(self):
        card = make_card(
            layout="transform",
            card_faces=[{"type_line": "Artifact Creature — Golem", "colors": []}],
        )
        assert set(self.rows(card)) == {("Golem", "Colorless")}

    def test_faces_without_colors_use_the_cards(self):
        card = make_card(
            layout="adventure",
            colors=["R"],
            card_faces=[
                {"type_line": "Creature — Giant"},
                {"type_line": "Instant — Adventure"},
            ],
        )
        assert set(self.rows(card)) == {("Giant", "Red")}


class TestTokenOnlyCreatureTypes:
    def test_type_on_kindred_card_is_not_token_only(self):
        aggregator = TokenOnlyCreatureTypesAggregator()
        feed(aggregator, make_card(type_line="Token Creature — Faerie", layout="token"))
        feed(aggregator, make_card(type_line="Kindred Sorcery — Faerie"))
        assert aggregator.get_sorted_data() == []

    def test_only_types_in_the_rules(self):
        aggregator = TokenOnlyCreatureTypesAggregator(type_context(["Germ"]))
        feed(aggregator, make_card(type_line="Token Creature — Germ Gnome", layout="token"))
        assert [row["creatureType"] for row in aggregator.get_sorted_data()] == ["Germ"]

    def test_digital_cards_and_tokens_are_ignored(self):
        aggregator = TokenOnlyCreatureTypesAggregator()
        feed(
            aggregator,
            make_card(type_line="Token Creature — Germ", layout="token"),
            make_card(type_line="Creature — Germ", digital=True),
            make_card(type_line="Token Creature — Servo", layout="token", digital=True),
        )
        assert [row["creatureType"] for row in aggregator.get_sorted_data()] == ["Germ"]

    def test_double_faced_token_counts_as_token(self):
        aggregator = TokenOnlyCreatureTypesAggregator()
        feed(
            aggregator,
            make_card(
                type_line="Token Creature — Human // Token Creature — Zombie",
                layout="double_faced_token",
            ),
        )
        rows = aggregator.get_sorted_data()
        assert [row["creatureType"] for row in rows] == ["Human", "Zombie"]


class TestRulesOnlyCreatureTypes:
    @pytest.fixture
    def aggregator(self):
        return RulesOnlyCreatureTypesAggregator(type_context(["Camarid", "Elf", "Time Lord"]))

    def test_matches_whole_words_only(self, aggregator):
        feed(aggregator, make_card(type_line="Instant", oracle_text="It deals damage to itself."))
        assert "Elf" not in aggregator.first_text_mention

    def test_matches_plurals_and_multiword_types(self, aggregator):
        card = make_card(
            name="Mention",
            type_line="Sorcery",
            oracle_text="Create two 1/1 Camarids and a Time Lord.",
        )
        feed(aggregator, card)
        assert set(aggregator.first_text_mention) == {"Camarid", "Time Lord"}

    def test_reports_types_never_on_a_card(self, aggregator):
        feed(aggregator, make_card(type_line="Creature — Elf"))
        assert [row["creatureType"] for row in aggregator.get_sorted_data()] == [
            "Camarid",
            "Time Lord",
        ]
