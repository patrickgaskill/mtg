"""Tests for the first-card and illustration aggregators."""

from mtg.aggregators.first_card_aggregators import FirstCardByPowerToughnessAggregator
from mtg.aggregators.metadata_aggregators import (
    CountCardIllustrationsBySetAggregator,
    FoilTypesAggregator,
    MostPrintingsSameArtAggregator,
    MostUniqueIllustrationsAggregator,
)
from tests.helpers import feed


def dfc_printing(set_code, front_art, back_art):
    return {
        "name": "Delver of Secrets // Insectile Aberration",
        "set": set_code,
        "layout": "transform",
        "set_type": "expansion",
        "border_color": "black",
        "released_at": "2011-09-30",
        "collector_number": "51",
        "card_faces": [
            {"name": "Delver of Secrets", "illustration_id": front_art},
            {"name": "Insectile Aberration", "illustration_id": back_art},
        ],
    }


class TestIllustrationsOnDoubleFacedCards:
    def test_count_by_set_uses_face_art(self):
        aggregator = CountCardIllustrationsBySetAggregator()
        feed(aggregator, dfc_printing("isd", "a", "b"))
        (row,) = aggregator.get_sorted_data()
        assert row["count"] == 1

    def test_same_art_reprints_are_detected(self):
        aggregator = MostPrintingsSameArtAggregator()
        printings = [dfc_printing("isd", "a", "b"), dfc_printing("mm3", "a", "b")]
        for printing in printings:
            feed(aggregator, printing)
        (row,) = aggregator.get_sorted_data()
        assert row["printings"] == len(printings)

    def test_new_art_counts_as_unique(self):
        aggregator = MostUniqueIllustrationsAggregator()
        printings = [dfc_printing("isd", "a", "b"), dfc_printing("mh2", "c", "d")]
        for printing in printings:
            feed(aggregator, printing)
        (row,) = aggregator.get_sorted_data()
        assert row["illustrations"] == len(printings)


class TestFirstCardByPowerToughness:
    def test_reads_power_toughness_from_faces(self, sample_dfc_card):
        sample_dfc_card.update(set_type="expansion", border_color="black")
        aggregator = FirstCardByPowerToughnessAggregator()
        feed(aggregator, sample_dfc_card)
        rows = aggregator.get_sorted_data()
        assert {(row["power"], row["toughness"]) for row in rows} == {("1", "1"), ("3", "2")}

    def test_skips_tokens(self, sample_creature):
        aggregator = FirstCardByPowerToughnessAggregator()
        feed(aggregator, {**sample_creature, "layout": "token"})
        assert aggregator.get_sorted_data() == []

    def test_counts_single_faced_creatures(self, sample_creature):
        aggregator = FirstCardByPowerToughnessAggregator()
        feed(aggregator, sample_creature)
        (row,) = aggregator.get_sorted_data()
        assert (row["power"], row["toughness"], row["name"]) == ("2", "2", "Grizzly Bears")


def test_foil_types_include_new_treatments_but_not_other_promos():
    aggregator = FoilTypesAggregator()
    feed(
        aggregator,
        {
            "name": "Sol Ring",
            "set": "tst",
            "promo_types": ["boosterfun", "cosmicfoil", "singularityfoil", "textured"],
        },
    )
    (row,) = aggregator.get_sorted_data()
    assert row["foilTypes"] == "Cosmic Foil, Singularity Foil, Textured"


def test_same_art_needs_more_than_one_printing():
    aggregator = MostPrintingsSameArtAggregator()
    feed(
        aggregator,
        {"name": "Once", "set": "one", "illustration_id": "a"},
        {"name": "Twice", "set": "one", "illustration_id": "b"},
        {"name": "Twice", "set": "two", "illustration_id": "b"},
    )
    assert [row["name"] for row in aggregator.get_sorted_data()] == ["Twice"]
