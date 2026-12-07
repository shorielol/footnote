"""Every expected number here was read off the rendered PDF page, separately from the parser."""

from datetime import date
from pathlib import Path

import pytest
from conftest import FY22_COMPARATIVE, FY23_AS_FILED

from footnote.filing import read_filing

FILINGS = Path(__file__).parents[1] / "cases/gensol/filings"
FY24 = dict(
    revenue=963.10, materials=145.29, stock_purchases=500.26, inventory_change=1.19,
    employee=40.86, finance_costs=108.15, depreciation=74.25, other_expenses=47.91, pbt=77.90,
    net_income=53.46, receivables=227.80, current_assets=1122.84, ppe=531.84, cwip=88.36,
    rou=113.70, total_assets=2327.80, reserves=287.84, total_equity=313.06, lt_borrowings=857.95,
    current_liabilities=828.13, cfo=-98.10, cfi=-666.68, cff=858.73, term_deposits=-0.18,
)
FY23_RESTATED = dict(revenue=397.97, net_income=23.33, total_assets=1065.80, cfo=115.04,
                     cfi=-705.65, cff=708.65, term_deposits=-156.74, receivables=72.70)

pytestmark = pytest.mark.skipif(not (FILINGS / "ar24.pdf").exists(),
                                reason="filings are not redistributed; run footnote fetch")


@pytest.fixture(scope="module")
def results_2023():
    return read_filing(FILINGS / "res23.pdf")


@pytest.fixture(scope="module")
def report_2024():
    return read_filing(FILINGS / "ar24.pdf")


def check(year, expected):
    wrong = {k: (year.get(k), v) for k, v in expected.items()
             if year.get(k) != pytest.approx(v, abs=0.011)}
    assert not wrong


def test_statement_pages_are_found(results_2023, report_2024):
    assert results_2023.pages == {"pl": 5, "bs": 6, "cf": 7}
    assert report_2024.pages == {"pl": 191, "bs": 190, "cf": 192}


def test_fy23_as_first_filed(results_2023):
    check(results_2023.years[date(2023, 3, 31)], FY23_AS_FILED)


def test_fy22_comparative(results_2023):
    check(results_2023.years[date(2022, 3, 31)], FY22_COMPARATIVE)


def test_fy24(report_2024):
    check(report_2024.years[date(2024, 3, 31)], FY24)


def test_fy23_as_restated(report_2024):
    check(report_2024.years[date(2023, 3, 31)], FY23_RESTATED)


def test_gaap_is_read_from_the_filing(results_2023, report_2024):
    assert results_2023.gaap == "Indian GAAP"
    assert report_2024.gaap == "Ind AS"
