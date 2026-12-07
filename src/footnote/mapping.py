"""Match printed row labels to standard fields. An unclear match is an error, never a guess."""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date

from .extract import Row, Table
from .models import Figure, FootnoteError, PageRef

ROMAN = re.compile(r"^[IVXL]+\s+(?=[A-Z])")
SAME = 0.005


@dataclass(frozen=True)
class Override:
    """Points at a printed row. It cannot supply a number."""

    field: str
    page: PageRef
    label: str
    reason: str


def clean_label(label: str) -> str:
    text = ROMAN.sub("", label.strip())
    previous = None
    while text != previous:
        previous = text
        text = re.sub(r"^\(?(?:[ivxlcIVXLC]+|[a-zA-Z]|\d{1,2})[).]\s*", "", text)
    return re.sub(r"\s+", " ", text).strip().lower()


_PL = r"(?:consolidated )?(?:net )?\(?(?:profit|loss)\)?(?: ?/ ?\(?(?:loss|profit)\)?| ?\(loss\))?"
# Patterns for a field are tried in order; the first that matches any row is used.
RULES: dict[str, dict[str, tuple[str, ...]]] = {
    "pl": {
        "revenue": (r"revenue from operations?(?! .*gross)",),
        "materials": (r"cost of (raw )?materials?( and components?)? ?(consumed|/|used)",
                      r"cost of construction materials?"),
        "stock_purchases": (r"purchases? of (stock|traded|goods)",),
        "inventory_change": (r"\(?(increase|decrease|changes?)\)?.*inventor",),
        "direct_costs": (r"(direct|project|construction|contract|epc|engineering)\b.*"
                         r"(costs?|expenses?|charges)",
                         r"cost of (epc|contracts?|projects?|construction(?! material))"),
        "employee": (r"employees?'? benefits? expenses?",),
        "finance_costs": (r"finance costs?",),
        "depreciation": (r"depreciation",),
        "other_expenses": (r"other expenses?",),
        "total_expenses": (r"total expenses?",),
        "pbt": (rf"{_PL} before (income )?tax",
                rf"{_PL} after exception\w* items and (before )?tax"),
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
        "net_change": (r"net \(?(increase|decrease|change).*cash",),
        "cash_open": (r"(add ?: ?)?(opening )?cash.*(beginning|opening|commencement)",
                      r"opening.*cash"),
        "cash_close": (r"cash.* at (the )?(end|close)", r"closing.*cash",
                       r"cash and cash equivalents?.* at \d{1,2}"),
    },
}
SECTION_RULES: dict[str, tuple[str, str]] = {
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
    return Figure(cell.value, row.page or table.page, row.label, cell.raw) if cell else None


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
    pages = {table.page, *(r.page for r in table.rows)}
    for o in overrides:
        if o.page not in pages:
            continue
        hits = [f for r in table.rows if r.label == o.label and (f := _figure(table, r, end))
                and f.page == o.page]
        if not hits:
            raise FootnoteError(f"override for {o.field} matches no row '{o.label}', page {o.page}")
        chosen.setdefault(o.field, []).append(_one(o.field, hits))
    return {k: v[0] if len(v) == 1 else _sum(f"sum of {len(v)} rows", v)
            for k, v in chosen.items()}


def _section_rows(table: Table, name: str, end: date, printed: re.Pattern[str]) -> Figure | None:
    """Add up a section. Anything below its printed total, such as signatures, is not part of it."""
    cut = next((i for i, r in enumerate(table.rows) if printed.match(clean_label(r.label))), None)
    rows = [r for r in table.rows[:cut] if _section(r) == name and r.label
            and not SUBTOTAL.match(clean_label(r.label))]
    parts = [f for r in rows if (f := _figure(table, r, end))]
    return _sum(f"sum of {len(parts)} rows under {name}", parts) if parts else None


def _section_figures(table: Table, field: str, name: str, end: date) -> dict[str, Figure]:
    """The printed total and, so the two can be compared, the sum of the rows above it."""
    pattern = rf"total {name.replace('-', '.?')}"
    added = _section_rows(table, name, end, re.compile(pattern))
    printed = _matching(table, pattern, end)
    if not printed:
        return {field: added} if added else {}
    total = {field: _one(name, printed)}
    return {**total, f"{field}_rows": added} if added else total


def _balance_sheet_extras(table: Table, end: date, known: dict[str, Figure]) -> dict[str, Figure]:
    extra: dict[str, Figure] = {}
    for field, (section, pattern) in SECTION_RULES.items():
        if found := _matching(table, pattern, end, section):
            extra[field] = _one(field, found)
    owed = [f for section in ("current assets", "non-current assets")
            if (hits := _matching(table, r"trade receivables?", end, section))
            and (f := _one("receivables", hits)).value]
    if owed:
        extra["receivables"] = owed[0] if len(owed) == 1 else _sum(
            "current + non-current trade receivables", owed)
    for field, name in SECTIONS.items():
        extra = {**extra, **_section_figures(table, field, name, end)}
    if "total_equity" not in known:
        parts = [known[k] for k in ("share_capital", "reserves", "minority") if k in known]
        if len(parts) >= 2:
            extra["total_equity"] = _sum("share capital + reserves + minority interest", parts)
    return extra


FINANCING_TOTAL = re.compile(RULES["cf"]["cff"][0])
CASH_CHANGE = re.compile(RULES["cf"]["net_change"][0])
EXCHANGE = re.compile(r"exchange|currency|translat")


def _exchange_bridge(table: Table, end: date) -> dict[str, Figure]:
    """Only a line between the financing total and the change in cash bridges the two."""
    found: list[Figure] = []
    after_financing = False
    for row in table.rows:
        label = clean_label(row.label)
        if CASH_CHANGE.match(label):
            break
        if after_financing and EXCHANGE.search(label) and (f := _figure(table, row, end)):
            found.append(f)
        after_financing = after_financing or bool(FINANCING_TOTAL.match(label))
    return {"fx_on_cash": _one("fx_on_cash", found)} if found else {}


def _term_deposits(table: Table, end: date) -> dict[str, Figure]:
    found = []
    for row in table.rows:
        headings = [clean_label(h) for h in row.headings]
        last = next((h for h in reversed(headings) if "activities" in h), "")
        if "investing" in last and DEPOSIT.search(clean_label(row.label)):
            if figure := _figure(table, row, end):
                found.append(figure)
    return {"term_deposits": _sum(f"sum of {len(found)} deposit rows", found)} if found else {}


PROFIT_ROW = re.compile(_PL)


def _tax(table: Table, end: date, pbt: Figure) -> dict[str, Figure]:
    """The tax lines are whatever is printed between profit before tax and the next profit row."""
    labels = [r.label for r in table.rows]
    following = table.rows[labels.index(pbt.label) + 1:]
    stop = next((i for i, r in enumerate(following) if PROFIT_ROW.match(clean_label(r.label))), 0)
    rows = [(r, f) for r in following[:stop] if (f := _figure(table, r, end))]
    lines = [f for r, f in rows if r.label and not SUBTOTAL.match(clean_label(r.label))]
    parts = lines or [f for _, f in rows]
    return {"tax": _sum(f"sum of {len(parts)} tax rows", parts)} if parts else {}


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
    if kind == "pl" and (pbt := {**mapped, **forced}.get("pbt")):
        mapped = {**mapped, **_tax(table, end, pbt)}
    if kind == "bs":
        mapped = {**mapped, **_balance_sheet_extras(table, end, {**mapped, **forced})}
    if kind == "cf":
        mapped = {**mapped, **_term_deposits(table, end), **_exchange_bridge(table, end)}
    return {**mapped, **forced}
