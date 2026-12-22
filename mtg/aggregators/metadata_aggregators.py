"""Aggregators that analyze card metadata like promos, foils, and illustrations."""

from collections import defaultdict
from typing import Any

from mtg.card import Card
from mtg.constants import (
    FOIL_PROMO_SUFFIX,
    IRREGULAR_FOIL_PROMO_TYPES,
    MODERN_FOIL_CUTOFF_DATE,
    MULTIWORD_FOIL_PROMO_TYPES,
    SPECIAL_FOIL_SETS,
)

from .base import Aggregator


class CountCardIllustrationsBySetAggregator(Aggregator):
    """Count unique illustrations for each card in each set."""

    name = "count_card_illustrations_by_set"
    display_name = "Illustrations by Set and Name"
    description = "Which cards have the most different illustrations within one set?"
    column_defs = [
        {"field": "set", "headerName": "Set", "width": 200},
        {
            "field": "name",
            "headerName": "Name",
            "width": 200,
            "cellRenderer": "cardLinkRenderer",
        },
        {
            "field": "count",
            "headerName": "Count",
            "width": 100,
            "type": "numericColumn",
            "sort": "desc",
        },
    ]

    def __init__(self, context=None):
        super().__init__(context)
        self.data: dict[tuple[str, str], set[str]] = defaultdict(set)
        self.cards: dict[tuple[str, str], dict[str, Any]] = {}

    def process_card(self, card: Card) -> None:
        set_ = card.set
        name = card.name
        illustration_id = card.illustration_key
        # Skip cards that lack a set or name to avoid aggregating them under empty keys.
        if not set_ or not name:
            return
        key = (set_, name)
        if illustration_id is not None:
            self.data[key].add(illustration_id)
        if key not in self.cards:
            self.cards[key] = card.link()

    def get_sorted_data(self) -> list[dict[str, Any]]:
        return [
            {
                "set": set_,
                "name": name,
                "count": len(illustrations),
                **self.cards.get((set_, name), {}),
            }
            for (set_, name), illustrations in self.data.items()
        ]


class MostPrintingsSameArtAggregator(Aggregator):
    """Find cards with the most printings that all use the same illustration."""

    name = "most_printings_same_art"
    display_name = "Most Printings with Same Art"
    description = "Which cards have been reprinted most without ever getting new art?"
    explanation = (
        "Cards with the most printings that all share the exact same illustration."
        " Cards with any alternate art across printings, or only one printing, are excluded."
    )
    column_defs = [
        {
            "field": "name",
            "headerName": "Name",
            "width": 250,
            "cellRenderer": "cardLinkRenderer",
        },
        {
            "field": "printings",
            "headerName": "Printings",
            "width": 110,
            "type": "numericColumn",
            "sort": "desc",
        },
    ]

    def __init__(self, context=None):
        super().__init__(context)
        self.printings: dict[str, int] = defaultdict(int)
        self.illustrations: dict[str, set[str]] = defaultdict(set)
        self.cards: dict[str, dict[str, Any]] = {}

    def process_card(self, card: Card) -> None:
        name = card.name
        illustration_id = card.illustration_key
        if not name:
            return
        self.printings[name] += 1
        if illustration_id is not None:
            self.illustrations[name].add(illustration_id)
        if name not in self.cards:
            self.cards[name] = card.link()

    def get_sorted_data(self) -> list[dict[str, Any]]:
        return sorted(
            [
                {
                    "name": name,
                    "printings": count,
                    **self.cards.get(name, {}),
                }
                for name, count in self.printings.items()
                if count > 1 and len(self.illustrations.get(name, set())) == 1
            ],
            key=lambda x: x["printings"],
            reverse=True,
        )


class MostUniqueIllustrationsAggregator(Aggregator):
    """Find cards with the most unique illustrations across all printings."""

    name = "most_unique_illustrations"
    display_name = "Most Unique Illustrations"
    description = "Which cards have the most different illustrations?"
    explanation = (
        "Cards with the most unique illustrations across all their printings, ranked by"
        " distinct illustration count."
    )
    column_defs = [
        {
            "field": "name",
            "headerName": "Name",
            "width": 250,
            "cellRenderer": "cardLinkRenderer",
        },
        {
            "field": "illustrations",
            "headerName": "Unique Illustrations",
            "width": 160,
            "type": "numericColumn",
            "sort": "desc",
        },
    ]

    def __init__(self, context=None):
        super().__init__(context)
        self.illustrations: dict[str, set[str]] = defaultdict(set)
        self.cards: dict[str, dict[str, Any]] = {}

    def process_card(self, card: Card) -> None:
        name = card.name
        illustration_id = card.illustration_key
        if not name or illustration_id is None:
            return
        self.illustrations[name].add(illustration_id)
        if name not in self.cards:
            self.cards[name] = card.link()

    def get_sorted_data(self) -> list[dict[str, Any]]:
        return sorted(
            [
                {
                    "name": name,
                    "illustrations": len(ids),
                    **self.cards.get(name, {}),
                }
                for name, ids in self.illustrations.items()
                if len(ids) > 1
            ],
            key=lambda x: x["illustrations"],
            reverse=True,
        )


class PromoTypesAggregator(Aggregator):
    """Aggregate promo types by card name."""

    name = "promo_types_by_name"
    display_name = "Promo Types by Card Name"
    description = "Which cards have appeared as the most kinds of promos?"
    column_defs = [
        {
            "field": "name",
            "headerName": "Name",
            "width": 160,
            "cellRenderer": "cardLinkRenderer",
        },
        {"field": "promoTypes", "headerName": "Promo Types", "width": 320},
        {
            "field": "numPromoTypes",
            "headerName": "Promo Type Count",
            "type": "numericColumn",
            "sort": "desc",
        },
    ]

    def __init__(self, context=None):
        super().__init__(context)
        self.data: dict[str, set[str]] = defaultdict(set)
        self.cards: dict[str, dict[str, Any]] = {}

    def process_card(self, card: Card) -> None:
        name = card.name
        # Skip cards without a name
        if not name:
            return
        promo_types = card.promo_types
        if promo_types:
            self.data[name].update(promo_types)
            if name not in self.cards:
                self.cards[name] = card.link()

    def get_sorted_data(self) -> list[dict[str, Any]]:
        return [
            {
                "name": name,
                "promoTypes": ", ".join(sorted(promo_types)),
                "numPromoTypes": len(promo_types),
                **self.cards.get(name, {}),
            }
            for name, promo_types in self.data.items()
        ]


def foil_label(promo_type: str) -> str | None:
    """Readable name of a foil promo type ("surgefoil" -> "Surge Foil"), or None for others."""
    known = IRREGULAR_FOIL_PROMO_TYPES | MULTIWORD_FOIL_PROMO_TYPES
    if promo_type in known:
        return known[promo_type]
    if promo_type.endswith(FOIL_PROMO_SUFFIX):
        return f"{promo_type.removesuffix(FOIL_PROMO_SUFFIX).capitalize()} Foil".strip()
    return None


class FoilTypesAggregator(Aggregator):
    """Aggregate foil types by card name."""

    name = "foil_types_by_name"
    display_name = "Foil Types by Card Name"
    description = "Which cards come in the most kinds of foil?"
    explanation = (
        "Lists every foil treatment each card name has had. Premodern Foil is a regular foil"
        " from before 8th Edition (July 2003), and Modern Foil is a regular foil since then."
    )
    column_defs = [
        {
            "field": "name",
            "headerName": "Name",
            "width": 200,
            "cellRenderer": "cardLinkRenderer",
        },
        {"field": "foilTypes", "headerName": "Foil Types", "width": 400},
        {
            "field": "numFoilTypes",
            "headerName": "Foil Type Count",
            "type": "numericColumn",
            "sort": "desc",
        },
    ]

    def __init__(self, context=None):
        super().__init__(context)
        self.data: dict[str, set[str]] = defaultdict(set)
        self.cards: dict[str, dict[str, Any]] = {}

    def process_card(self, card: Card) -> None:
        name = card.name
        # Skip cards without a name
        if not name:
            return
        set_ = card.set

        if name not in self.cards:
            self.cards[name] = card.link()

        # Handle special foil sets
        if set_ in SPECIAL_FOIL_SETS:
            self.data[name].add(SPECIAL_FOIL_SETS[set_])
            return

        # Filter promo types for actual foil types
        foil_labels = {
            label for promo_type in card.promo_types if (label := foil_label(promo_type))
        }
        if foil_labels:
            self.data[name].update(foil_labels)

        # From the Vault have their own foil type
        if card.set_type == "from_the_vault":
            self.data[name].add("From the Vault")

        # TODO: handle SDCC planeswalkers

        # Calculate which era of traditional foil applies
        if "foil" in card.finishes:
            if card.released_date and card.released_date < MODERN_FOIL_CUTOFF_DATE:
                self.data[name].add("Premodern Foil")
            else:
                self.data[name].add("Modern Foil")

        # Check for etched finish
        if "etched" in card.finishes:
            self.data[name].add("Etched")

    def get_sorted_data(self) -> list[dict[str, Any]]:
        return [
            {
                "name": name,
                "foilTypes": ", ".join(sorted(foil_types)),
                "numFoilTypes": len(foil_types),
                **self.cards.get(name, {}),
            }
            for name, foil_types in self.data.items()
        ]
