from pathlib import Path

import pytest

from footnote.cli import main

CASE = Path(__file__).parents[1] / "cases/gensol/case.toml"
needs_filings = pytest.mark.skipif(not (CASE.parent / "filings/ar24.pdf").exists(),
                                   reason="filings are not redistributed")


@needs_filings
def test_scan_prints_scores_with_pages(capsys):
    assert main(["scan", str(CASE.parent / "filings/res23.pdf")]) == 0
    out = capsys.readouterr().out
    assert "96.6%" in out
    assert "p.7" in out
    assert "Indian GAAP" in out


@needs_filings
def test_compare_writes_a_workbook(tmp_path, capsys):
    assert main(["compare", str(CASE), "--out", str(tmp_path / "g.xlsx")]) == 0
    assert (tmp_path / "g.xlsx").exists()
    assert "FY24" in capsys.readouterr().out


def test_unreadable_file_gives_a_plain_message_and_exit_code(tmp_path, capsys):
    bad = tmp_path / "bad.pdf"
    bad.write_bytes(b"not a pdf")
    assert main(["scan", str(bad)]) == 2
    assert "cannot open" in capsys.readouterr().err


def test_missing_file(capsys):
    assert main(["scan", "/nowhere/x.pdf"]) == 2
    assert "not found" in capsys.readouterr().err


def _risk_pdf(path, text):
    from reportlab.pdfgen.canvas import Canvas
    page = Canvas(str(path))
    page.drawString(40, 700, text)
    page.save()
    return str(path)


def test_mdna_prints_quotes_pages_and_silences(tmp_path, monkeypatch, capsys):
    import json
    before = _risk_pdf(tmp_path / "a.pdf", "Cyber risk attacks may stop our main systems")
    after = _risk_pdf(tmp_path / "b.pdf", "Operational risk people may leave the company")
    items = [{"kind": "dropped", "risk": "Cyber risk", "quote_after": "",
              "quote_before": "attacks may stop our main systems"},
             {"kind": "added", "risk": "Invented risk", "quote_before": "",
              "quote_after": "this sentence is not in the filing"}]
    monkeypatch.setattr("footnote.cli.ask_ollama",
                        lambda model: lambda prompt, schema: json.dumps({"items": items}))
    assert main(["mdna", before, "1", after, "1"]) == 0
    out = capsys.readouterr().out
    assert "DROPPED" in out and "p.1" in out and "attacks may stop" in out
    assert "1 discarded" in out and "this sentence is not" not in out
    assert "liquidity" in out


def test_mdna_rejects_a_page_that_does_not_exist(tmp_path, capsys):
    pdf = _risk_pdf(tmp_path / "a.pdf", "Cyber risk")
    assert main(["mdna", pdf, "9", pdf, "1"]) == 2
    assert "no page 9" in capsys.readouterr().err
