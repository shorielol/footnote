from datetime import date

import pytest

from footnote.extract import Word, parse_amount, parse_header_date, read_table, unit_factor
from footnote.models import FootnoteError


def words(*lines):
    """Each line is (top, [(text, x0, x1), ...])."""
    return [Word(t, x0, x1, top) for top, items in lines for t, x0, x1 in items]


@pytest.mark.parametrize(
    ("raw", "value"),
    [("19,357", 19357), ("(4,962)", -4962), ("-614.28", -614.28), ("1,23,456.78", 123456.78),
     ("-", 0), ("–", 0), ("(0.00)", 0), ("0", 0)],
)
def test_parse_amount(raw, value):
    assert parse_amount(raw) == value


@pytest.mark.parametrize("raw", ["(a)", "31,", "V.", "(i)", "2(a)", "1,2", "12,34", "", "FY23"])
def test_text_is_not_an_amount(raw):
    assert parse_amount(raw) is None


@pytest.mark.parametrize(
    ("text", "expected"),
    [("31-Mar-23", date(2023, 3, 31)), ("March, 31 2022", date(2022, 3, 31)),
     ("As at March 31, 2024", date(2024, 3, 31)), ("31st March, 2023", date(2023, 3, 31)),
     ("April 1, 2022", date(2022, 4, 1)), ("31.03.2023", date(2023, 3, 31)),
     ("30-Sep-22", date(2022, 9, 30)), ("31 March 2024", date(2024, 3, 31)), ("Note No.", None)],
)
def test_parse_header_date(text, expected):
    assert parse_header_date(text) == expected


@pytest.mark.parametrize(
    ("text", "factor"),
    [("(Amount in Lakhs)", 0.01), ("( in Crores)", 1.0), ("₹ in Million", 0.1),
     ("(Rs. in lacs)", 0.01), ("(All amounts in ₹ crore, unless stated)", 1.0)],
)
def test_unit_factor(text, factor):
    assert unit_factor(text) == pytest.approx(factor)


def test_unknown_unit_is_refused():
    with pytest.raises(FootnoteError, match="unit"):
        unit_factor("Consolidated Balance Sheet")


HEADER = [
    (10, [("Consolidated", 48, 100), ("Balance", 102, 130), ("Sheet", 132, 160)]),
    (20, [("(in", 480, 490), ("Crores)", 492, 520)]),
    (30, [("Note", 300, 316), ("March", 345, 366), ("31,", 368, 376), ("2024", 377, 393),
          ("March", 419, 441), ("31,", 442, 450), ("2023", 452, 467)]),
]


def test_touching_fragments_are_one_number():
    t = read_table(words(*HEADER,
        (40, [("Reserves", 48, 90), ("1", 370, 374), ("9,357", 374, 393), ("3", 449, 453),
              (",485", 453, 467)]),
        (50, [("Total", 48, 70), ("20,578", 366, 393), ("4,579", 449, 467)])), page=1)
    assert [c.raw for c in t.rows[0].cells] == ["19,357", "3,485"]


def test_note_column_is_not_an_amount():
    t = read_table(words(*HEADER,
        (40, [("Goodwill", 48, 90), ("9", 306, 310), ("72.53", 376, 393), ("3.58", 453, 467)]),
        (50, [("Inventories", 48, 90), ("15", 305, 311), ("12.13", 376, 393),
              ("10.32", 452, 467)])), page=1)
    assert [c.end for c in t.columns] == [date(2024, 3, 31), date(2023, 3, 31)]
    assert t.rows[1].label == "Inventories"
    assert t.value(t.rows[1], date(2024, 3, 31)) == 12.13


def test_blank_cell_stays_blank_and_does_not_shift():
    t = read_table(words(*HEADER,
        (40, [("Acquired", 48, 90), ("3.74", 376, 393)]),
        (50, [("Goodwill", 48, 90), ("72.53", 376, 393), ("3.58", 453, 467)])), page=1)
    assert t.value(t.rows[0], date(2024, 3, 31)) == 3.74
    assert t.value(t.rows[0], date(2023, 3, 31)) is None


SIDE_BY_SIDE = [
    (10, [("Cash", 48, 70), ("Flow", 72, 90), ("(Lakhs)", 492, 535)]),
    (20, [("STANDALONE", 314, 360), ("CONSOLIDATED", 445, 499)]),
    (30, [("March", 277, 301), ("31", 303, 311), ("2023", 313, 329), ("March", 345, 369),
          ("31", 370, 379), ("2022", 380, 397), ("March", 412, 436), ("31", 438, 446),
          ("2023", 448, 464), ("March", 480, 504), ("31", 505, 514), ("2022", 515, 532)]),
    (40, [("CFO", 48, 70), ("6,460", 314, 333), ("(4,698)", 374, 402), ("5,889", 449, 468),
          ("(4,962)", 509, 537)]),
    (50, [("CFI", 48, 70), ("(61,737)", 305, 335), ("(6,494)", 374, 402), ("(61,428)", 440, 470),
          ("(6,001)", 509, 537)]),
]


def test_side_by_side_bases_are_kept_apart():
    w = words(*SIDE_BY_SIDE)
    con, sta = read_table(w, 7, "consolidated"), read_table(w, 7, "standalone")
    assert con.value(con.rows[0], date(2023, 3, 31)) == pytest.approx(58.89)
    assert sta.value(sta.rows[0], date(2023, 3, 31)) == pytest.approx(64.60)


def test_half_year_columns_are_ignored():
    t = read_table(words(
        (10, [("Consolidated", 200, 240), ("in", 500, 508), ("Lakhs", 510, 535)]),
        (20, [("for", 333, 342), ("the", 344, 354), ("six", 356, 364), ("month", 366, 386),
              ("ended", 388, 407), ("for", 463, 472), ("the", 474, 484), ("year", 485, 499),
              ("ended", 501, 520)]),
        (30, [("31-Mar-23", 312, 345), ("30-Sep-22", 362, 393), ("31-Mar-22", 409, 441),
              ("31-Mar-23", 457, 489), ("31-Mar-22", 505, 537)]),
        (40, [("Revenue", 93, 119), ("21,077", 322, 342), ("18,189", 370, 391),
              ("12,680", 418, 439), ("39,265", 467, 487), ("16,041", 515, 535)]),
        (50, [("Other", 93, 119), ("377", 331, 342), ("92", 383, 391), ("142", 428, 439),
              ("469", 476, 487), ("187", 524, 535)])), page=5)
    assert t.value(t.rows[0], date(2023, 3, 31)) == pytest.approx(392.65)
    assert t.value(t.rows[0], date(2022, 3, 31)) == pytest.approx(160.41)


def test_number_between_two_label_lines_takes_both():
    t = read_table(words(*HEADER,
        (40, [("Dues", 48, 70), ("of", 72, 80), ("micro", 82, 100)]),
        (46, [("258", 380, 393), ("441", 455, 467)]),
        (52, [("and", 48, 60), ("small", 62, 80)]),
        (62, [("Total", 48, 70), ("300", 380, 393), ("500", 455, 467)])), page=1)
    assert t.rows[0].label == "Dues of micro and small"


def test_table_without_dated_columns_is_refused():
    with pytest.raises(FootnoteError, match="date"):
        read_table(words((10, [("in", 1, 5), ("Lakhs", 6, 20)]),
                         (20, [("Revenue", 48, 90), ("10", 300, 310)]),
                         (30, [("Cost", 48, 90), ("12", 300, 310)])), page=1)
