"""Excel output. Scores are live formulas, so a reader can retrace or change any of them."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter as letter
from openpyxl.worksheet.worksheet import Worksheet

from .flags import Flag, Level
from .mapping import Override
from .models import Year
from .reconcile import Check
from .scores import BENEISH_CONSTANT, BENEISH_WEIGHTS, Z2_WEIGHTS

FONT = "Arial"
INPUT, LINK, PLAIN = "0000FF", "008000", "000000"
FILLS = {Level.RED: "F4C7C3", Level.AMBER: "FCE8B2", Level.CLEAR: "D9EAD3",
         Level.WITHHELD: "E0E0E0"}
MONEY = "#,##0.00;(#,##0.00);-"

FIELDS: tuple[tuple[str, str], ...] = (
    ("revenue", "Revenue from operations"), ("materials", "Cost of materials / services"),
    ("stock_purchases", "Purchases of stock-in-trade"),
    ("inventory_change", "Changes in inventories"), ("direct_costs", "Direct project costs"),
    ("employee", "Employee benefits"), ("finance_costs", "Finance costs"),
    ("depreciation", "Depreciation and amortisation"), ("other_expenses", "Other expenses"),
    ("pbt", "Profit before tax"), ("net_income", "Profit for the year, before minority interest"),
    ("receivables", "Trade receivables"), ("current_assets", "Total current assets"),
    ("ppe", "Property, plant and equipment"), ("cwip", "Capital work-in-progress"),
    ("rou", "Right-of-use assets"), ("total_assets", "Total assets"),
    ("reserves", "Other equity / reserves"), ("retained_earnings", "Retained earnings"),
    ("total_equity", "Total equity"), ("lt_borrowings", "Non-current borrowings"),
    ("current_liabilities", "Total current liabilities"), ("cfo", "Cash flow from operations"),
    ("cfi", "Cash flow from investing"), ("cff", "Cash flow from financing"),
    ("term_deposits", "of which: moved into term deposits"),
)
FIRST_ROW = 4
ROW = {field: FIRST_ROW + i for i, (field, _) in enumerate(FIELDS)}
CHECK_NAMES = {
    "divergence": "Profit vs operating cash", "accruals_cfo": "CFO-only accruals",
    "accruals_full": "Full Sloan ratio",
    "accruals_ex_deposits": "Full Sloan, term deposits excluded",
    "beneish": "Beneish M-Score", "altman_z2": "Altman Z''", "altman_z": "Altman Z (1968)",
}


@dataclass(frozen=True)
class Scored:
    company: str
    published: date
    url: str
    gaap: str
    note: str
    current: Year
    prior: Year
    flags: tuple[Flag, ...]
    checks: tuple[Check, ...]
    overrides: tuple[Override, ...]


def _put(sheet: Worksheet, row: int, column: int, value: object, *, bold: bool = False,
         colour: str = PLAIN, number_format: str | None = None, fill: str | None = None,
         literal: bool = False) -> None:
    cell = sheet.cell(row, column, value)
    if literal and isinstance(value, str):
        cell.data_type = "s"  # text out of a PDF must never run as a formula
    cell.font = Font(name=FONT, size=10, bold=bold, color=colour)
    cell.alignment = Alignment(vertical="top", wrap_text=isinstance(value, str)
                               and not value.startswith("="))
    if number_format:
        cell.number_format = number_format
    if fill:
        cell.fill = PatternFill("solid", start_color=fill)


def _widths(sheet: Worksheet, *widths: float) -> None:
    for i, width in enumerate(widths, start=1):
        sheet.column_dimensions[letter(i)].width = width


def _summary(sheet: Worksheet, items: Sequence[Scored]) -> None:
    _put(sheet, 1, 1, "Red-flag summary (a flag is a reason to read the notes, not proof)",
         bold=True)
    heads = ["Company", "Year", "First public", "Accounting basis", *list(CHECK_NAMES.values())[:6]]
    for c, head in enumerate(heads, start=1):
        _put(sheet, 3, c, head, bold=True)
    for r, item in enumerate(items, start=4):
        _put(sheet, r, 1, item.company)
        _put(sheet, r, 2, item.current.label)
        _put(sheet, r, 3, item.published, number_format="d mmm yyyy")
        _put(sheet, r, 4, item.gaap)
        for c, flag in enumerate(item.flags, start=5):
            _put(sheet, r, c, f"{flag.level.value.upper()}: {flag.reason}", fill=FILLS[flag.level])
    _widths(sheet, 24, 8, 13, 14, *[27] * 6)
    sheet.freeze_panes = "C4"


def _inputs(sheet: Worksheet, items: Sequence[Scored]) -> None:
    _put(sheet, 1, 1, "Figures as printed in each filing, Rs crore. Blue = read from the PDF; "
                      "see Trace for the page.", bold=True)
    for i, item in enumerate(items):
        for offset, year in enumerate((item.current, item.prior)):
            column = 2 + 2 * i + offset
            _put(sheet, 2, column, item.company, bold=True)
            _put(sheet, 3, column, year.label + ("" if offset == 0 else " (comparative)"),
                 bold=True)
            for field, _ in FIELDS:
                if year.has(field):
                    _put(sheet, ROW[field], column, round(year.get(field), 4), colour=INPUT,
                         number_format=MONEY)
    for field, name in FIELDS:
        _put(sheet, ROW[field], 1, name)
    _widths(sheet, 44, *[16] * (2 * len(items)))
    sheet.freeze_panes = "B4"


def _formulas(cur: str, pri: str, rows: dict[str, int]) -> dict[str, str]:
    """Formula text for one company-year. `cur` and `pri` are Inputs columns."""
    def at(field: str, column: str = cur) -> str:
        return f"Inputs!{column}{ROW[field]}"

    def cost(c: str) -> str:
        return "SUM(" + ",".join(at(f, c) for f in (
            "materials", "stock_purchases", "inventory_change", "direct_costs")) + ")"

    def fixed(c: str) -> str:
        return f"SUM({at('ppe', c)},{at('cwip', c)},{at('rou', c)})"

    def margin(c: str) -> str:
        return f"(({at('revenue', c)}-{cost(c)})/{at('revenue', c)})"

    def soft(c: str) -> str:
        return f"(1-({at('current_assets', c)}+{fixed(c)})/{at('total_assets', c)})"

    def wear(c: str) -> str:
        return f"({at('depreciation', c)}/({at('depreciation', c)}+{fixed(c)}))"

    def overhead(c: str) -> str:
        return f"(({at('employee', c)}+{at('other_expenses', c)})/{at('revenue', c)})"

    def debt(c: str) -> str:
        owed = f"{at('lt_borrowings', c)}+{at('current_liabilities', c)}"
        return f"(({owed})/{at('total_assets', c)})"

    def own(name: str, column: str) -> str:
        return f"{column}{rows[name]}"

    average = f"AVERAGE({at('total_assets')},{at('total_assets', pri)})"
    retained = f'IF({at("retained_earnings")}="",{at("reserves")},{at("retained_earnings")})'
    return {
        "CFO-only accruals": f"=({at('net_income')}-{at('cfo')})/{average}",
        "Full Sloan ratio": f"=({at('net_income')}-{at('cfo')}-{at('cfi')})/{average}",
        "Full Sloan, term deposits excluded":
            f"=({at('net_income')}-{at('cfo')}-({at('cfi')}-N({at('term_deposits')})))/{average}",
        "DSRI": f"=({at('receivables')}/{at('revenue')})/({at('receivables', pri)}/"
                f"{at('revenue', pri)})",
        "GMI": f"={margin(pri)}/{margin(cur)}",
        "AQI": f"={soft(cur)}/{soft(pri)}",
        "SGI": f"={at('revenue')}/{at('revenue', pri)}",
        "DEPI": f"={wear(pri)}/{wear(cur)}",
        "SGAI": f"={overhead(cur)}/{overhead(pri)}",
        "TATA": f"=({at('net_income')}-{at('cfo')})/{at('total_assets')}",
        "LVGI": f"={debt(cur)}/{debt(pri)}",
        "X1": f"=({at('current_assets')}-{at('current_liabilities')})/{at('total_assets')}",
        "X2": f"={retained}/{at('total_assets')}",
        "X3": f"=({at('pbt')}+{at('finance_costs')})/{at('total_assets')}",
        "X4": f"={at('total_equity')}/({at('total_assets')}-{at('total_equity')})",
    }


LAYOUT: tuple[tuple[str, str], ...] = (
    ("CFO-only accruals", "(profit - CFO) / average assets"),
    ("Full Sloan ratio", "(profit - CFO - CFI) / average assets"),
    ("Full Sloan, term deposits excluded", "as above, ignoring cash moved into term deposits"),
    ("DSRI", "receivables / sales, against last year"),
    ("GMI", "last year's gross margin / this year's"),
    ("AQI", "share of assets that are neither current nor fixed, against last year"),
    ("SGI", "sales / last year's sales"),
    ("DEPI", "last year's depreciation rate / this year's"),
    ("SGAI", "(employee + other expenses) / sales, against last year"),
    ("TATA", "(profit - CFO) / total assets"),
    ("LVGI", "(non-current borrowings + current liabilities) / assets, against last year"),
    ("Beneish M-Score", "constant plus weighted sum of the eight indices; flag above -1.78"),
    ("M-Score if sales and asset mix were flat", "same score with SGI and AQI set to 1"),
    ("X1", "working capital / assets"),
    ("X2", "retained earnings / assets; total reserves where not available, an upper bound"),
    ("X3", "(profit before tax + finance costs) / assets"),
    ("X4", "book equity / liabilities"),
    ("Altman Z''", "weighted sum of X1 to X4; distress below 1.1, safe above 2.6"),
)
WEIGHTS = {**BENEISH_WEIGHTS, **Z2_WEIGHTS}
GROUPS = {
    "accruals_cfo": ("CFO-only accruals",), "accruals_full": ("Full Sloan ratio",),
    "accruals_ex_deposits": ("Full Sloan, term deposits excluded",),
    "beneish": (*BENEISH_WEIGHTS, "Beneish M-Score", "M-Score if sales and asset mix were flat"),
    "altman_z2": (*Z2_WEIGHTS, "Altman Z''"),
}


def _scores(sheet: Worksheet, items: Sequence[Scored]) -> None:
    rows = {name: i for i, (name, _) in enumerate(LAYOUT, start=4)}
    first = 2
    weight, meaning = first + len(items), first + len(items) + 1
    _put(sheet, 1, 1, "Every score is a live formula on the Inputs sheet", bold=True)
    _put(sheet, 3, weight, "Weight", bold=True)
    _put(sheet, 3, meaning, "Meaning", bold=True)
    constant = rows["Beneish M-Score"]
    for name, text in LAYOUT:
        _put(sheet, rows[name], 1, name, bold=name not in WEIGHTS)
        _put(sheet, rows[name], meaning, text)
        if name in WEIGHTS:
            _put(sheet, rows[name], weight, WEIGHTS[name], colour=INPUT, number_format="0.000")
    _put(sheet, constant, weight, BENEISH_CONSTANT, colour=INPUT, number_format="0.000")
    w = letter(weight)

    for i, item in enumerate(items):
        column, c = first + i, letter(first + i)
        cells = _formulas(letter(2 + 2 * i), letter(3 + 2 * i), rows)
        m = [rows[k] for k in BENEISH_WEIGHTS]
        z = [rows[k] for k in Z2_WEIGHTS]
        cells["Beneish M-Score"] = (f"=${w}${constant}+SUMPRODUCT({c}{m[0]}:{c}{m[-1]},"
                                    f"${w}${m[0]}:${w}${m[-1]})")
        cells["M-Score if sales and asset mix were flat"] = (
            f"={c}{constant}-({c}{rows['SGI']}-1)*${w}${rows['SGI']}"
            f"-({c}{rows['AQI']}-1)*${w}${rows['AQI']}")
        cells["Altman Z''"] = f"=SUMPRODUCT({c}{z[0]}:{c}{z[-1]},${w}${z[0]}:${w}${z[-1]})"
        for flag in item.flags:
            if flag.level is Level.WITHHELD:
                for name in GROUPS.get(flag.key, ()):
                    cells[name] = f"withheld: {flag.reason}"
        _put(sheet, 2, column, item.company, bold=True)
        _put(sheet, 3, column, item.current.label, bold=True)
        for name, formula in cells.items():
            percent = name in ("CFO-only accruals", "Full Sloan ratio",
                               "Full Sloan, term deposits excluded")
            _put(sheet, rows[name], column, formula, bold=name not in WEIGHTS, colour=LINK
                 if "Inputs!" in formula else PLAIN, number_format="0.0%" if percent else "0.000")
    _widths(sheet, 40, *[16] * len(items), 10, 70)
    sheet.freeze_panes = "B4"


def _trace(sheet: Worksheet, items: Sequence[Scored]) -> None:
    for c, head in enumerate(("Company", "Filing year", "Figure for", "Field", "Rs crore",
                              "PDF page", "Row label as printed", "Amount as printed"), start=1):
        _put(sheet, 1, c, head, bold=True)
    names, r = dict(FIELDS), 2
    for item in items:
        for year in (item.current, item.prior):
            for field, figure in year.figures.items():
                values = (item.company, item.current.label, year.label, names.get(field, field),
                          round(figure.value, 4), figure.page, figure.label, figure.raw)
                for c, value in enumerate(values, start=1):
                    _put(sheet, r, c, value, number_format=MONEY if c == 5 else None, literal=True)
                r += 1
    _widths(sheet, 24, 11, 11, 34, 13, 9, 60, 40)
    sheet.freeze_panes = "A2"
    sheet.auto_filter.ref = sheet.dimensions


def _sources(sheet: Worksheet, items: Sequence[Scored]) -> None:
    heads = ("Company", "Year", "First public", "Basis", "Source", "Note", "Identities that tie",
             "Manual row choices")
    for c, head in enumerate(heads, start=1):
        _put(sheet, 1, c, head, bold=True)
    for r, item in enumerate(items, start=2):
        ties = "\n".join(f"{k.name}: {k.left:,.2f} = {k.right:,.2f}" for k in item.checks)
        chosen = "\n".join(f"{o.field}: p.{o.page} '{o.label}' ({o.reason})"
                           for o in item.overrides) or "none"
        values = (item.company, item.current.label, item.published, item.gaap, item.url,
                  item.note, ties, chosen)
        for c, value in enumerate(values, start=1):
            _put(sheet, r, c, value, number_format="d mmm yyyy" if c == 3 else None)
    _widths(sheet, 24, 8, 13, 14, 50, 44, 66, 60)


def write_workbook(items: Sequence[Scored], path: Path) -> None:
    book = Workbook()
    summary = book.active
    summary.title = "Summary"
    _summary(summary, items)
    for title, build in (("Scores", _scores), ("Inputs", _inputs), ("Trace", _trace),
                         ("Sources", _sources)):
        build(book.create_sheet(title), items)
    path.parent.mkdir(parents=True, exist_ok=True)
    book.save(path)
