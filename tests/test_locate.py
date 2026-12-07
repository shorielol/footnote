import pytest

from footnote.locate import gaap, locate, refuse_financial_companies
from footnote.models import FootnoteError

PL = "Revenue from operations Employee benefits expense Finance costs Total expenses"
BS = "Trade receivables Current liabilities Non-current assets Borrowings"
CF = "Operating activities Investing activities Financing activities Profit before tax"
PAGES = ["cover", BS, PL, CF, BS, PL, CF, BS]
HEADERS = {
    2: "Standalone Balance Sheet", 3: "Standalone Statement of Profit and Loss",
    4: "Standalone Cash Flow", 5: "Consolidated Balance Sheet",
    6: "Consolidated Statement of Profit & Loss", 7: "Consolidated Statement of Cash Flows",
    8: "Notes to the Consolidated Financial Statements balance sheet",
}


def test_chosen_basis_is_located():
    assert locate(PAGES, HEADERS.__getitem__) == {"pl": 6, "bs": 5, "cf": 7}
    assert locate(PAGES, HEADERS.__getitem__, "standalone") == {"pl": 3, "bs": 2, "cf": 4}


def test_scanned_statements_are_reported_as_scans():
    with pytest.raises(FootnoteError, match="2 pages have no text layer"):
        locate(["", " ", "x" * 100], lambda _: "")


def test_bank_is_refused():
    with pytest.raises(FootnoteError, match="bank or lender"):
        refuse_financial_companies("I. INCOME Interest earned 13 Other income 14")


def test_gaap_not_stated_is_said_plainly():
    assert gaap(["nothing here"], [1]) == "not stated"
