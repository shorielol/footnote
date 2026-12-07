"""One filing in, reconciled years out."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from . import locate
from .extract import Table, read_continuation, read_table
from .mapping import Override, map_statement
from .models import Figure, FootnoteError, PageRef, Year
from .pages import Document
from .reconcile import Check, reconcile

# The last line of each statement. If it is absent, the statement runs on to the next page.
CLOSING = {"pl": "net_income", "bs": "equity_and_liabilities", "cf": "cash_close"}


@dataclass(frozen=True)
class Filing:
    path: Path
    basis: str
    gaap: str
    pages: Mapping[str, PageRef]
    years: Mapping[date, Year]
    checks: Mapping[date, tuple[Check, ...]]

    @property
    def current(self) -> Year:
        return self.years[max(self.years)]

    @property
    def prior(self) -> Year:
        return self.years[sorted(self.years)[-2]]


def fiscal_label(end: date) -> str:
    return f"FY{end.year % 100:02d}"


def _read_statement(document: Document, kind: str, at: int, basis: str) -> Table:
    view = document.views[at]
    table = read_table(document.words(view), view.label, basis)
    end = max(c.end for c in table.columns)
    if CLOSING[kind] in map_statement(kind, table, end) or at + 1 >= len(document.views):
        return table
    following = document.views[at + 1]
    return read_continuation(table, document.words(following), following.label)


def read_filing(path: Path, basis: str = "consolidated",
                pages: Mapping[str, PageRef] | None = None,
                overrides: Sequence[Override] = ()) -> Filing:
    with Document(path) as document:
        views, texts = document.views, [document.text(v) for v in document.views]
        if pages:
            labels = [v.label for v in views]
            at = {kind: labels.index(label) for kind, label in pages.items()}
        else:
            at = locate.locate(texts, lambda i: document.header(views[i]), basis)
        locate.refuse_financial_companies(" ".join(texts[i] for i in at.values()))
        tables = {kind: _read_statement(document, kind, i, basis) for kind, i in at.items()}
        framework = locate.gaap(texts, list(at.values()))
        found = {kind: views[i].label for kind, i in at.items()}
    shared = set.intersection(*({c.end for c in t.columns} for t in tables.values()))
    if len(shared) < 2:
        raise FootnoteError("the three statements do not share two year-ends")
    years = {end: _read_year(tables, end, overrides) for end in sorted(shared)}
    checks = {end: reconcile(year) for end, year in years.items()}
    return Filing(path, basis, framework, found, years, checks)


def _read_year(tables: Mapping[str, Table], end: date, overrides: Sequence[Override]) -> Year:
    figures: dict[str, Figure] = {}
    for kind, table in tables.items():
        figures = {**figures, **map_statement(kind, table, end, overrides)}
    return Year(fiscal_label(end), figures)
