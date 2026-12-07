"""One filing in, reconciled years out."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import pdfplumber
import pypdfium2

from . import locate
from .extract import Table, Word, read_table
from .mapping import Override, map_statement
from .models import Figure, FootnoteError, Year
from .reconcile import Check, reconcile

HEADER_SHARE = 0.2  # a statement's title and column heads sit in the top fifth of the page


@dataclass(frozen=True)
class Filing:
    path: Path
    basis: str
    gaap: str
    pages: Mapping[str, int]
    years: Mapping[date, Year]
    checks: Mapping[date, tuple[Check, ...]]

    @property
    def current(self) -> Year:
        return self.years[max(self.years)]

    @property
    def prior(self) -> Year:
        return self.years[sorted(self.years)[-2]]


def page_texts(path: Path) -> list[str]:
    document = pypdfium2.PdfDocument(path)
    try:
        return [page.get_textpage().get_text_range().replace("\r\n", "\n") for page in document]
    finally:
        document.close()


def _words(pdf: pdfplumber.PDF, number: int) -> list[Word]:
    raw = pdf.pages[number - 1].extract_words(x_tolerance=1.5)
    return [Word(w["text"], w["x0"], w["x1"], w["top"]) for w in raw]


def _header(pdf: pdfplumber.PDF, number: int) -> str:
    limit = float(pdf.pages[number - 1].height) * HEADER_SHARE
    words = sorted(_words(pdf, number), key=lambda w: (round(w.top), w.x0))
    return " ".join(w.text for w in words if w.top < limit)


def fiscal_label(end: date) -> str:
    return f"FY{end.year % 100:02d}"


def read_filing(path: Path, basis: str = "consolidated", pages: Mapping[str, int] | None = None,
                overrides: Sequence[Override] = ()) -> Filing:
    texts = page_texts(path)
    with pdfplumber.open(path) as pdf:
        at = dict(pages) if pages else locate.locate(texts, lambda n: _header(pdf, n), basis)
        locate.refuse_financial_companies(" ".join(texts[p - 1] for p in at.values()))
        tables = {kind: read_table(_words(pdf, n), n, basis) for kind, n in at.items()}
    shared = set.intersection(*({c.end for c in t.columns} for t in tables.values()))
    if len(shared) < 2:
        raise FootnoteError("the three statements do not share two year-ends")
    years = {end: _read_year(tables, end, overrides) for end in sorted(shared)}
    checks = {end: reconcile(year) for end, year in years.items()}
    return Filing(path, basis, locate.gaap(texts, list(at.values())), at, years, checks)


def _read_year(tables: Mapping[str, Table], end: date, overrides: Sequence[Override]) -> Year:
    figures: dict[str, Figure] = {}
    for kind, table in tables.items():
        figures = {**figures, **map_statement(kind, table, end, overrides)}
    return Year(fiscal_label(end), figures)
