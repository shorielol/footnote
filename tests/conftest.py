import pytest

from footnote.models import Figure, Year

# Gensol consolidated, Rs crore, read from the results filed 29 May 2023 (PDF pages 5-7),
# separately from the parser.
FY23_AS_FILED = dict(
    revenue=392.65, materials=40.33, stock_purchases=220.79, inventory_change=36.46,
    employee=14.37, finance_costs=15.84, depreciation=11.35, other_expenses=23.58,
    pbt=34.62, net_income=24.79, receivables=73.14, current_assets=478.45, ppe=215.23,
    cwip=35.55, total_assets=993.87, reserves=197.17, total_equity=209.97,
    lt_borrowings=447.40, current_liabilities=167.34, cfo=58.89, cfi=-614.28, cff=673.42,
    term_deposits=-156.74,
)
FY22_COMPARATIVE = dict(
    revenue=160.41, materials=22.52, stock_purchases=135.48, inventory_change=-35.97,
    employee=11.48, finance_costs=5.22, depreciation=1.31, other_expenses=7.87,
    pbt=14.37, net_income=11.12, receivables=35.24, current_assets=142.88, ppe=55.34,
    total_assets=207.61, reserves=35.51, total_equity=46.49,
    lt_borrowings=39.34, current_liabilities=74.07, cfo=-49.62, cfi=-60.01, cff=109.01,
    term_deposits=-2.82,
)


def make_year(label: str, values: dict[str, float]) -> Year:
    return Year(label, {k: Figure(v, page=1, label=k, raw=str(v)) for k, v in values.items()})


@pytest.fixture
def fy23() -> Year:
    return make_year("FY23", FY23_AS_FILED)


@pytest.fixture
def fy22() -> Year:
    return make_year("FY22", FY22_COMPARATIVE)
