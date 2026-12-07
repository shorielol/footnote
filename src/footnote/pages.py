"""Access to the pages of a PDF: their text, their words, and two-page spreads."""

from __future__ import annotations

import logging
import re
from collections.abc import Iterable
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path
from types import TracebackType

import pdfplumber
import pypdfium2

from .extract import Word
from .models import PageRef

HEADER_SHARE = 0.2     # titles and column heads sit in the top fifth of the page
SPREAD_RATIO = 1.25    # wider than this and the PDF page holds two printed pages
WORD_GAP = 1.5
UNMAPPED = "(cid:"

logging.getLogger("pdfminer").setLevel(logging.ERROR)  # font notices that do not affect text


@dataclass(frozen=True)
class View:
    number: int
    side: str | None

    @property
    def label(self) -> PageRef:
        return f"{self.number}{self.side}" if self.side else self.number


def split_label(label: PageRef) -> tuple[int, str | None]:
    match = re.fullmatch(r"(\d+)([LR])?", str(label))
    if not match:
        raise ValueError(f"not a page: {label}")
    return int(match[1]), match[2]


def has_unmapped_glyphs(words: Iterable[Word]) -> bool:
    return any(UNMAPPED in w.text for w in words)


class Document:
    """pdfplumber for layout, with PDFium as a second reader where a font defeats it."""

    def __init__(self, path: Path) -> None:
        self._pdfium = pypdfium2.PdfDocument(path)
        self._plumber = pdfplumber.open(path)

    def __enter__(self) -> Document:
        return self

    def __exit__(self, kind: type[BaseException] | None, error: BaseException | None,
                 trace: TracebackType | None) -> None:
        self._plumber.close()
        self._pdfium.close()

    @cached_property
    def views(self) -> tuple[View, ...]:
        out: list[View] = []
        for number, page in enumerate(self._pdfium, start=1):
            wide = page.get_width() > SPREAD_RATIO * page.get_height()
            out += [View(number, side) for side in (("L", "R") if wide else (None,))]
        return tuple(out)

    def _bounds(self, view: View) -> tuple[float, float, float]:
        page = self._pdfium[view.number - 1]
        width, height = page.get_width(), page.get_height()
        if view.side is None:
            return 0.0, width, height
        return (0.0, width / 2, height) if view.side == "L" else (width / 2, width, height)

    def text(self, view: View) -> str:
        left, right, height = self._bounds(view)
        page = self._pdfium[view.number - 1].get_textpage()
        if view.side is None:
            return str(page.get_text_range())
        return str(page.get_text_bounded(left=left, right=right, bottom=0, top=height))

    def words(self, view: View) -> list[Word]:
        left, right, height = self._bounds(view)
        page = self._plumber.pages[view.number - 1].dedupe_chars()
        found = [Word(w["text"], w["x0"], w["x1"], w["top"])
                 for w in page.extract_words(x_tolerance=WORD_GAP)]
        if has_unmapped_glyphs(found):
            found = self._pdfium_words(view.number, height)
        return [w for w in found if left <= (w.x0 + w.x1) / 2 < right]

    def _pdfium_words(self, number: int, height: float) -> list[Word]:
        page = self._pdfium[number - 1].get_textpage()
        words: list[Word] = []
        open_word = False
        for i in range(page.count_chars()):
            char = page.get_text_range(i, 1)
            if not char.strip():
                open_word = False
                continue
            x0, _, x1, y1 = page.get_charbox(i, loose=True)
            top, last = height - y1, words[-1] if words else None
            if open_word and last and abs(last.top - top) < 2 and x0 - last.x1 < WORD_GAP:
                words[-1] = Word(last.text + char, last.x0, x1, last.top)
            else:
                words.append(Word(char, x0, x1, top))
            open_word = True
        return words

    def header(self, view: View) -> str:
        limit = self._bounds(view)[2] * HEADER_SHARE
        words = sorted(self.words(view), key=lambda w: (round(w.top), w.x0))
        return " ".join(w.text for w in words if w.top < limit)
