"""A filing whose statements do not add up must never be scored."""

import pytest
from reportlab.pdfgen.canvas import Canvas

from footnote.cli import main
from footnote.filing import read_filing
from footnote.models import FootnoteError

PL = [("Revenue from operations", 1000, 800), ("Other income", 10, 5), ("Total income", 1010, 805),
      ("Cost of materials consumed", 500, 400), ("Employee benefits expense", 100, 90),
      ("Finance costs", 50, 40), ("Depreciation and amortisation expense", 60, 50),
      ("Other expenses", 100, 85), ("Total expenses", 810, 665),
      ("Profit before tax", 200, 140), ("Current tax", 45, 30), ("Deferred tax", 5, 5),
      ("Total tax expense", 50, 35),
      ("Profit for the year", 150, 105)]
BS = [("Non-current assets", None, None), ("Property, plant and equipment", 700, 500),
      ("Total non-current assets", 700, 500),
      ("Current assets", None, None), ("Inventories", 100, 90), ("Trade receivables", 200, 150),
      ("Cash and cash equivalents", 80, 60), ("Total current assets", 380, 300),
      ("Total assets", 1080, 800), ("Equity", None, None),
      ("Equity share capital", 100, 100), ("Other equity", 450, 300),
      ("Total equity", 550, 400), ("Non-current liabilities", None, None),
      ("Borrowings", 300, 200),
      ("Total non-current liabilities", 300, 200), ("Current liabilities", None, None),
      ("Trade payables", 230, 200),
      ("Total current liabilities", 230, 200), ("Total equity and liabilities", 1080, 800)]
CF = [("Profit before tax", 200, 140), ("Depreciation", 60, 50),
      ("Working capital changes", -80, -70), ("Net cash flow from operating activities", 180, 120),
      ("Net cash flow used in investing activities", -260, -150),
      ("Net cash flow from financing activities", 100, 40),
      ("Net increase in cash and cash equivalents", 20, 10),
      ("Cash and cash equivalents at the beginning of the year", 60, 50),
      ("Cash and cash equivalents at the end of the year", 80, 60)]
TITLES = ("Consolidated Statement of Profit and Loss", "Consolidated Balance Sheet",
          "Consolidated Statement of Cash Flows")


def write_filing(path, change=()):
    changes = dict(change)
    canvas = Canvas(str(path), pagesize=(595, 842))
    for title, rows in zip(TITLES, (PL, BS, CF), strict=True):
        canvas.setFont("Helvetica", 10)
        canvas.drawString(50, 800, title)
        canvas.drawString(50, 785, "prepared under Ind AS (Rs in crore)")
        canvas.drawString(50, 765, "Particulars")
        canvas.drawRightString(440, 765, "31 March 2023")
        canvas.drawRightString(540, 765, "31 March 2022")
        for i, (label, cur, pri) in enumerate(rows):
            cur = changes.get(label, cur)
            canvas.drawString(50, 745 - 16 * i, label)
            for x, v in ((440, cur), (540, pri)) if pri is not None else ():
                canvas.drawRightString(x, 745 - 16 * i, f"({-v:,}.00)" if v < 0 else f"{v:,}.00")
        canvas.showPage()
    canvas.save()
    return path


def test_synthetic_filing_is_read(tmp_path):
    filing = read_filing(write_filing(tmp_path / "ok.pdf"))
    assert filing.current.get("total_assets") == 1080
    assert filing.current.get("cfi") == -260


@pytest.mark.parametrize("change", [("Total assets", 1090), ("Borrowings", 310),
                                    ("Total current assets", 390), ("Trade receivables", 210),
                                    ("Net cash flow used in investing activities", -270),
                                    ("Total expenses", 820), ("Profit for the year", 160)])
def test_one_changed_digit_stops_the_scoring(tmp_path, capsys, change):
    pdf = write_filing(tmp_path / "bad.pdf", [change])
    with pytest.raises(FootnoteError, match="does not reconcile"):
        read_filing(pdf)
    assert main(["scan", str(pdf)]) == 2
    assert "Beneish" not in capsys.readouterr().out


def test_text_below_a_printed_total_is_not_counted_in_the_section(tmp_path, monkeypatch):
    """Signature blocks carry years, which look like numbers in the last section."""
    monkeypatch.setattr("test_tamper.BS", [*BS, ("Date of signing", 2024, 2024)])
    assert read_filing(write_filing(tmp_path / "signed.pdf")).current.get("total_assets") == 1080
