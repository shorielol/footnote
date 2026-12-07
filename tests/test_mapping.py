from datetime import date

import pytest

from footnote.extract import Cell, Column, Row, Table
from footnote.mapping import Override, clean_label, map_statement
from footnote.models import FootnoteError

END, PRI = date(2024, 3, 31), date(2023, 3, 31)


def table(*rows, page=9):
    """rows: (label, current, prior[, headings])"""
    built = []
    for label, cur, pri, *rest in rows:
        cells = tuple(Cell(str(v), float(v), e) for v, e in ((cur, END), (pri, PRI))
                      if v is not None)
        built.append(Row(label, cells, tuple(rest[0]) if rest else ()))
    return Table(page, (Column(END, 1.0), Column(PRI, 2.0)), tuple(built))


@pytest.mark.parametrize(
    ("raw", "clean"),
    [("(a) Property, plant and equipment", "property, plant and equipment"),
     ("XV Profit/(loss) for the period", "profit/(loss) for the period"),
     ("A. Cost of materials consumed", "cost of materials consumed"),
     ("(iii) Trade payables", "trade payables"), ("i. Goodwill", "goodwill"),
     ("Inventories", "inventories"), ("Current assets", "current assets")],
)
def test_clean_label(raw, clean):
    assert clean_label(raw) == clean


def test_figure_keeps_page_label_and_raw_text():
    f = map_statement("pl", table(("Revenue from operations", 963.1, 397.97)), END)["revenue"]
    assert (f.value, f.page, f.label, f.raw) == (963.1, 9, "Revenue from operations", "963.1")


def test_current_and_non_current_borrowings_are_separated_by_section():
    bs = map_statement("bs", table(
        ("(i) Borrowings", 857.95, 443.73, ["(1) Non-current liabilities", "(a) Financial"]),
        ("(i) Borrowings", 538.62, 79.84, ["(1) Non-current liabilities", "(2) Current liabilities",
                                          "(a) Financial liabilities"])), END)
    assert bs["lt_borrowings"].value == 857.95


def test_current_assets_are_summed_when_no_subtotal_is_printed():
    h = ["(1) Non-current assets", "(2) Current assets"]
    bs = map_statement("bs", table(("Goodwill", 5, 5, h[:1]), ("Inventories", 12.13, 10.32, h),
                                   ("Trade receivables", 227.8, 72.7, h),
                                   ("Total assets", 244.93, 88.02, h)), END)
    assert bs["current_assets"].value == pytest.approx(239.93)
    assert len(bs["current_assets"].parts) == 2


def test_printed_subtotal_wins_over_summing():
    h = ["Current assets"]
    bs = map_statement("bs", table(("Inventories", 12, 10, h), ("Total current assets", 12, 10, h),
                                   ), END)
    assert bs["current_assets"].parts == ()


def test_profit_before_minority_interest_is_preferred():
    pl = map_statement("pl", table(
        ("XV Profit/(loss) for the period before minority interest (xi +xiv)", 24.79, 11.12),
        ("XVII Profit/(loss) for the period (xv - xvi)", 24.91, 11.09)), END)
    assert pl["net_income"].value == 24.79


def test_two_different_candidates_are_refused():
    with pytest.raises(FootnoteError, match="ambiguous"):
        map_statement("pl", table(("Revenue from operations", 10, 9),
                                  ("Revenue from operations", 11, 9)), END)


def test_override_points_to_a_row_and_resolves_ambiguity():
    o = Override("revenue", 9, "Revenue from operations (net)", "gross line excluded")
    pl = map_statement("pl", table(("Revenue from operations (gross)", 10, 9),
                                   ("Revenue from operations (net)", 11, 9)), END, (o,))
    assert pl["revenue"].value == 11


def test_override_that_matches_nothing_is_refused():
    with pytest.raises(FootnoteError, match="override"):
        map_statement("pl", table(("Revenue from operations", 10, 9)), END,
                      (Override("revenue", 9, "Sales", "typo"),))


def test_several_overrides_for_one_field_are_added():
    o = (Override("direct_costs", 9, "Project costs", "site cost"),
         Override("direct_costs", 9, "Freight on projects", "site cost"))
    pl = map_statement("pl", table(("Project costs", 10, 9), ("Freight on projects", 3, 1)), END, o)
    assert pl["direct_costs"].value == 13


def test_term_deposits_are_summed_from_investing_section_only():
    inv = ["Cash flow from operating activities", "Cash flow from investing activities"]
    cf = map_statement("cf", table(
        ("Bank deposits under lien", -5, 0, inv[:1]),
        ("Fixed deposit with maturity more than 3 months", -156.74, 0, inv),
        ("Net cash flow (used in) investing activities (b)", -705.65, 0, inv)), END)
    assert cf["term_deposits"].value == pytest.approx(-156.74)
    assert cf["cfi"].value == pytest.approx(-705.65)


def test_total_outstanding_dues_is_a_payable_not_a_subtotal():
    h = ["(2) Current liabilities"]
    bs = map_statement("bs", table(("(i) Borrowings", 538.62, 79.84, h),
                                   ("(a) Total outstanding dues of micro", 4.09, 2.57, h),
                                   ("Total liabilities", 542.71, 82.41, h)), END)
    assert bs["current_liabilities"].value == pytest.approx(542.71)
