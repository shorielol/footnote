import pytest

from footnote.locate import gaap, locate, refuse_financial_companies
from footnote.models import FootnoteError

PL = "Revenue from operations Employee benefits expense Finance costs Total expenses"
BS = "Trade receivables Inventories Non-current assets Borrowings"
CF = "Operating activities Depreciation Profit before tax Working capital changes"
PAGES = ["cover", "index", BS, PL, CF, BS, PL, CF, BS]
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
    assert gaap(["nothing here"], [0]) == "not stated"


def test_company_with_one_set_of_accounts():
    headers = {0: "Balance Sheet", 1: "Statement of Profit and Loss", 2: "Cash Flow Statement"}
    assert locate([BS, PL, CF], headers.__getitem__, "only") == {"bs": 0, "pl": 1, "cf": 2}


def test_bank_without_a_company_style_balance_sheet_is_called_a_bank():
    pages = ["Audited under the Banking Regulation Act, 1949", "Capital and Liabilities Deposits"]
    with pytest.raises(FootnoteError, match="bank or lender"):
        locate(pages, lambda _: "Consolidated Balance Sheet")


def test_finance_company_is_called_a_lender():
    pages = ["prepared under Division III of Schedule III to the Companies Act, 2013"]
    with pytest.raises(FootnoteError, match="bank or lender"):
        locate(pages, lambda _: "Balance Sheet")
