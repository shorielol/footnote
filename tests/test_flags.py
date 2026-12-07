import pytest
from conftest import FY22_COMPARATIVE, FY23_AS_FILED, make_year

from footnote.flags import Level, divergence, evaluate, grade
from footnote.scores import Score


@pytest.mark.parametrize(
    ("key", "value", "level"),
    [
        ("beneish", -1.77, Level.RED), ("beneish", -1.78, Level.CLEAR),
        ("altman_z2", 1.09, Level.RED), ("altman_z2", 1.1, Level.AMBER),
        ("altman_z2", 2.6, Level.AMBER), ("altman_z2", 2.61, Level.CLEAR),
        ("altman_z", 1.80, Level.RED), ("altman_z", 2.99, Level.AMBER),
        ("accruals_full", 0.10, Level.CLEAR), ("accruals_full", 0.101, Level.AMBER),
        ("accruals_full", 0.251, Level.RED), ("accruals_cfo", -0.142, Level.AMBER),
    ],
)
def test_thresholds(key, value, level):
    assert grade(Score(key, value)).level is level


def test_withheld_score_is_not_a_pass():
    f = grade(Score("beneish", None, withheld="receivables not found"))
    assert f.level is Level.WITHHELD
    assert "receivables" in f.reason


def test_profit_with_negative_operating_cash_is_red(fy22):
    assert divergence(fy22, None).level is Level.RED


def test_gensol_fy23_passes_the_popular_check(fy23, fy22):
    assert divergence(fy23, fy22).level is Level.CLEAR


def test_weak_conversion_needs_two_years_for_amber():
    weak = make_year("A", {**FY23_AS_FILED, "net_income": 100.0, "cfo": 40.0})
    good = make_year("B", {**FY22_COMPARATIVE, "net_income": 100.0, "cfo": 90.0})
    assert divergence(weak, weak).level is Level.AMBER
    assert divergence(weak, good).level is Level.CLEAR


def test_loss_making_year_is_not_called_divergence():
    loss = make_year("A", {**FY23_AS_FILED, "net_income": -5.0, "cfo": -50.0})
    f = divergence(loss, None)
    assert f.level is Level.WITHHELD
    assert "loss" in f.reason


def test_evaluate_runs_every_check(fy23, fy22):
    keys = [f.key for f in evaluate(fy23, fy22)]
    assert keys == ["divergence", "accruals_cfo", "accruals_full", "accruals_ex_deposits",
                    "beneish", "altman_z2"]
