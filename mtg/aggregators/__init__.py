"""Aggregator classes for processing MTG card data."""

from .base import Aggregator, AggregatorContext, FirstCardByKeyAggregator
from .registry import (
    AGGREGATOR_CLASSES,
    REPORT_CATEGORIES,
    create_aggregators,
    report_category,
)

__all__ = [
    "AGGREGATOR_CLASSES",
    "Aggregator",
    "AggregatorContext",
    "REPORT_CATEGORIES",
    "FirstCardByKeyAggregator",
    "create_aggregators",
    "report_category",
]
