"""Immutable records. A number never travels without the place it came from."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass


class FootnoteError(Exception):
    """Base class for every refusal this tool makes."""


class MissingLine(FootnoteError):
    def __init__(self, field: str, year: str) -> None:
        super().__init__(f"{field} not found for {year}")
        self.field = field


PageRef = int | str  # 190, or "75R" for the right half of a two-page spread


@dataclass(frozen=True)
class Figure:
    """One reported amount in Rs crore. `parts` is set when it is a sum of reported rows."""

    value: float
    page: PageRef
    label: str
    raw: str
    parts: tuple[Figure, ...] = ()


@dataclass(frozen=True)
class Year:
    """One column of one filing, keyed by standard field name."""

    label: str
    figures: Mapping[str, Figure]

    def get(self, field: str) -> float:
        try:
            return self.figures[field].value
        except KeyError:
            raise MissingLine(field, self.label) from None

    def optional(self, field: str) -> float:
        """For lines a company may truly not have. Completeness is checked in reconcile."""
        figure = self.figures.get(field)
        return figure.value if figure else 0.0

    def has(self, field: str) -> bool:
        return field in self.figures
