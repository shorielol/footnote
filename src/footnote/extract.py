"""Turn positioned words into a table, using only where things sit on the page.

Columns are found from their dated headers and the right edges of the numbers beneath
them. Nothing is inferred from what a number "should" be.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date

from .models import FootnoteError, PageRef

LINE_TOLERANCE = 3.0       # points between words that still share a line
TOUCHING = 0.6             # a gap this small means one number drawn in pieces
EDGE_TOLERANCE = 10.0      # a closing bracket pushes the right edge out a little
HEADER_OVERHANG = 40.0     # how far a number may sit past its header, short of the next one
STAGGER_LINES = 3          # column dates may be this many lines apart
WRAP_GAP = 8.0             # a label line this close belongs to the number beside it

AMOUNT = re.compile(r"(\()?(-)?(\d+|\d{1,3}(?:,\d{2,3})*,\d{3})(\.\d+)?(\))?")
FRAGMENT = re.compile(r"[\d,.()\-]+")
NOTE_REF = re.compile(r"\d{1,2}(?:\.\d{1,2})?(?:\(?[a-zA-Z]\)?)?")
NOTE_HEADING = re.compile(r"\bnotes?\b", re.I)
MONTHS = {m: i for i, m in enumerate(
    "jan feb mar apr may jun jul aug sep oct nov dec".split(), start=1)}
_MONTH = r"(?P<m>jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*"
DATES = tuple(re.compile(p, re.I) for p in (
    rf"\b{_MONTH}\.?,?\s*(?P<d>\d{{1,2}})(?:st|nd|rd|th)?\s*,?\s*(?P<y>\d{{4}})\b",
    rf"\b(?P<d>\d{{1,2}})\s*(?:st|nd|rd|th)?[\s\-]*{_MONTH}[\s,\-.']*(?P<y>\d{{4}}|\d{{2}})\b",
    r"\b(?P<d>\d{1,2})[./\-](?P<n>\d{1,2})[./\-](?P<y>\d{4})\b",
))
UNITS = (
    (re.compile(r"\b(?:lakhs?|lacs?)\b", re.I), 0.01),
    (re.compile(r"\bcrores?\b", re.I), 1.0),
    (re.compile(r"\b(?:millions?|mn)\b", re.I), 0.1),
)
PART_YEAR = re.compile(r"six\s+months?|half[\s-]year|quarter|three\s+months?|nine\s+months?", re.I)
FULL_YEAR = re.compile(r"(?<!half )(?<!half-)year\s+ended", re.I)


@dataclass(frozen=True)
class Word:
    text: str
    x0: float
    x1: float
    top: float


@dataclass(frozen=True)
class Column:
    end: date
    edge: float


@dataclass(frozen=True)
class Cell:
    raw: str
    value: float
    end: date


@dataclass(frozen=True)
class Row:
    label: str
    cells: tuple[Cell, ...]
    headings: tuple[str, ...]
    page: PageRef | None = None


@dataclass(frozen=True)
class Frame:
    """What a continuation page needs to know about the page before it."""

    first_header: float
    notes: tuple[float, ...]
    factor: float


@dataclass(frozen=True)
class Table:
    page: PageRef
    columns: tuple[Column, ...]
    rows: tuple[Row, ...]
    frame: Frame = Frame(0.0, (), 1.0)
    headings: tuple[str, ...] = ()

    def value(self, row: Row, end: date) -> float | None:
        return next((c.value for c in row.cells if c.end == end), None)


@dataclass(frozen=True)
class _Span:
    text: str
    x0: float
    x1: float

    @property
    def centre(self) -> float:
        return (self.x0 + self.x1) / 2


def parse_amount(raw: str) -> float | None:
    """Read one printed amount. Returns None for anything that is not cleanly a number."""
    if raw in {"-", "–", "—"}:
        return 0.0
    match = AMOUNT.fullmatch(raw)
    if not match or bool(match[1]) != bool(match[5]):
        return None
    size = float(match[3].replace(",", "") + (match[4] or ""))
    return -size if (match[1] or match[2]) and size else size


def _to_date(match: re.Match[str]) -> date | None:
    parts = match.groupdict()
    month = MONTHS[parts["m"][:3].lower()] if parts.get("m") else int(parts["n"])
    year = int(parts["y"])
    try:
        return date(year + 2000 if year < 100 else year, month, int(parts["d"]))
    except ValueError:
        return None


def parse_header_date(text: str) -> date | None:
    for pattern in DATES:
        if (match := pattern.search(text)) and (found := _to_date(match)):
            return found
    return None


def unit_factor(text: str) -> float:
    """Multiplier from the printed unit to Rs crore."""
    found = {factor for pattern, factor in UNITS if pattern.search(text)}
    if len(found) != 1:
        raise FootnoteError("unit of account is " + ("ambiguous" if found else "not stated"))
    return found.pop()


def _group_lines(words: Iterable[Word]) -> list[list[Word]]:
    lines: list[list[Word]] = []
    for word in sorted(words, key=lambda w: (w.top, w.x0)):
        if lines and abs(lines[-1][0].top - word.top) < LINE_TOLERANCE:
            lines[-1].append(word)
        else:
            lines.append([word])
    return [_join_fragments(sorted(line, key=lambda w: w.x0)) for line in lines]


def _join_fragments(line: Sequence[Word]) -> list[Word]:
    joined: list[Word] = []
    for word in line:
        last = joined[-1] if joined else None
        if (last and abs(word.x0 - last.x1) <= TOUCHING
                and FRAGMENT.fullmatch(last.text) and FRAGMENT.fullmatch(word.text)):
            joined[-1] = Word(last.text + word.text, last.x0, word.x1, last.top)
        else:
            joined.append(word)
    return joined


def _text(line: Sequence[Word]) -> str:
    return " ".join(w.text for w in line)


def _find(line: Sequence[Word], pattern: re.Pattern[str]) -> list[_Span]:
    """Locate pattern matches on a line and say where on the page they are."""
    text, starts, at = _text(line), [], 0
    for word in line:
        starts.append(at)
        at += len(word.text) + 1
    spans = []
    for match in pattern.finditer(text):
        hit = [w for w, s in zip(line, starts, strict=True)
               if s < match.end() and s + len(w.text) > match.start()]
        spans.append(_Span(match.group(), hit[0].x0, hit[-1].x1))
    return spans


def _dated_spans(line: Sequence[Word]) -> list[tuple[date, _Span]]:
    for pattern in DATES:
        dated = [(parse_header_date(s.text), s) for s in _find(line, pattern)]
        if len(dated) >= 2 and all(d for d, _ in dated):
            return [(d, s) for d, s in dated if d]
    return []


def _phrases(line: Sequence[Word], gap: float = 6.0) -> list[_Span]:
    out: list[_Span] = []
    for w in line:
        if out and w.x0 - out[-1].x1 <= gap:
            out[-1] = _Span(f"{out[-1].text} {w.text}", out[-1].x0, w.x1)
        else:
            out.append(_Span(w.text, w.x0, w.x1))
    return out


def _stacked_dates(upper: Sequence[Word], lower: Sequence[Word]) -> list[tuple[date, _Span]]:
    """Headers such as 'March 31,' printed above '2024'."""
    out = []
    for a in _phrases(upper):
        for b in _phrases(lower):
            if min(a.x1, b.x1) - max(a.x0, b.x0) > 0:
                found = parse_header_date(f"{a.text} {b.text}")
                if found:
                    out.append((found, _Span("", min(a.x0, b.x0), max(a.x1, b.x1))))
    return out if len(out) >= 2 else []


def _staggered_dates(lines: Sequence[Sequence[Word]], at: int) -> list[tuple[date, _Span]]:
    """Two column heads whose dates fall on different lines, close together."""
    found: list[tuple[date, _Span]] = []
    for line in lines[at: at + STAGGER_LINES]:
        for pattern in DATES:
            for span in _find(line, pattern):
                end = parse_header_date(span.text)
                clear = all(span.x0 > s.x1 or span.x1 < s.x0 for _, s in found)
                if end and clear and end not in {d for d, _ in found}:
                    found.append((end, span))
    return found if len(found) >= 2 else []


def _find_header(lines: Sequence[Sequence[Word]]) -> tuple[int, list[tuple[date, _Span]]]:
    for i, line in enumerate(lines):
        if dated := _dated_spans(line):
            return i, dated
    for i, (upper, lower) in enumerate(zip(lines, lines[1:], strict=False)):
        if dated := _stacked_dates(upper, lower):
            return i + 1, dated
    for i in range(len(lines)):
        if dated := _staggered_dates(lines, i):
            return min(i + STAGGER_LINES, len(lines)) - 1, dated
    raise FootnoteError("no dated column headers found")


def _nearest_kind(header: Sequence[Sequence[Word]], centre: float,
                  kinds: dict[str, re.Pattern[str]]) -> str | None:
    """Which of several group headings a column sits under. Lines nearest the dates win."""
    for line in reversed(header):
        hits = [(abs(s.centre - centre), kind)
                for kind, pattern in kinds.items() for s in _find(line, pattern)]
        if hits:
            return min(hits)[1]
    return None


BASES = {"standalone": re.compile("standalone", re.I),
         "consolidated": re.compile("consolidated", re.I)}
PERIODS = {"part": PART_YEAR, "full": FULL_YEAR}


def _choose_columns(header: Sequence[Sequence[Word]], dated: Sequence[tuple[date, _Span]],
                    amounts: Sequence[Word], basis: str) -> list[Column]:
    chosen = []
    starts = sorted(span.x0 for _, span in dated)
    for end, span in dated:
        if _nearest_kind(header, span.centre, BASES) not in (None, basis):
            continue
        if _nearest_kind(header, span.centre, PERIODS) == "part":
            continue
        following = next((x for x in starts if x > span.x0), float("inf"))
        limit = min(following, span.x1 + HEADER_OVERHANG)
        edges = [a.x1 for a in amounts if span.x0 <= a.x1 < limit]
        if edges:
            chosen.append(Column(end, sorted(edges)[len(edges) // 2]))
    if not chosen:
        raise FootnoteError(f"no full-year {basis} columns with a date were found")
    if len({c.end for c in chosen}) != len(chosen):
        raise FootnoteError("two columns carry the same date; cannot tell them apart")
    return chosen


def read_table(words: Iterable[Word], page: PageRef, basis: str = "consolidated") -> Table:
    lines = _group_lines(words)
    at, dated = _find_header(lines)
    header, body = lines[: at + 1], lines[at + 1:]
    amounts = [w for line in body for w in line if parse_amount(w.text) is not None]
    columns = _choose_columns(header, dated, amounts, basis)
    first_header = min(span.x0 for _, span in dated)
    notes = tuple(s.centre for line in header for s in _find(line, NOTE_HEADING)
                  if s.x0 < first_header)
    frame = Frame(first_header, notes, unit_factor(" ".join(_text(line) for line in header)))
    rows, headings = _rows(body, columns, frame, page, ())
    return Table(page, tuple(columns), rows, frame, headings)


def read_continuation(table: Table, words: Iterable[Word], page: PageRef) -> Table:
    """Add the next page of the same statement, which usually repeats no column heads."""
    rows, headings = _rows(_group_lines(words), table.columns, table.frame, page, table.headings)
    return Table(table.page, table.columns, table.rows + rows, table.frame, headings)


def _is_note(word: Word, centres: Sequence[float]) -> bool:
    middle = (word.x0 + word.x1) / 2
    return bool(NOTE_REF.fullmatch(word.text)) and any(abs(middle - c) < 20 for c in centres)


def _rows(body: Sequence[Sequence[Word]], columns: Sequence[Column], frame: Frame, page: PageRef,
          before: tuple[str, ...]) -> tuple[tuple[Row, ...], tuple[str, ...]]:
    parsed = [_split(line, columns, frame) for line in body]
    rows: list[Row] = []
    headings = list(before)
    for i, (label, cells, top) in enumerate(parsed):
        if not cells:
            if label:
                headings.append(label)
            continue
        if not label:
            near = [parsed[j] for j in (i - 1, i + 1) if 0 <= j < len(parsed)]
            label = " ".join(text for text, other, at in near
                             if not other and abs(at - top) <= WRAP_GAP)
        rows.append(Row(label, cells, tuple(headings), page))
    return tuple(rows), tuple(headings)


def _split(line: Sequence[Word], columns: Sequence[Column],
           frame: Frame) -> tuple[str, tuple[Cell, ...], float]:
    cells: list[Cell] = []
    label: list[str] = []
    for word in line:
        value = parse_amount(word.text)
        column = next((c for c in columns if abs(c.edge - word.x1) <= EDGE_TOLERANCE), None)
        if value is not None and column:
            cells.append(Cell(word.text, value * frame.factor, column.end))
        elif value is not None and word.x1 >= frame.first_header:
            continue  # a number in a column that was not asked for
        elif not _is_note(word, frame.notes):
            label.append(word.text)
    return " ".join(label), tuple(cells), line[0].top
