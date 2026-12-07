"""Match printed row labels to standard fields. An unclear match is an error, never a guess."""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date

from .extract import Row, Table
from .models import Figure, FootnoteError

ROMAN = re.compile(r"^[IVXL]+\s+(?=[A-Z])")
SAME = 0.005


@dataclass(frozen=True)
class Override:
    """Points at a printed row. It cannot supply a number."""

    field: str
    page: int
    label: str
    reason: str


def clean_label(label: str) -> str:
    text = ROMAN.sub("", label.strip())
    previous = None
    while text != previous:
        previous = text
        text = re.sub(r"^\(?(?:[ivxlcIVXLC]+|[a-zA-Z]|\d{1,2})[).]\s*", "", text)
    return re.sub(r"\s+", " ", text).strip().lower()


_PL = r"(?:net )?\(?(?:profit|loss)\)?(?: ?/ ?\(?(?:loss|profit)\)?| ?\(loss\))?"
# Patterns for a field are tried in order; the first that matches any row is used.
RULES: dict[str, dict[str, tuple[str, ...]]] = {
    "pl": {
        "revenue": (r"revenue from operations?(?! .*gross)",),
        "materials": (r"cost of (raw )?materials?( and components?)? ?(consumed|/|used)",),
        "stock_purchases": (r"purchases? of (stock|traded|goods)",),
        "inventory_change": (r"\(?(increase|decrease|changes?)\)?.*inventor",),
        "direct_costs": (r"(direct|project|construction|contract|epc|engineering)\b.*"
                         r"(costs?|expenses?|charges)",),
        "employee": (r"employees?'? benefits? expenses?",),
        "finance_costs": (r"finance costs?",),
        "depreciation": (r"depreciation",),
        "other_expenses": (r"other expenses?",),
        "total_expenses": (r"total expenses?",),
        "pbt": (rf"{_PL} before tax",),
        "net_income": (rf"{_PL} for the (period|year) before minority",
                       rf"{_PL} (for the (period|year)|after tax)(?! from| before| attrib)",),
    },
    "bs": {
        "total_assets": (r"total assets", r"total$"),
        "equity_and_liabilities": (r"total equity (and|&) liabilities", r"total$"),
        "share_capital": (r"(equity )?share capital",),
        "reserves": (r"other equity", r"reserves? (and|&) surplus"),
        "minority": (r"(minority|non.?controlling) interests?",),
        "total_equity": (r"total equity$",),
        "cwip": (r"capital work.in.progress",),
        "rou": (r"right.?of.?use",),
        "ppe": (r"property, ?plant (and|&) equipments?",),
    },
    "cf": {
        "cf_pbt": (rf"{_PL}.* before tax",),
        "cfo": (r"net cash.*operati(ng|on) activit",),
        "cfi": (r"net cash.*investing activit",),
        "cff": (r"net cash.*financing activit",),
        "net_change": (r"net \(?(increase|decrease|change)",),
        "cash_open": (r"(add ?: ?)?(opening )?cash.*(beginning|opening|commencement)",
                      r"opening.*cash"),
        "cash_close": (r"cash.*(at|as at|at the) (the )?(end|close)", r"closing.*cash"),
        "fx_on_cash": (r"(effect|exchange difference|effects) .*(exchange|translat|conver)",),
    },
}
SECTION_RULES: dict[str, tuple[str, str]] = {
    "receivables": ("current assets", r"trade receivables?"),
    "lt_borrowings": ("non-current liabilities", r"(long.?term )?borrowings?"),
}
SECTIONS = {
    "current_assets": "current assets",
    "non_current_assets": "non-current assets",
    "non_current_liabilities": "non-current liabilities",
    "current_liabilities": "current liabilities",
}
SUBTOTAL = re.compile(r"(sub.?)?total(?! outstanding)")
SECTION_HEADINGS = (
    ("non-current assets", re.compile(r"non.?\s?current assets")),
    ("current assets", re.compile(r"current assets")),
    ("non-current liabilities", re.compile(r"non.?\s?current liabilit")),
    ("current liabilities", re.compile(r"current liabilit")),
    ("equity", re.compile(r"(equity|shareholders?.? ?funds?)\b")),
)
DEPOSIT = re.compile(
    r"(fixed|term|bank) deposits?|deposits? (with|in|having|under)|margin money"
    r"|bank balances? (other|not)|other bank balances?|balances? with banks? not")


def _figure(table: Table, row: Row, end: date) -> Figure | None:
    cell = next((c for c in row.cells if c.end == end), None)
    return Figure(cell.value, table.page, row.label, cell.raw) if cell else None


def _section(row: Row) -> str | None:
    for heading in reversed(row.headings):
        text = clean_label(heading)
        for name, pattern in SECTION_HEADINGS:
            if pattern.match(text):
                return name
    return None


def _one(field: str, found: Sequence[Figure]) -> Figure:
    if max(f.value for f in found) - min(f.value for f in found) > SAME:
        rows = "; ".join(f"'{f.label}' = {f.raw}" for f in found)
        raise FootnoteError(f"{field} is ambiguous on page {found[0].page}: {rows}")
    return found[0]


def _sum(label: str, parts: Sequence[Figure]) -> Figure:
    return Figure(sum(p.value for p in parts), parts[0].page, label,
                  " + ".join(p.raw for p in parts), tuple(parts))


def _matching(table: Table, pattern: str, end: date, section: str | None = None) -> list[Figure]:
    rule = re.compile(pattern)
    rows = [r for r in table.rows if rule.match(clean_label(r.label))
            and (section is None or _section(r) == section)]
    return [f for r in rows if (f := _figure(table, r, end))]


def _apply_overrides(table: Table, end: date, overrides: Sequence[Override]) -> dict[str, Figure]:
    chosen: dict[str, list[Figure]] = {}
    for o in overrides:
        if o.page != table.page:
            continue
        hits = [f for r in table.rows if r.label == o.label and (f := _figure(table, r, end))]
        if not hits:
            raise FootnoteError(f"override for {o.field} matches no row '{o.label}', page {o.page}")
        chosen.setdefault(o.field, []).append(_one(o.field, hits))
    return {k: v[0] if len(v) == 1 else _sum(f"sum of {len(v)} rows", v)
            for k, v in chosen.items()}


def _section_total(table: Table, name: str, end: date) -> Figure | None:
    printed = _matching(table, rf"total {name.replace('-', '.?')}", end)
    if printed:
        return _one(name, printed)
    rows = [r for r in table.rows if _section(r) == name and r.label
            and not SUBTOTAL.match(clean_label(r.label))]
    parts = [f for r in rows if (f := _figure(table, r, end))]
    return _sum(f"sum of {len(parts)} rows under {name}", parts) if parts else None


def _balance_sheet_extras(table: Table, end: date, known: dict[str, Figure]) -> dict[str, Figure]:
    extra: dict[str, Figure] = {}
    for field, (section, pattern) in SECTION_RULES.items():
        if found := _matching(table, pattern, end, section):
            extra[field] = _one(field, found)
    for field, name in SECTIONS.items():
        if total := _section_total(table, name, end):
            extra[field] = total
    if "total_equity" not in known:
        parts = [known[k] for k in ("share_capital", "reserves", "minority") if k in known]
        if len(parts) >= 2:
            extra["total_equity"] = _sum("share capital + reserves + minority interest", parts)
    return extra


def _term_deposits(table: Table, end: date) -> dict[str, Figure]:
    found = []
    for row in table.rows:
        headings = [clean_label(h) for h in row.headings]
        last = next((h for h in reversed(headings) if "activities" in h), "")
        if "investing" in last and DEPOSIT.search(clean_label(row.label)):
            if figure := _figure(table, row, end):
                found.append(figure)
    return {"term_deposits": _sum(f"sum of {len(found)} deposit rows", found)} if found else {}


def map_statement(kind: str, table: Table, end: date,
                  overrides: Sequence[Override] = ()) -> dict[str, Figure]:
    forced = _apply_overrides(table, end, overrides)
    mapped: dict[str, Figure] = {}
    for field, patterns in RULES[kind].items():
        if field in forced:
            continue
        found = next((hits for p in patterns if (hits := _matching(table, p, end))), None)
        if found:
            mapped[field] = _one(field, found)
    if kind == "bs":
        mapped = {**mapped, **_balance_sheet_extras(table, end, {**mapped, **forced})}
    if kind == "cf":
        mapped = {**mapped, **_term_deposits(table, end)}
    return {**mapped, **forced}
