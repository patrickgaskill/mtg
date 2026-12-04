"""Fetch the comprehensive rules and extract type lists from them."""

import json
import re
import time
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup, Tag
from loguru import logger
from requests.exceptions import ConnectionError, HTTPError, RequestException, Timeout

from mtg.constants import (
    ARTIFACT_TYPES,
    ENCHANTMENT_TYPES,
    LAND_TYPES,
    REQUEST_HEADERS,
    REQUEST_TIMEOUT,
    RULES_FILE_TIMEOUT,
    SPELL_TYPES,
)

# End of a sentence: a period followed by whitespace or the end of the text. Lists
# contain cross-references such as "Equipment (see rule 301.5)", whose periods
# must not end the list.
_SENTENCE_END = r"\.(?=\s|$)"

# Matches rules such as 205.3g: "...these subtypes are called artifact types. The
# artifact types are Attraction, Blood, ..., and Vehicle (see rule 301.7)."
_SUBTYPE_LIST_PATTERN = re.compile(
    r"these subtypes are called (\w+) types\. The \1 types are (.*?)" + _SENTENCE_END,
    re.DOTALL,
)


@dataclass(frozen=True)
class TypeLists:
    """Subtype lists from the comprehensive rules.

    Creature and land types have no built-in fallback: when they are empty, the
    rules haven't been loaded and checks that need them are skipped. Artifact,
    enchantment, and spell types fall back to hand-maintained defaults.
    """

    creature: frozenset[str] = frozenset()
    land: frozenset[str] = frozenset()
    artifact: frozenset[str] = ARTIFACT_TYPES
    enchantment: frozenset[str] = ENCHANTMENT_TYPES
    spell: frozenset[str] = SPELL_TYPES

    @property
    def loaded(self) -> bool:
        return bool(self.creature and self.land)

    @property
    def non_creature_land_subtypes(self) -> frozenset[str]:
        """Subtypes that can share a type line with creature or land types."""
        return self.artifact | self.enchantment | self.spell

    @property
    def land_or_default(self) -> frozenset[str]:
        return self.land or LAND_TYPES

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        data = {field: sorted(getattr(self, field)) for field in _FIELDS}
        path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    @classmethod
    def load(cls, path: Path) -> "TypeLists":
        """Load type lists saved by `save`. Raises OSError or ValueError on failure."""
        data = json.loads(path.read_text(encoding="utf-8"))
        return cls(**{field: frozenset(data[field]) for field in _FIELDS if field in data})


_FIELDS = ("creature", "land", "artifact", "enchantment", "spell")


def straighten_quotes(text: str) -> str:
    """Replace curly quotes, as in "Urza’s", with straight ones to match card data."""
    return (
        text.replace("\u2018", "'")
        .replace("\u2019", "'")
        .replace("\u201c", '"')
        .replace("\u201d", '"')
    )


def _split_type_list(text: str) -> set[str]:
    """Split "A, B (see rule 1.2), and C" into {"A", "B", "C"}."""
    text = re.sub(r"\s*\([^)]*\)", "", text)
    parts = (part.strip().removeprefix("and ").strip() for part in text.split(","))
    return {part for part in parts if part}


def fetch_and_parse_types() -> TypeLists:
    """Download the comprehensive rules and extract the type lists."""
    return parse_types(fetch_rules_text())


RULES_PAGE_URL = "https://magic.wizards.com/en/rules"

# Sanity floors for parsed lists; fewer means the rules format changed under us.
MIN_CREATURE_TYPES = 50
MIN_LAND_TYPES = 5


def fetch_rules_text() -> str:
    """Download the comprehensive rules as text, with curly quotes straightened."""
    txt_urls = _find_rules_txt_urls(_get_rules_page())
    if not txt_urls:
        raise ValueError("Couldn't find the link to the comprehensive rules text file")
    return _download_first_available(txt_urls)


def _get_rules_page() -> str:
    try:
        response = requests.get(RULES_PAGE_URL, headers=REQUEST_HEADERS, timeout=REQUEST_TIMEOUT)
        response.raise_for_status()
    except (ConnectionError, Timeout) as e:
        raise ValueError(f"Network error while fetching rules page: {e}") from None
    except HTTPError as e:
        raise ValueError(f"HTTP error while fetching rules page: {e}") from None
    except RequestException as e:
        raise ValueError(f"Request error while fetching rules page: {e}") from None
    return response.text


def _find_rules_txt_urls(html: str) -> list[str]:
    """Absolute URLs of the rules .txt links on the rules page, in page order."""
    try:
        soup = BeautifulSoup(html, "html.parser")
    except Exception as e:
        raise ValueError(f"Error parsing rules page HTML: {e}") from None

    urls = []
    for link in soup.find_all("a", href=re.compile(r".*CompRules.*\.txt$")):
        href = link.get("href") if isinstance(link, Tag) else None
        if isinstance(href, str):
            # Hrefs may be relative; assume they are already properly URL-encoded.
            urls.append(urljoin(RULES_PAGE_URL, href))
    return urls


def _download_first_available(txt_urls: list[str]) -> str:
    """Try each rules file URL in turn (sometimes the newest link is broken)."""
    errors = []
    for i, txt_url in enumerate(txt_urls):
        if i > 0:
            time.sleep(1)  # Brief delay before retrying the next link
        try:
            res = requests.get(txt_url, headers=REQUEST_HEADERS, timeout=RULES_FILE_TIMEOUT)
            res.raise_for_status()
        except HTTPError as e:
            errors.append(f"HTTP error while downloading from {txt_url}: {e}")
        except (ConnectionError, Timeout) as e:
            errors.append(f"Network error while downloading from {txt_url}: {e}")
        except RequestException as e:
            errors.append(f"Request error while downloading from {txt_url}: {e}")
        else:
            res.encoding = "utf-8"
            return straighten_quotes(res.text)

    error_summary = "\n".join(f"  - {error}" for error in errors)
    raise ValueError(
        f"Failed to download comprehensive rules after trying"
        f" {len(txt_urls)} link(s):\n{error_summary}"
    )


def parse_types(rules_text: str) -> TypeLists:
    """Extract the creature, land, artifact, enchantment, and spell type lists."""
    rules_text = straighten_quotes(rules_text)
    # Extract creature types
    creature_types_match = re.search(
        r"All other creature types are one word long: (.*?)" + _SENTENCE_END, rules_text
    )
    if not creature_types_match:
        raise ValueError("Couldn't find creature types in the rules")

    creature_types_text = creature_types_match.group(1)

    # Extract "Time Lord" separately
    creature_types = {"Time Lord"}

    # Extract the rest of the types
    creature_types.update(_split_type_list(creature_types_text))

    # Extract land types
    land_types_match = re.search(
        r"205\.3i Lands have their own unique set of subtypes;"
        r" these subtypes are called land types\."
        r" The land types are (.*?)\. Of that list",
        rules_text,
        re.DOTALL,
    )
    if not land_types_match:
        raise ValueError("Couldn't find land types in the rules")

    land_types_text = land_types_match.group(1)

    # Handle land types, preserving "Power-Plant" and "Urza's"
    land_types = _split_type_list(land_types_text)

    if len(creature_types) < MIN_CREATURE_TYPES:
        raise ValueError(
            f"Suspiciously few creature types extracted ({len(creature_types)}); "
            "the rules page format may have changed"
        )
    if len(land_types) < MIN_LAND_TYPES:
        raise ValueError(
            f"Suspiciously few land types extracted ({len(land_types)}); "
            "the rules page format may have changed"
        )

    subtype_lists = {
        match.group(1): _split_type_list(match.group(2))
        for match in _SUBTYPE_LIST_PATTERN.finditer(rules_text)
    }

    def optional(category: str, default: frozenset[str]) -> frozenset[str]:
        found = subtype_lists.get(category)
        if not found:
            logger.warning("Couldn't find {} types in the rules; using built-in defaults", category)
            return default
        # Keep the built-in types as a floor: they're real subtypes, and losing one
        # makes cards carrying it look like they have unknown creature types.
        missing = default - found
        if missing:
            logger.warning(
                "Rules list of {} types lacks {}; keeping them. Check the rules parser.",
                category,
                ", ".join(sorted(missing)),
            )
        return frozenset(found) | default

    return TypeLists(
        creature=frozenset(creature_types),
        land=frozenset(land_types),
        artifact=optional("artifact", ARTIFACT_TYPES),
        enchantment=optional("enchantment", ENCHANTMENT_TYPES),
        spell=optional("spell", SPELL_TYPES),
    )
