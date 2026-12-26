"""The reports to generate, in the order they're listed on the site."""

from difflib import get_close_matches

from .base import Aggregator, AggregatorContext
from .count_aggregators import (
    CardsByNameAggregator,
    CardsBySetAndNameAggregator,
    FinishesByNameAggregator,
    FinishesBySetAndNameAggregator,
    MaxCollectorNumberBySetAggregator,
)
from .creature_type_aggregators import (
    CreatureTypeCombinationCountAggregator,
    CreatureTypeCountAggregator,
    FirstCardByCreatureTypeAggregator,
    FirstCreatureTypeByColorAggregator,
    FirstLegendaryByCreatureTypeAggregator,
    RulesOnlyCreatureTypesAggregator,
    TokenOnlyCreatureTypesAggregator,
)
from .first_card_aggregators import (
    FirstCardByGeneralizedManaCostAggregator,
    FirstCardByPowerToughnessAggregator,
)
from .metadata_aggregators import (
    CountCardIllustrationsBySetAggregator,
    FoilTypesAggregator,
    MostPrintingsSameArtAggregator,
    MostUniqueIllustrationsAggregator,
    PromoTypesAggregator,
)
from .planeswalker_aggregators import PlaneswalkerTypeCountAggregator
from .record_aggregators import CardRecordsAggregator
from .reprint_aggregators import FunctionalReprintsAggregator
from .supercycle_aggregators import SupercycleTimeAggregator
from .type_aggregators import MaximalPrintedTypesAggregator, MaximalTypesWithEffectsAggregator

# Home page sections, in site order. Lead with the records and oddities; the plain
# counts come last.
REPORT_CATEGORIES: dict[str, list[type[Aggregator]]] = {
    "Records and oddities": [
        SupercycleTimeAggregator,
        CardRecordsAggregator,
        FunctionalReprintsAggregator,
        MaximalPrintedTypesAggregator,
        MaximalTypesWithEffectsAggregator,
    ],
    "Firsts": [
        FirstCardByCreatureTypeAggregator,
        FirstLegendaryByCreatureTypeAggregator,
        FirstCreatureTypeByColorAggregator,
        FirstCardByPowerToughnessAggregator,
        FirstCardByGeneralizedManaCostAggregator,
    ],
    "Creature and planeswalker types": [
        CreatureTypeCountAggregator,
        TokenOnlyCreatureTypesAggregator,
        RulesOnlyCreatureTypesAggregator,
        CreatureTypeCombinationCountAggregator,
        PlaneswalkerTypeCountAggregator,
    ],
    "Art, foils, and promos": [
        MostUniqueIllustrationsAggregator,
        MostPrintingsSameArtAggregator,
        CountCardIllustrationsBySetAggregator,
        FoilTypesAggregator,
        PromoTypesAggregator,
    ],
    "Printing counts": [
        CardsByNameAggregator,
        CardsBySetAndNameAggregator,
        FinishesByNameAggregator,
        FinishesBySetAndNameAggregator,
        MaxCollectorNumberBySetAggregator,
    ],
}

AGGREGATOR_CLASSES: list[type[Aggregator]] = [
    cls for classes in REPORT_CATEGORIES.values() for cls in classes
]


def report_category(name: str) -> str:
    """The home page section a report belongs to; "Other" if it isn't registered."""
    for category, classes in REPORT_CATEGORIES.items():
        if any(cls.name == name for cls in classes):
            return category
    return "Other"


def create_aggregators(
    context: AggregatorContext | None = None,
    only: list[str] | None = None,
    exclude: list[str] | None = None,
) -> list[Aggregator]:
    """Instantiate the registered aggregators, optionally filtered by name.

    Raises ValueError if `only` or `exclude` has a name that isn't registered.
    """
    known = [cls.name for cls in AGGREGATOR_CLASSES]
    for name in [*(only or ()), *(exclude or ())]:
        if name not in known:
            close = get_close_matches(name, known, n=1)
            hint = f" Did you mean '{close[0]}'?" if close else ""
            raise ValueError(f"Unknown report '{name}'.{hint}")
    classes = AGGREGATOR_CLASSES
    if only:
        classes = [cls for cls in classes if cls.name in only]
    if exclude:
        classes = [cls for cls in classes if cls.name not in exclude]
    return [cls(context) for cls in classes]
