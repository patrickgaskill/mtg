"""Shared constants for aggregators."""

from datetime import date

# Network timeouts (seconds)
REQUEST_TIMEOUT = 30
RULES_FILE_TIMEOUT = 60

# HTTP request headers. Scryfall (and some other endpoints) reject requests
# that use the default python-requests User-Agent, returning HTTP 400/403.
# Scryfall's API guidelines require clients to send a User-Agent and Accept
# header; see https://scryfall.com/docs/api.
USER_AGENT = "mtg-card-aggregator/1.0"
REQUEST_HEADERS = {
    "User-Agent": USER_AGENT,
    "Accept": "*/*",
}

# Sets where Scryfall invents collector numbers because the cards don't have
# real ones printed — e.g. Magic Online catalog IDs or event years. These are
# excluded from the max-collector-number report.
EXCLUDED_COLLECTOR_NUMBER_SETS = {
    "ana",  # Arena New Player Experience — Arena IDs
    "olgc",  # Legacy Championship — event years
    "ounk",  # Unknown Event (online)
    "ovnt",  # Vintage Championship — event years
    "pgpx",  # Grand Prix Promos — event years
    "pnat",  # Nationals Promos — event years
    "ppro",  # Pro Tour Promos — event years
    "prm",  # Magic Online Promos — Magic Online catalog IDs
    "pwor",  # World Championship Promos — event years
    "pz2",  # Treasure Chest — Magic Online catalog IDs
    "slc",  # Secret Lair Countdown, numbered by year
    "unk",  # Unknown Event
    "wmc",  # World Magic Cup Qualifiers — event years
}

# Card filtering constants
NON_TRADITIONAL_SET_TYPES = {"memorabilia", "funny"}
TOKEN_LAYOUTS = {"token", "double_faced_token"}
NON_TRADITIONAL_LAYOUTS = {"emblem", *TOKEN_LAYOUTS}
NON_TRADITIONAL_BORDERS = {"silver", "gold"}
# Mystery Booster playtest cards (e.g. Orb of Origin) are mixed into the
# otherwise-traditional mb2 set, so they must be filtered by promo type.
NON_TRADITIONAL_PROMO_TYPES = {"playtest"}

# Foil-related constants
# Promo types ending in this name a foil treatment, e.g. "surgefoil". Matching the
# suffix picks up new treatments without a code change.
FOIL_PROMO_SUFFIX = "foil"
# Foil treatments whose promo type doesn't end in FOIL_PROMO_SUFFIX, with display names.
IRREGULAR_FOIL_PROMO_TYPES = {
    "doublerainbow": "Double Rainbow",
    "embossed": "Embossed",
    "gilded": "Gilded",
    "invisibleink": "Invisible Ink",
    "neonink": "Neon Ink",
    "oilslick": "Oil Slick",
    "stepandcompleat": "Step-and-Compleat",
    "textured": "Textured",
}
# Suffixed foil treatments of several words, which can't be split automatically.
MULTIWORD_FOIL_PROMO_TYPES = {
    "chocobotrackfoil": "Chocobo Track Foil",
    "firstplacefoil": "First Place Foil",
}

MODERN_FOIL_CUTOFF_DATE = date(2003, 7, 28)  # Release date of 8th Edition

SPECIAL_FOIL_SETS = {
    "mps": "Kaladesh Inventions",
    "mp2": "Amonkhet Invocations",
    "exp": "Zendikar Expeditions",
    "psus": "Sunburst",  # Junior Super Series promos
    "dbl": "Silver Screen",  # Innistrad Double Feature
}

# Built-in subtype lists for non-creature, non-land card types (CR 205.3g, 205.3h,
# 205.3k, as of the 2026-09-25 rules). `mtg update-types` adds any new types from
# the rules to these and falls back to them if a list can't be found. They can
# share a type line with creature or land subtypes, e.g. "Artifact Creature —
# Equipment Lizard" or "Enchantment Land — Urza's Saga", so they must be told
# apart from creature and land types.
ARTIFACT_TYPES = frozenset(
    {
        "Attraction",
        "Blood",
        "Bobblehead",
        "Book",
        "Clue",
        "Contraption",
        "Equipment",
        "Food",
        "Fortification",
        "Gold",
        "Heartwood",
        "Incubator",
        "Infinity",
        "Junk",
        "Lander",
        "Map",
        "Mutagen",
        "Powerstone",
        "Spacecraft",
        "Stone",
        "Treasure",
        "Vehicle",
        "Vibranium",
    }
)
ENCHANTMENT_TYPES = frozenset(
    {
        "Aura",
        "Background",
        "Cartouche",
        "Case",
        "Class",
        "Curse",
        "Plan",
        "Role",
        "Room",
        "Rune",
        "Saga",
        "Shard",
        "Shrine",
    }
)
SPELL_TYPES = frozenset(
    {
        "Adventure",
        "Arcane",
        "Lesson",
        "Omen",
        "Trap",
    }
)
NON_CREATURE_LAND_SUBTYPES = ARTIFACT_TYPES | ENCHANTMENT_TYPES | SPELL_TYPES

# Built-in land types (CR 205.3i, as of the 2026-09-25 rules), used when the rules
# type lists aren't loaded. They can appear alongside creature types on land
# creatures such as Dryad Arbor ("Land Creature — Forest Dryad").
LAND_TYPES = frozenset(
    {
        "Cave",
        "Desert",
        "Forest",
        "Gate",
        "Island",
        "Lair",
        "Locus",
        "Mine",
        "Mountain",
        "Plains",
        "Planet",
        "Power-Plant",
        "Sphere",
        "Swamp",
        "Tower",
        "Town",
        "Urza's",
    }
)

CARD_TYPES = frozenset(
    {
        "Artifact",
        "Battle",
        "Conspiracy",
        "Creature",
        "Dungeon",
        "Enchantment",
        "Instant",
        "Kindred",
        "Land",
        "Phenomenon",
        "Plane",
        "Planeswalker",
        "Scheme",
        "Sorcery",
        "Tribal",
        "Vanguard",
    }
)

# Card types whose subtypes include creature types (CR 205.3m, 308.3).
CREATURE_SUBTYPE_CARD_TYPES = frozenset({"Creature", "Kindred", "Tribal"})
