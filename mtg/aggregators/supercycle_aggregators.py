"""Aggregators for supercycle completion times."""

import calendar
import json
from datetime import date
from pathlib import Path
from typing import Any

import yaml

from mtg.card import Card

from .base import Aggregator


def format_time_difference(start_date: date, end_date: date) -> str:
    """Format a time difference between two dates into a human-readable string."""
    years = end_date.year - start_date.year
    months = end_date.month - start_date.month
    days = end_date.day - start_date.day

    if days < 0:
        months -= 1
        prev_month = end_date.month - 1 if end_date.month > 1 else 12
        prev_year = end_date.year if end_date.month > 1 else end_date.year - 1
        days += calendar.monthrange(prev_year, prev_month)[1]

    if months < 0:
        years -= 1
        months += 12

    parts = []
    if years > 0:
        parts.append(f"{years} year{'s' if years != 1 else ''}")
    if months > 0:
        parts.append(f"{months} month{'s' if months != 1 else ''}")
    if days > 0:
        parts.append(f"{days} day{'s' if days != 1 else ''}")

    return ", ".join(parts)


class SupercycleTimeAggregator(Aggregator):
    """Track completion times for card supercycles."""

    name = "supercycle_completion_time"
    scope = "A hand-kept list of supercycles. Each card's earliest printing in any set counts."
    display_name = "Supercycle Completion Times"
    description = "How long did each supercycle take to finish?"
    explanation = (
        "A supercycle is a cycle of related cards spread over several sets. Time runs from"
        " the first card's release to the last one's, or to today if cards are still"
        " missing. Learn more on the"
        ' <a href="https://mtg.wiki/page/Mega_cycle"'
        ' target="_blank" rel="noopener noreferrer">MTG Wiki</a>.'
    )
    column_defs = [
        {"field": "supercycle", "headerName": "Supercycle", "width": 220},
        {"field": "status", "headerName": "Status", "width": 100},
        {
            "field": "cards",
            "headerName": "Cards",
            "flex": 1,
            "minWidth": 280,
            "wrapText": True,
            "autoHeight": True,
            "suppressAutoSize": True,
            "cellClass": "compact-cell",
            "cellRenderer": "cardLinkRenderer",
            "cardLinkData": "cardObjects",
        },
        {"field": "time", "headerName": "Time", "width": 150, "sortField": "days"},
        {"field": "startDate", "headerName": "Start Date", "width": 120},
        # Text, not a date: unfinished supercycles say "Ongoing", which sorts after dates.
        {"field": "endDate", "headerName": "End Date", "width": 120, "cellDataType": "text"},
    ]

    def __init__(self, context=None):
        super().__init__(context)
        supercycles_file = self.context.supercycles_file
        self.supercycles = self.load_supercycles(supercycles_file) if supercycles_file else {}
        if supercycles_file is None:
            self.warnings.append("No supercycles file configured")
        self.card_dates: dict[str, date] = {}
        self.card_data: dict[str, dict[str, Any]] = {}

    def load_supercycles(self, file_path: Path) -> dict[str, dict[str, Any]]:
        """Load supercycles from YAML or JSON file."""
        try:
            with file_path.open("r", encoding="utf-8") as f:
                if file_path.suffix.lower() == ".yaml" or file_path.suffix.lower() == ".yml":
                    data = yaml.safe_load(f)
                else:
                    # Fallback to JSON for backward compatibility
                    data = json.load(f)
                return {cycle["name"]: cycle for cycle in data["supercycles"]}
        except OSError as e:
            self.warnings.append(f"Error: Failed to load supercycles from {file_path}: {e}")
            return {}
        except (yaml.YAMLError, json.JSONDecodeError) as e:
            self.warnings.append(f"Error: Failed to parse supercycles file {file_path}: {e}")
            return {}

    def process_card(self, card: Card) -> None:
        name = card.name
        card_date = card.released_date
        if (
            name
            and card_date
            and (name not in self.card_dates or card_date < self.card_dates[name])
        ):
            self.card_dates[name] = card_date
            # Empty strings for missing data are handled by JavaScript renderer fallback.
            self.card_data[name] = {"name": name, **card.link()}

    def get_sorted_data(self) -> list[dict[str, Any]]:
        today = self.context.today()
        result = []

        for name, cycle in self.supercycles.items():
            card_dates = [
                self.card_dates[card] for card in cycle["cards"] if card in self.card_dates
            ]
            if not card_dates:
                self.warnings.append(
                    f"Supercycle '{name}' matches no card data; skipping it."
                    " Double-faced cards need their full name (Front // Back)."
                )
                continue

            earliest_date = min(card_dates)
            latest_date = max(card_dates) if cycle["finished"] else today

            total_days = (latest_date - earliest_date).days
            status = "Finished" if cycle["finished"] else "Unfinished"
            formatted_time = format_time_difference(earliest_date, latest_date)

            # Collect card objects with Scryfall data for tooltips
            card_objects = []
            for card_name in cycle["cards"]:
                if card_name in self.card_data:
                    card_objects.append(self.card_data[card_name])
                else:
                    self.warnings.append(
                        f"Supercycle '{name}' references card '{card_name}' with no processed data"
                    )

            if not card_objects:
                self.warnings.append(
                    f"Error: Supercycle '{name}' has no valid card data; skipping from results"
                )
                continue

            result.append(
                {
                    "supercycle": name,
                    "status": status,
                    "cards": ", ".join(cycle["cards"]),
                    "cardObjects": card_objects,
                    "time": formatted_time,
                    "startDate": earliest_date.isoformat(),
                    "endDate": latest_date.isoformat() if cycle["finished"] else "Ongoing",
                    "days": total_days,  # Store for sorting
                }
            )

        # Sort by actual day count in descending order
        return sorted(result, key=lambda x: x["days"], reverse=True)
