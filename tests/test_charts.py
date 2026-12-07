from datetime import date

import pytest
from conftest import FY22_COMPARATIVE, FY23_AS_FILED, make_year

from footnote.charts import cash_rows, draw_cash, draw_peers, peer_rows
from footnote.flags import evaluate
from footnote.models import FootnoteError
from footnote.workbook import Scored


def scored(company, **changes):
    cur = make_year("FY23", {**FY23_AS_FILED, **changes})
    pri = make_year("FY22", FY22_COMPARATIVE)
    return Scored(company, date(2023, 5, 29), "https://example.com", "Indian GAAP", "", cur, pri,
                  tuple(evaluate(cur, pri)), (), ())


def texts(figure):
    return " ".join(t.get_text() for t in figure.findobj(lambda a: hasattr(a, "get_text")))


def test_cash_rows_are_the_filed_figures():
    assert cash_rows(scored("A")) == [("Net profit", pytest.approx(24.79)),
                                      ("Operating cash flow", pytest.approx(58.89)),
                                      ("Investing cash flow", pytest.approx(-614.28))]


def test_peer_rows_put_the_lead_company_first_then_sort_by_size():
    items = [scored("Lead"), scored("Small", cfi=-100.0), scored("Big", cfi=-400.0)]
    rows = peer_rows(items, "FY23", "accruals_full")
    assert [name for name, _ in rows] == ["Lead", "Big", "Small"]


def test_peer_rows_need_a_year_that_was_scored():
    with pytest.raises(FootnoteError, match="FY19"):
        peer_rows([scored("Lead")], "FY19", "accruals_full")


def test_charts_print_every_value_they_plot(tmp_path):
    items = [scored("Lead"), scored("Other", cfi=-100.0)]
    cash = draw_cash(items[:1], tmp_path / "cash.png")
    peers = draw_peers(items, "FY23", tmp_path / "peers.png")
    assert "614" in texts(cash) and "59" in texts(cash)
    assert "70.5%" in texts(peers) and "Other" in texts(peers)
    assert all((tmp_path / n).stat().st_size > 5000 for n in ("cash.png", "peers.png"))
