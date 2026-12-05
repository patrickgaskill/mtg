"""Aggregators for planeswalker subtypes."""

from collections import defaultdict
from collections.abc import Hashable, Iterable
from typing import Any

from mtg.card import Card, Face

from .base import FirstCardByKeyAggregator, card_columns
from .reprint_aggregators import functional_signature

# Alchemy rebalanced versions of paper cards (e.g. "A-Kaito Shizuki").
REBALANCED_PROMO_TYPE = "rebalanced"


def planeswalker_subtypes(face: Face) -> list[str]:
    """Subtypes of a planeswalker face; every planeswalker type is one word (CR 205.3j)."""
    if "Planeswalker" not in face.types or "—" not in face.type_line:
        return []
    return face.type_line.split("—", 1)[1].split()


class PlaneswalkerTypeCountAggregator(FirstCardByKeyAggregator):
    """Count mechanically different planeswalker cards for each planeswalker subtype."""

    name = "planeswalker_type_count"
    display_name = "Planeswalkers by Subtype"
    description = "Count of mechanically different planeswalker cards per planeswalker subtype"
    explanation = (
        "Counts the mechanically different planeswalker cards for each planeswalker subtype"
        " (Jace, Chandra, ...). Reprints and functional reprints (same mana cost, rules text,"
        " loyalty, and colors) count once, so Jace Beleren counts once no matter how often"
        " it was printed. Double-faced cards count for the subtype of their planeswalker"
        " face (e.g. Jace, Vryn's Prodigy counts for Jace). Alchemy rebalanced cards are"
        " excluded."
    )
    traditional_only = True
    column_defs = [
        {"field": "planeswalkerType", "headerName": "Planeswalker Type", "width": 160},
        {"field": "count", "headerName": "Count", "width": 100, "type": "numericColumn"},
        *card_columns(),
    ]

    def __init__(self, context=None):
        super().__init__(context)
        self.signatures: dict[Hashable, set[tuple]] = defaultdict(set)

    def keys(self, card: Card) -> Iterable[tuple[Any, Face | None]]:
        if REBALANCED_PROMO_TYPE in card.promo_types:
            return
        seen = set()
        for face in card.faces:
            for subtype in planeswalker_subtypes(face):
                if subtype not in seen:
                    seen.add(subtype)
                    yield subtype, face

    def key_fields(self, key: str) -> dict[str, Any]:
        return {"planeswalkerType": key}

    def process_card(self, card: Card) -> None:
        keys = list(self.keys(card))
        if not keys:
            return
        signature = functional_signature(card)
        for key, _face in keys:
            self.signatures[key].add(signature)
        super().process_card(card)

    def sorted_items(self):
        return sorted(self.best.items(), key=lambda item: (-len(self.signatures[item[0]]), item[0]))

    def extra_fields(self, key, _card, _face, /):
        return {"count": len(self.signatures[key])}
