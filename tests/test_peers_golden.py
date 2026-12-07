"""Peer headline figures, agreed to Screener.in except Waaree FY24, which was later restated."""

from datetime import date
from pathlib import Path

import pytest

from footnote.case import load_case
from footnote.filing import read_filing

CASE = Path(__file__).parents[1] / "cases/gensol/case.toml"
EXPECTED = {
    "kpi23": (109.63, 159.38, -309.43), "kpi24": (161.66, -57.49, -386.79),
    "waaree23": (55.33, 65.15, -65.96), "waaree24": (148.04, 126.80, -113.98),
    "zodiac23": (3.19, -23.15, -3.05), "zodiac24": (10.97, 15.97, -5.01),
    "sw23": (-1174.96, -1829.21, -11.78), "sw24": (-210.79, 538.40, -4.71),
}
ENTRIES = {e.path.stem: e for e in load_case(CASE).entries}


def test_every_peer_is_in_the_case_without_overrides():
    assert EXPECTED.keys() <= ENTRIES.keys()
    assert not any(e.overrides or e.pages for e in ENTRIES.values())


@pytest.mark.parametrize("name", EXPECTED)
def test_peer_figures(name):
    entry = ENTRIES[name]
    if not entry.path.exists():
        pytest.skip("filings are not redistributed; run footnote fetch")
    filing = read_filing(entry.path, basis=entry.basis)
    year = filing.years[date(2000 + int(name[-2:]), 3, 31)]
    found = tuple(year.get(k) for k in ("net_income", "cfo", "cfi"))
    assert found == pytest.approx(EXPECTED[name], abs=0.011)
    assert filing.checks and all(c.ok for year in filing.checks.values() for c in year)
