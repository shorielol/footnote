# Footnote

Footnote reads the annual report PDFs of listed Indian companies, recomputes three well-known accounting red-flag scores from the statements, and shows the page each number came from. If the statements don't add up, it stops without scoring them.

The worked example is Gensol Engineering, with four solar companies for comparison. The write-up is [case-study.pdf](cases/gensol/writeup/case-study.pdf) and the numbers are in [scores.xlsx](cases/gensol/scores.xlsx).

![FY23 accrual ratios for Gensol and four solar companies](cases/gensol/charts/peers.png)

## Run it

You need [uv](https://docs.astral.sh/uv/).

```sh
uv run footnote fetch cases/gensol/case.toml      # download the ten filings from BSE and check their hashes
uv run footnote compare cases/gensol/case.toml    # score all of them and write scores.xlsx
uv run footnote scan path/to/report.pdf           # score one report
uv run pytest
```

`scan` reads consolidated accounts by default. Use `--basis standalone`, or `--basis only` for a company that publishes a single set. Add `--market-cap` in Rs crore to use the 1968 Altman model for a listed manufacturer.

The risk comparison needs [Ollama](https://ollama.com) with `qwen3:14b`, and it runs entirely on your machine:

```sh
uv run footnote mdna fy23.pdf 29 fy24.pdf 30
```

## What it computes

| Check | Definition | Flag |
|---|---|---|
| Profit vs operating cash | net profit against CFO | red if profit is positive and CFO negative; amber if CFO is under half of profit two years running |
| CFO-only accruals | (NI - CFO) / average assets | amber past 10%, red past 25% |
| Full Sloan ratio | (NI - CFO - CFI) / average assets | same |
| Full Sloan, term deposits excluded | as above, without money moved into deposits | same |
| Beneish M-Score | eight-variable model | above -1.78 |
| Altman Z'' | four-variable model for non-manufacturers | below 1.1 distress, above 2.6 safe |

The 10% and 25% lines are rules of thumb. All thresholds were committed before any comparison company was scored.

Indian statements have no cost of sales or SG&A line. Cost of sales is materials, stock purchases, inventory change and direct project costs. SG&A is employee and other expenses. Altman's retained earnings input uses total reserves, which include share premium, so Z'' is an upper bound.

## How it avoids wrong numbers

- Each year is scored from the filing that first reported it, so later restatements don't leak in.
- Profit, cash and balance sheet totals have to agree across eight identities, and the rows of each balance sheet section have to add up to its printed total. One changed digit in the test filing stops the run.
- A row the mapper can't place is an error. An override can point to a row but can't supply a number. The Gensol case uses none.
- No language model touches a ratio. In `mdna` the model lists the risk headings, each one is checked against the page, and ordinary code compares the two lists.

What the tests cover is in [docs/tdd-evidence.md](docs/tdd-evidence.md).

## Limits

- It has been tested on ten filings from five companies in one industry. Expect other layouts to be refused.
- Banks and lenders are refused, and scanned pages can't be read.
- Where a report's section headings aren't recognised, the section check is skipped. That happens in one of the ten, Sterling and Wilson FY23.
- A flag is a reason to read the notes. Excluding term deposits, the full Sloan ratio flagged four of the five companies in FY23.
- A renamed risk shows up in `mdna` as one dropped and one added.

Two more ambitious versions of `mdna` were tried and removed. Asked what had changed, the model quoted real sentences and drew wrong conclusions from them, and a version that quoted individual measures was wrong about half the time.

## Other sources

The filings aren't in this repository. `case.toml` lists the ten that are scored. The write-up also uses Gensol's [FY23 annual report](https://www.bseindia.com/xml-data/corpfiling/AttachHis/dc871859-cfcf-434c-956b-4ca16bdf16b3.pdf), SEBI's [interim](https://nsearchives.nseindia.com/content/circulars/INVG67564.pdf) and [confirmatory](https://www.sebi.gov.in/sebi_data/attachdocs/jul-2025/confirm_order_gensol_engg.pdf) orders, and the [July 2026 filing](https://nsearchives.nseindia.com/corporate/GENSOLRP_14072026131916_NSE_Intimation_IREDA_Order_14072026.pdf) on IREDA's fraud declaration.
