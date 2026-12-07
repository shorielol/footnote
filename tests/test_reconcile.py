import pytest
from conftest import make_year

from footnote.models import FootnoteError
from footnote.reconcile import reconcile

GOOD = dict(
    materials=40.33, stock_purchases=220.79, inventory_change=36.46, employee=14.37,
    finance_costs=15.84, depreciation=11.35, other_expenses=23.58, total_expenses=362.73,
    pbt=34.62, cf_pbt=34.62, tax=9.83, net_income=24.79,
    total_assets=993.87, equity_and_liabilities=993.87,
    current_assets=478.45, non_current_assets=515.42,
    total_equity=209.97, non_current_liabilities=616.55, current_liabilities=167.34,
    cfo=58.89, cfi=-614.28, cff=673.42, net_change=118.04, cash_open=7.31, cash_close=125.35,
)


def test_consistent_year_passes_every_identity():
    checks = reconcile(make_year("FY23", GOOD))
    assert len(checks) == 8
    assert all(c.ok for c in checks)


@pytest.mark.parametrize("field", ["cfo", "total_assets", "employee", "pbt", "cash_close",
                                   "current_liabilities", "total_equity", "net_income"])
def test_one_wrong_figure_stops_the_run(field):
    with pytest.raises(FootnoteError, match="does not reconcile"):
        reconcile(make_year("FY23", {**GOOD, field: GOOD[field] + 1}))


def test_rounding_is_tolerated():
    reconcile(make_year("FY23", {**GOOD, "net_change": 118.02}))


def test_missing_total_is_a_failure_not_a_pass():
    with pytest.raises(FootnoteError, match="cannot check"):
        reconcile(make_year("FY23", {k: v for k, v in GOOD.items() if k != "net_change"}))


def test_exchange_difference_bridges_the_cash_flow():
    reconcile(make_year("FY24", {**GOOD, "fx_on_cash": -1.02, "net_change": 117.02,
                                 "cash_close": 124.33}))
