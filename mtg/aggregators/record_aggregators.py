"""One report of many small card records, one record per row."""

import re
import unicodedata
from collections import Counter, defaultdict
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from typing import Any

from mtg.card import Card, Face
from mtg.constants import MODERN_FOIL_CUTOFF_DATE

from .base import Aggregator
from .supercycle_aggregators import format_time_difference

# What a card scores for a record, and how to show it; None if the card doesn't qualify.
Score = tuple[int, str]
Measure = Callable[[Card, Face], Score | None]

# Shortest card name that counts as hidden inside another, so "Ow" isn't found everywhere.
MIN_HIDDEN_NAME = 4


def letters(text: str) -> str:
    """The text's letters in lowercase, without accents, spaces, or punctuation."""
    text = unicodedata.normalize("NFKD", text.lower().replace("æ", "ae"))
    return re.sub(r"[^a-z]", "", text)


def mana_value(mana_cost: str) -> int:
    """Mana value of one face's cost. Counts X as 0 and hybrid symbols at their larger half."""
    total = 0
    for symbol in re.findall(r"\{([^}]+)\}", mana_cost):
        number = re.match(r"\d+", symbol)
        if number:
            total += int(number.group())
        elif symbol not in {"X", "Y", "Z"}:
            total += 1
    return total


def longest_palindrome(word: str) -> str:
    """The longest palindrome inside a word, the first one if several tie."""
    slices = (
        word[start : start + size]
        for size in range(len(word), 0, -1)
        for start in range(len(word) - size + 1)
    )
    return next((part for part in slices if part == part[::-1]), "")


def _count(value: int, noun: str) -> Score | None:
    """A score that reads "7 symbols", or None for zero."""
    return (value, f"{value} {noun}") if value else None


def _is_common(card: Card) -> bool:
    return card.rarity == "common"


def _is_before_8th_edition(card: Card) -> bool:
    return card.released_date is not None and card.released_date < MODERN_FOIL_CUTOFF_DATE


def _power_toughness(face: Face) -> tuple[int, int] | None:
    if face.power.isdecimal() and face.toughness.isdecimal():
        return int(face.power), int(face.toughness)
    return None


def _name_matches_size(_card: Card, face: Face) -> Score | None:
    size = len(letters(face.name))
    if _power_toughness(face) == (size, size) and mana_value(face.mana_cost) == size:
        return size, f"{size} letters, {size} mana, {size}/{size}"
    return None


def _palindrome_before_8th(card: Card, face: Face) -> Score | None:
    if not _is_before_8th_edition(card):
        return None
    found = longest_palindrome(letters(face.name))
    return (len(found), f"{len(found)} letters: {found.upper()}") if found else None


def _instant_without_repeats(_card: Card, face: Face) -> Score | None:
    name = letters(face.name)
    if "Instant" not in face.types or len(set(name)) < len(name):
        return None
    return _count(len(name), "letters")


def _instant_mana_value(_card: Card, face: Face) -> Score | None:
    return _count(mana_value(face.mana_cost), "mana") if "Instant" in face.types else None


def _instant_symbols(_card: Card, face: Face) -> Score | None:
    return _count(face.mana_cost.count("{"), "symbols") if "Instant" in face.types else None


def _common_mana_value(card: Card, face: Face) -> Score | None:
    return _count(mana_value(face.mana_cost), "mana") if _is_common(card) else None


def _common_1_1_mana_value(card: Card, face: Face) -> Score | None:
    return _common_mana_value(card, face) if _power_toughness(face) == (1, 1) else None


def _uncommon_one_drop_size(card: Card, face: Face) -> Score | None:
    size = _power_toughness(face)
    if card.rarity != "uncommon" or size is None or mana_value(face.mana_cost) != 1:
        return None
    return sum(size), f"{size[0]}/{size[1]}"


def _sorcery_rules_words(_card: Card, face: Face) -> Score | None:
    if "Sorcery" not in face.types:
        return None
    return _count(len(face.oracle_text.split()), "words")


def _sorcery_flavor_letters(_card: Card, face: Face) -> Score | None:
    if "Sorcery" not in face.types:
        return None
    return _count(len(letters(face.flavor_text)), "letters")


def _repeated_flavor_word_before_8th(card: Card, face: Face) -> Score | None:
    if not _is_before_8th_edition(card):
        return None
    words = Counter(re.findall(r"[a-z]{4,}", face.flavor_text.lower()))
    if not words:
        return None
    word, count = words.most_common(1)[0]
    return count, f'"{word}" {count} times'


def _common_flavor_exclamations(card: Card, face: Face) -> Score | None:
    return _count(face.flavor_text.count("!"), "exclamation marks") if _is_common(card) else None


def _creature_flavor_questions(_card: Card, face: Face) -> Score | None:
    if "Creature" not in face.types:
        return None
    return _count(face.flavor_text.count("?"), "question marks")


def _flavor_digits(_card: Card, face: Face) -> Score | None:
    return _count(sum(char.isdecimal() for char in face.flavor_text), "digits")


def _artist_letters(_card: Card, face: Face) -> Score | None:
    count = len(letters(face.artist))
    return (count, f"{count} letters: {face.artist}") if count else None


# Records for the highest score.
MEASURES: dict[str, Measure] = {
    "Largest creature whose name length matches its cost, power, and toughness": _name_matches_size,
    "Longest palindrome inside a card name, before 8th Edition": _palindrome_before_8th,
    "Longest instant name that never repeats a letter": _instant_without_repeats,
    "Highest mana value of an instant": _instant_mana_value,
    "Most mana symbols in the cost of an instant": _instant_symbols,
    "Highest mana value of a common": _common_mana_value,
    "Highest mana value of a common 1/1": _common_1_1_mana_value,
    "Largest uncommon creature or Vehicle for one mana": _uncommon_one_drop_size,
    "Most words of rules text on a sorcery": _sorcery_rules_words,
    "Longest flavor text on a sorcery": _sorcery_flavor_letters,
    "Most digits in a flavor text": _flavor_digits,
    "Flavor text that repeats a word of four or more letters most, before 8th Edition": (
        _repeated_flavor_word_before_8th
    ),
    "Most exclamation marks in a common's flavor text": _common_flavor_exclamations,
    "Most question marks in a creature's flavor text": _creature_flavor_questions,
    "Longest artist credit": _artist_letters,
}


def _quotes(pattern: str) -> Callable[[Card, Face], bool]:
    return lambda _card, face: re.search(pattern, face.flavor_text) is not None


def _has_vowelless_flavor(_card: Card, face: Face) -> bool:
    flavor = letters(face.flavor_text)
    return len(flavor) > 1 and not set(flavor) & set("aeiouy")


def _names_its_artist(card: Card, face: Face) -> bool:
    surname = letters(face.artist.split()[-1]) if face.artist else ""
    words = {letters(word) for word in face.name.split()}
    return "Creature" in face.types and "Flying" in card.keywords and surname in words


# Records that exactly one card holds, with what to show as the result. A row disappears
# (with a warning) once a second card matches. Basic lands don't count.
ONLY_CARDS: dict[str, tuple[Callable[[Card, Face], bool], Callable[[Face], str]]] = {
    "Only flavor text without a vowel": (_has_vowelless_flavor, lambda face: face.flavor_text),
    "Only flying creature with its artist's surname in its name": (
        _names_its_artist,
        lambda face: face.artist,
    ),
    "Only nonbasic card that quotes Bob Ross": (_quotes(r"Bob Ross"), lambda _: "Bob Ross"),
    "Only card that quotes Chaucer": (_quotes(r"Chaucer"), lambda _: "The Canterbury Tales"),
    "Only card that quotes Herman Melville": (_quotes(r"Melville"), lambda _: "Moby Dick"),
    "Only card that quotes Mary Shelley": (_quotes(r"Mary Shelley"), lambda _: "Frankenstein"),
    "Only card that quotes Rudyard Kipling": (_quotes(r"Kipling"), lambda _: "The Jungle Books"),
    "Only artifact that quotes Shakespeare": (
        lambda card, face: "Artifact" in face.types and _quotes(r"Shakespeare")(card, face),
        lambda face: face.flavor_text.replace("*", "").rpartition("—")[2].partition(", ")[2],
    ),
}

# Added to the result while this card holds the record.
NOTES = {
    ("Most digits in a flavor text", "Magus of the Moon"): (
        "spells THE BLOOD MOON RISES THE BLOOD MOON GROWS"
    ),
}


@dataclass(frozen=True, slots=True)
class Entry:
    """A card's best showing for one record."""

    value: int
    result: str
    card: Card
    face: Face | None = None


def _better(new: Entry, old: Entry | None) -> bool:
    """Higher scores win; the earliest printing represents equal ones."""
    if old is None or new.value != old.value:
        return old is None or new.value > old.value
    return new.card.sort_key < old.card.sort_key


class CardRecordsAggregator(Aggregator):
    """Collect assorted records and one-of-a-kind cards, one per row."""

    name = "card_records"
    display_name = "Card Records"
    description = "Which cards hold Magic's strangest records?"
    explanation = (
        "One record per row, worked out again from every card each day. Tied cards share a row."
        " Basic lands are left out."
        "\n\nLetter counts ignore spaces, punctuation, and accents. Mana value and names are read"
        " one card face at a time. Flavor text counts include the line saying who is quoted."
        " Records that say *before 8th Edition* cover cards released before July 28, 2003, when"
        " the card frame changed."
    )
    traditional_only = True
    column_defs = [
        {
            "field": "record",
            "headerName": "Record",
            "width": 220,
            "wrapText": True,
            "autoHeight": True,
            "suppressAutoSize": True,
            "cellClass": "compact-cell",
        },
        {
            "field": "cards",
            "headerName": "Card",
            "width": 180,
            "wrapText": True,
            "autoHeight": True,
            "suppressAutoSize": True,
            "cellClass": "compact-cell",
            "cellRenderer": "cardLinkRenderer",
            "cardLinkData": "cardObjects",
        },
        {
            "field": "result",
            "headerName": "Result",
            "flex": 1,
            "minWidth": 240,
            "wrapText": True,
            "autoHeight": True,
            "suppressAutoSize": True,
            "cellClass": "compact-cell",
        },
        {
            "field": "runnerUp",
            "headerName": "Runner-up",
            "width": 280,
            "wrapText": True,
            "autoHeight": True,
            "suppressAutoSize": True,
            "cellClass": "compact-cell",
        },
    ]

    def __init__(self, context=None):
        super().__init__(context)
        self.scores: dict[str, dict[str, Entry]] = {record: {} for record in MEASURES}
        self.matches: dict[str, dict[str, Entry]] = {record: {} for record in ONLY_CARDS}
        # First printing of every face name, by its letters.
        self.names: dict[str, Entry] = {}
        self.land_sets: dict[str, set[str]] = defaultdict(set)
        self.land_art: dict[str, set[str | None]] = defaultdict(set)
        self.lands: dict[str, Card] = {}
        # First printing of each illustration, by card name and artist.
        self.common_art: dict[tuple[str, str], dict[str, Card]] = defaultdict(dict)

    def process_card(self, card: Card) -> None:
        name = card.distinct_name
        if not name or "Basic" in card.types:
            return
        for face in card.faces:
            self._process_face(name, card, face)
        self._process_history(name, card)

    def _process_face(self, name: str, card: Card, face: Face) -> None:
        for record, measure in MEASURES.items():
            score = measure(card, face)
            if score is not None:
                self._keep(self.scores[record], name, Entry(*score, card, face))
        for record, (matches, result) in ONLY_CARDS.items():
            if matches(card, face):
                self._keep(self.matches[record], name, Entry(1, result(face), card, face))
        self._keep(self.names, letters(face.name), Entry(0, face.name, card, face))

    def _process_history(self, name: str, card: Card) -> None:
        if "Land" in card.types:
            self.land_sets[name].add(card.set)
            self.land_art[name].add(card.illustration_key)
            if name not in self.lands or card.sort_key < self.lands[name].sort_key:
                self.lands[name] = card
        artist = card.faces[0].artist
        if _is_common(card) and card.illustration_key and artist and card.released_date:
            pictures = self.common_art[name, artist]
            first = pictures.get(card.illustration_key)
            if first is None or card.sort_key < first.sort_key:
                pictures[card.illustration_key] = card

    @staticmethod
    def _keep(entries: dict[str, Entry], key: str, entry: Entry) -> None:
        if _better(entry, entries.get(key)):
            entries[key] = entry

    def _hidden_names(self) -> dict[str, Entry]:
        """Artifacts by how many other card names their own name contains."""
        found = {}
        for name, entry in self.names.items():
            if entry.face is None or "Artifact" not in entry.face.types:
                continue
            inside = {
                name[start:end]
                for start in range(len(name))
                for end in range(start + MIN_HIDDEN_NAME, len(name) + 1)
                if end - start < len(name) and name[start:end] in self.names
            }
            if inside:
                hidden = ", ".join(sorted(self.names[other].result for other in inside))
                result = f"{len(inside)} name{'s' if len(inside) != 1 else ''}: {hidden}"
                found[entry.card.distinct_name] = Entry(len(inside), result, entry.card, entry.face)
        return found

    def _unchanged_lands(self) -> dict[str, Entry]:
        """Lands that have only ever had one illustration, by number of sets."""
        return {
            name: Entry(len(sets), f"{len(sets)} sets", self.lands[name])
            for name, sets in self.land_sets.items()
            if len(self.land_art[name]) == 1 and None not in self.land_art[name] and len(sets) > 1
        }

    def _repainted_commons(self) -> dict[str, Entry]:
        """Commons by the wait between one artist's first and latest pictures of them."""
        found: dict[str, Entry] = {}
        for (name, artist), pictures in self.common_art.items():
            printings = sorted(pictures.values(), key=lambda card: card.sort_key)
            start, end = (card.released_date or date.max for card in (printings[0], printings[-1]))
            if start < end:
                result = f"{format_time_difference(start, end)}, by {artist}"
                self._keep(found, name, Entry((end - start).days, result, printings[-1]))
        return found

    def _reversed_names(self) -> dict[str, Any] | None:
        """Every pair of cards whose names are each other spelled backwards."""
        pairs = sorted(
            (name, name[::-1])
            for name in self.names
            if name < name[::-1] and name[::-1] in self.names
        )
        if not pairs:
            return None
        entries = [self.names[name] for pair in pairs for name in pair]
        shown = "; ".join(" and ".join(name.upper() for name in pair) for pair in pairs)
        return self._row("Card names that are each other spelled backwards", entries, shown)

    @staticmethod
    def _row(record: str, holders: list[Entry], result: str, runner_up: str = "") -> dict[str, Any]:
        cards = [{"name": e.card.distinct_name, **e.card.link(e.face)} for e in holders]
        return {
            "record": record,
            "cards": ", ".join(card["name"] for card in cards),
            "cardObjects": cards,
            "result": result,
            "runnerUp": runner_up,
        }

    def _ranked_row(self, record: str, entries: dict[str, Entry]) -> dict[str, Any] | None:
        """Row for the top score, naming the runner-up (or how many cards share second)."""
        if not entries:
            return None
        ranked = sorted(entries.values(), key=lambda e: (-e.value, e.card.sort_key))
        holders = [entry for entry in ranked if entry.value == ranked[0].value]
        rest = ranked[len(holders) :]
        runner_up = ""
        if rest:
            others = sum(entry.value == rest[0].value for entry in rest) - 1
            runner_up = f"{rest[0].card.distinct_name}, {rest[0].result}"
            if others:
                runner_up += f" (tied with {others} more)"
        # Tied cards can reach the same score differently, such as with other palindromes.
        result = "; ".join(dict.fromkeys(entry.result for entry in holders))
        note = NOTES.get((record, holders[0].card.distinct_name))
        return self._row(record, holders, f"{result}, {note}" if note else result, runner_up)

    def _only_row(self, record: str) -> dict[str, Any] | None:
        entries = list(self.matches[record].values())
        if len(entries) > 1:
            names = ", ".join(entry.card.distinct_name for entry in entries)
            self.warnings.append(f"Record '{record}' no longer holds: {names}")
        return self._row(record, entries, entries[0].result) if len(entries) == 1 else None

    def get_sorted_data(self) -> list[dict[str, Any]]:
        rows = [
            self._reversed_names(),
            self._ranked_row(
                "Artifact name hiding the most other card names", self._hidden_names()
            ),
            *(self._ranked_row(record, entries) for record, entries in self.scores.items()),
            *(self._only_row(record) for record in ONLY_CARDS),
            self._ranked_row(
                "Land in the most sets with only one picture", self._unchanged_lands()
            ),
            self._ranked_row(
                "Longest wait before an artist painted the same common again",
                self._repainted_commons(),
            ),
        ]
        return [row for row in rows if row is not None]
