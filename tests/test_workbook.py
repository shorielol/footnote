import shutil
import subprocess
from datetime import date
from pathlib import Path

import pytest
from conftest import FY22_COMPARATIVE, FY23_AS_FILED, make_year
from openpyxl import load_workbook

from footnote.flags import evaluate
from footnote.workbook import Scored, write_workbook

SOFFICE = shutil.which("soffice") or "/Applications/LibreOffice.app/Contents/MacOS/soffice"


def scored(values=FY23_AS_FILED, company="Gensol"):
    cur, pri = make_year("FY23", values), make_year("FY22", FY22_COMPARATIVE)
    return Scored(company, date(2023, 5, 29), "https://example.test", "Indian GAAP", "",
                  cur, pri, tuple(evaluate(cur, pri)), (), ())


def rows(sheet):
    return {r[0].value: [c.value for c in r[1:]] for r in sheet.iter_rows() if r[0].value}


def test_scores_are_live_formulas_not_pasted_values(tmp_path):
    write_workbook([scored()], tmp_path / "w.xlsx")
    sheet = rows(load_workbook(tmp_path / "w.xlsx")["Scores"])
    for name in ("Beneish M-Score", "Altman Z''", "Full Sloan ratio", "DSRI", "AQI"):
        assert str(sheet[name][0]).startswith("=")


def test_every_figure_is_traced_to_a_page(tmp_path):
    write_workbook([scored()], tmp_path / "w.xlsx")
    trace = list(load_workbook(tmp_path / "w.xlsx")["Trace"].iter_rows(min_row=2, values_only=True))
    assert len(trace) == len(FY23_AS_FILED) + len(FY22_COMPARATIVE)
    assert all(row[5] == 1 for row in trace)


def test_withheld_score_shows_the_reason(tmp_path):
    values = {k: v for k, v in FY23_AS_FILED.items() if k != "receivables"}
    write_workbook([scored(values)], tmp_path / "w.xlsx")
    sheet = rows(load_workbook(tmp_path / "w.xlsx")["Scores"])
    assert "withheld" in sheet["Beneish M-Score"][0]
    assert "receivables" in sheet["Beneish M-Score"][0]


@pytest.mark.skipif(not Path(SOFFICE).exists(), reason="LibreOffice is not installed")
def test_spreadsheet_agrees_with_python_to_four_decimals(tmp_path):
    item = scored()
    write_workbook([item, scored(company="Second")], tmp_path / "w.xlsx")
    subprocess.run([SOFFICE, "--headless", f"-env:UserInstallation=file://{tmp_path}/lo",
                    "--convert-to", "xlsx", "--outdir", str(tmp_path / "out"),
                    str(tmp_path / "w.xlsx")], check=True, capture_output=True, timeout=120)
    sheet = rows(load_workbook(tmp_path / "out/w.xlsx", data_only=True)["Scores"])
    names = {"beneish": "Beneish M-Score", "altman_z2": "Altman Z''",
             "accruals_cfo": "CFO-only accruals", "accruals_full": "Full Sloan ratio",
             "accruals_ex_deposits": "Full Sloan, term deposits excluded"}
    for flag in item.flags:
        if flag.score:
            for column in (0, 1):
                assert sheet[names[flag.key]][column] == pytest.approx(flag.score.value, abs=1e-4)


def test_text_from_a_pdf_never_becomes_a_formula(tmp_path):
    from dataclasses import replace

    from footnote.models import Figure, Year
    item = scored()
    evil = Year("FY23", {**item.current.figures,
                         "cfo": Figure(58.89, 1, '=HYPERLINK("x")', "=1+1")})
    write_workbook([replace(item, current=evil)], tmp_path / "w.xlsx")
    trace = load_workbook(tmp_path / "w.xlsx")["Trace"]
    cells = [c for row in trace.iter_rows() for c in row if str(c.value).startswith("=")]
    assert len(cells) == 2
    assert all(c.data_type == "s" for c in cells)
