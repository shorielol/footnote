# Test evidence

Source plan: nine batches, approved before any code was written. Tests were committed failing before the code that passes them; the RED and GREEN pairs are in `git log`.

Final run on 7 December 2026: `uv run pytest --cov=footnote` gave 186 passed and 97% coverage. A clean clone without the downloaded filings gave 170 passed, 16 skipped and 93%. `ruff` and `mypy --strict` are clean and `pip-audit` found nothing. `bandit` raises two medium notes on `urlopen`. One call only reaches 127.0.0.1, the other accepts https only and checks the file's hash.

| What is guaranteed | Where |
|---|---|
| Gensol FY22 to FY24 figures equal a hand reading of the page | `test_gensol_golden.py` |
| Eight peer filings are read without overrides | `test_peers_golden.py` |
| One changed digit stops the run | `test_tamper.py`, `test_reconcile.py` |
| A missing line withholds a score | `test_scores.py`, `test_flags.py` |
| PDF text never becomes an Excel formula | `test_workbook.py` |
| A changed or non-https download is refused | `test_case.py` |
| A risk heading the model invents is discarded | `test_mdna.py` |
| Chart labels sit on their own bars | `test_charts.py` |

Checked by script or by hand, outside the test suite:

- 50 of 50 scores agree between Excel and Python to four decimals.
- 38 of 40 peer figures agree with Screener.in. The other two are Waaree FY24, restated in its FY25 report.
- Three banks and one finance company were refused as lenders.
- Risk heading counts matched a hand reading for Gensol and two other companies.

Defects the checks found, all fixed: trade payables skipped as a subtotal, no identity covering net profit, section rows not compared with their total, peer chart labels on the wrong companies, and a loss-making year shown as clear.
