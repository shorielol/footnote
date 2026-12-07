"""Layouts met in real peer filings. Each test is one way a filing broke the first version."""

from datetime import date

import pytest
from test_extract import HEADER, words
from test_mapping import END, table

from footnote.extract import Word, read_continuation, read_table
from footnote.mapping import map_statement
from footnote.pages import View, has_unmapped_glyphs, split_label

FY24, FY23 = date(2024, 3, 31), date(2023, 3, 31)


def test_statement_continues_on_the_next_page_with_the_same_columns():
    first = read_table(words(*HEADER,
        (40, [("Current", 48, 80), ("liabilities", 82, 120)]),
        (50, [("Borrowings", 48, 90), ("21", 306, 312), ("10.00", 376, 393), ("8.00", 452, 467)]),
        (60, [("Provisions", 48, 90), ("22", 306, 312), ("1.00", 376, 393),
              ("2.00", 452, 467)])), 5)
    both = read_continuation(first, words(
        (20, [("Other", 48, 70), ("23", 306, 312), ("3.00", 376, 393), ("4.00", 452, 467)])), 6)
    assert [r.label for r in both.rows] == ["Borrowings", "Provisions", "Other"]
    assert both.rows[2].page == 6
    assert both.rows[2].headings == ("Current liabilities",)
    assert map_statement("bs", both, FY24)["current_liabilities"].value == 14


def test_column_dates_staggered_over_two_lines():
    t = read_table(words(
        (5, [("31ST", 200, 220), ("MARCH", 222, 250), ("2024", 252, 270)]),
        (15, [("(Amount", 300, 330), ("in", 332, 338), ("Lakhs)", 340, 365)]),
        (25, [("31st", 360, 375), ("March,", 377, 400), ("2024", 402, 420)]),
        (32, [("Ended", 470, 495)]),
        (40, [("31st", 460, 475), ("March,", 477, 500), ("2023", 502, 520)]),
        (50, [("Revenue", 48, 90), ("22,006.11", 380, 420), ("13,765.92", 480, 520)]),
        (60, [("Other", 48, 90), ("96.62", 395, 420), ("83.70", 495, 520)])), 1, "only")
    assert t.value(t.rows[0], FY24) == pytest.approx(220.0611)
    assert t.value(t.rows[0], FY23) == pytest.approx(137.6592)


def test_receivables_parked_in_non_current_assets_still_count():
    bs = map_statement("bs", table(
        ("Trade receivables", 8.05, 0, ["Non-Current Assets"]),
        ("Trade Receivables", 41.39, 30.38, ["Non-Current Assets", "Current Assets"])), END)
    assert bs["receivables"].value == pytest.approx(49.44)
    assert len(bs["receivables"].parts) == 2


def test_exchange_line_inside_operating_cash_is_not_a_bridge():
    cf = map_statement("cf", table(
        ("Effects of exchange differences on translation of assets", 5.74, 9.89),
        ("Net cash flows (used in) operating activities (A)", -1829.21, -1689.76),
        ("Net cash flows from financing activities (C)", 1000, 900)), END)
    assert "fx_on_cash" not in cf


def test_exchange_line_after_financing_is_a_bridge():
    cf = map_statement("cf", table(
        ("Net cash flows from financing activities (C)", 1000, 900),
        ("Exchange difference arising on conversion", -1.02, 0)), END)
    assert cf["fx_on_cash"].value == -1.02


def test_change_in_working_capital_is_not_change_in_cash():
    cf = map_statement("cf", table(
        ("Net change in working capital", -708.01, -994.31),
        ("Net (decrease) / increase in cash and cash equivalents", -200, 237.69)), END)
    assert cf["net_change"].value == -200


@pytest.mark.parametrize(
    ("label", "field"),
    [("Cost of EPC Contracts", "direct_costs"), ("Direct project costs", "direct_costs"),
     ("Cost of construction materials, stores and spare parts", "materials"),
     ("Cost of Material Consumed", "materials"),
     ("VII. Profit/(loss) after exceptions items and tax (V-VI)", "pbt"),
     ("V Consolidated (loss) before income tax (III-IV)", "pbt"),
     ("VII Consolidated (loss) for the year after income tax (V-VI)", "net_income"),
     ("Profit After Tax for the Period", "net_income"), ("Profit after Tax (III)", "net_income")],
)
def test_wording_found_in_peer_filings(label, field):
    assert map_statement("pl", table((label, 5, 4)), END)[field].value == 5


def test_profit_before_exceptional_items_is_not_profit_before_tax():
    pl = map_statement("pl", table(("Profit before exceptional items and tax", 9, 8),
                                   ("Profit before tax", 7, 6)), END)
    assert pl["pbt"].value == 7


def test_unmapped_glyphs_are_recognised():
    assert has_unmapped_glyphs([Word("(cid:0)e(cid:0)e", 0, 1, 1)])
    assert not has_unmapped_glyphs([Word("Employee", 0, 1, 1)])


def test_two_page_spread_is_addressed_by_side():
    assert split_label("75R") == (75, "R")
    assert split_label(75) == (75, None)
    assert View(75, "L").label == "75L"
    assert View(75, None).label == 75


def test_movement_in_currency_translation_is_a_bridge():
    cf = map_statement("cf", table(
        ("Net cash flows generated from financing activities (C)", 1431.26, 978.14),
        ("Net movement in currency translation (D)", 0.12, 0.27),
        ("Net (decrease) / increase in cash and cash equivalents (A+B+C+D)", -409.61, 237.69),
        ("Foreign currency balances", 9, 9)), END)
    assert cf["fx_on_cash"].value == 0.12


def test_closing_cash_named_by_date():
    cf = map_statement("cf", table(("Cash and Cash Equivalents at the Beginning", 164.45, 27.38),
                                   ("Cash and Cash Equivalents at 31st March 2023", 43.19, 164.45)),
                       END)
    assert (cf["cash_open"].value, cf["cash_close"].value) == (164.45, 43.19)


def test_numbers_set_well_to_the_right_of_their_date():
    t = read_table(words(
        (10, [("in", 480, 486), ("Lakhs", 488, 510)]),
        (20, [("31st", 345, 363), ("March", 366, 392), ("2024", 394, 415),
              ("31st", 471, 489), ("March", 492, 518), ("2023", 521, 542)]),
        (30, [("Profit", 57, 97), ("1,473.71", 413, 447), ("438.20", 523, 550)]),
        (40, [("Depreciation", 57, 97), ("78.12", 425, 447), ("77.38", 528, 550)])), 89, "only")
    assert [c.end for c in t.columns] == [FY24, FY23]
    assert t.value(t.rows[0], FY24) == pytest.approx(14.7371)
