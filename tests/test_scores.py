import pytest
from conftest import FY22_COMPARATIVE, FY23_AS_FILED, make_year

from footnote import scores


def test_beneish_matches_hand_calculation(fy23, fy22):
    s = scores.beneish(fy23, fy22)
    assert s.value == pytest.approx(0.416, abs=0.002)
    assert s.parts["AQI"] == pytest.approx(5.887, abs=0.01)
    assert s.parts["SGI"] == pytest.approx(2.448, abs=0.001)
    assert s.parts["TATA"] == pytest.approx(-0.0343, abs=0.0001)


def test_beneish_all_neutral_indices_give_published_constant_sum():
    same = make_year("X", {**FY23_AS_FILED, "cfo": FY23_AS_FILED["net_income"]})
    # Every index is 1 and accruals are 0: -4.84 + .920+.528+.404+.892+.115-.172-.327
    assert scores.beneish(same, same).value == pytest.approx(-2.48, abs=1e-9)


def test_beneish_is_withheld_when_a_line_is_missing(fy22):
    values = {k: v for k, v in FY23_AS_FILED.items() if k != "receivables"}
    s = scores.beneish(make_year("FY23", values), fy22)
    assert s.value is None
    assert "receivables" in s.withheld


def test_beneish_is_withheld_on_zero_denominator(fy23):
    prior = make_year("FY22", {**FY22_COMPARATIVE, "receivables": 0.0})
    s = scores.beneish(fy23, prior)
    assert s.value is None
    assert "DSRI" in s.withheld


def test_beneish_is_withheld_when_gross_margin_is_negative(fy23):
    prior = make_year("FY22", {**FY22_COMPARATIVE, "materials": 500.0})
    s = scores.beneish(fy23, prior)
    assert s.value is None
    assert "GMI" in s.withheld


def test_accrual_ratios_match_hand_calculation(fy23, fy22):
    assert scores.accruals_cfo(fy23, fy22).value == pytest.approx(-0.0568, abs=1e-4)
    assert scores.accruals_full(fy23, fy22).value == pytest.approx(0.9658, abs=1e-4)
    assert scores.accruals_ex_deposits(fy23, fy22).value == pytest.approx(0.7049, abs=1e-4)


def test_ex_deposit_ratio_equals_full_ratio_when_no_deposit_line_exists(fy22):
    cur = make_year("FY23", {k: v for k, v in FY23_AS_FILED.items() if k != "term_deposits"})
    full, ex = scores.accruals_full(cur, fy22), scores.accruals_ex_deposits(cur, fy22)
    assert ex.value == full.value


def test_altman_double_prime_matches_hand_calculation(fy23):
    s = scores.altman_z2(fy23)
    # X1 .3130, X2 .1984, X3 .0508, X4 .2679
    assert s.value == pytest.approx(3.323, abs=0.002)


def test_altman_prefers_retained_earnings_over_total_reserves():
    lower = scores.altman_z2(make_year("FY23", {**FY23_AS_FILED, "retained_earnings": 40.0}))
    upper = scores.altman_z2(make_year("FY23", FY23_AS_FILED))
    assert lower.value < upper.value
    assert "upper bound" in upper.note
    assert lower.note == ""


def test_altman_original_needs_market_value(fy23):
    assert scores.altman_z(fy23, market_cap=None).value is None
    liabilities = 993.87 - 209.97
    s = scores.altman_z(fy23, market_cap=1000.0)
    expected = (1.2 * (478.45 - 167.34) + 1.4 * 197.17 + 3.3 * (34.62 + 15.84) + 392.65) / 993.87
    assert s.value == pytest.approx(expected + 0.6 * 1000 / liabilities)
