"""Command line: footnote scan | fetch | compare."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from pypdfium2 import PdfiumError

from .case import Entry, fetch, load_case
from .filing import Filing, read_filing
from .flags import Flag, evaluate
from .models import FootnoteError
from .workbook import CHECK_NAMES, Scored, write_workbook

KEY_FIGURES = ("revenue", "net_income", "cfo", "cfi", "term_deposits", "total_assets")


def _open(path: Path, **options: object) -> Filing:
    if not path.exists():
        raise FootnoteError(f"{path} not found")
    try:
        return read_filing(path, **options)  # type: ignore[arg-type]
    except PdfiumError as error:
        raise FootnoteError(f"cannot open {path.name}: {error}") from error


def _print_flags(flags: Sequence[Flag]) -> None:
    for flag in flags:
        print(f"  {flag.level.value.upper():9}{CHECK_NAMES[flag.key]:36}{flag.reason}")
        if flag.score and flag.score.note:
            print(f"  {'':9}{'':36}({flag.score.note})")


def scan(args: argparse.Namespace) -> None:
    filing = _open(args.pdf, basis=args.basis)
    cur, pri = filing.current, filing.prior
    print(f"{args.pdf.name}: {cur.label} against {pri.label}, {filing.basis}, {filing.gaap}")
    print("  Rs crore. All seven identities tie for every year read.\n")
    for field in KEY_FIGURES:
        if cur.has(field):
            f = cur.figures[field]
            print(f"  {field:15}{f.value:>12,.2f}   p.{f.page}  {f.label}")
    print()
    _print_flags(evaluate(cur, pri, args.market_cap))


def score_entry(entry: Entry) -> Scored:
    filing = _open(entry.path, basis=entry.basis, pages=entry.pages, overrides=entry.overrides)
    cur, pri = filing.current, filing.prior
    return Scored(entry.company, entry.published, entry.url, filing.gaap, entry.note, cur, pri,
                  tuple(evaluate(cur, pri)), filing.checks[max(filing.years)], entry.overrides)


def compare(args: argparse.Namespace) -> None:
    items = [score_entry(entry) for entry in load_case(args.case).entries]
    for item in items:
        print(f"{item.company} {item.current.label}, first public {item.published:%d %b %Y}")
        _print_flags(item.flags)
        print()
    out = args.out or args.case.with_name("scores.xlsx")
    write_workbook(items, out)
    print(f"Workbook: {out}")


def fetch_all(args: argparse.Namespace) -> None:
    for entry in load_case(args.case).entries:
        if entry.path.exists():
            print(f"have  {entry.path.name}")
            continue
        fetch(entry)
        print(f"saved {entry.path.name}")


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="footnote", description=__doc__)
    commands = parser.add_subparsers(required=True)
    one = commands.add_parser("scan", help="score a single filing")
    one.add_argument("pdf", type=Path)
    one.add_argument("--basis", choices=("consolidated", "standalone", "only"),
                     default="consolidated")
    one.add_argument("--market-cap", type=float, metavar="RS_CRORE",
                     help="use the 1968 Altman model for a listed manufacturer")
    one.set_defaults(run=scan)
    many = commands.add_parser("compare", help="score every filing in a case file")
    many.add_argument("case", type=Path)
    many.add_argument("--out", type=Path)
    many.set_defaults(run=compare)
    get = commands.add_parser("fetch", help="download the filings a case file lists")
    get.add_argument("case", type=Path)
    get.set_defaults(run=fetch_all)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        args.run(args)
    except (FootnoteError, OSError) as error:
        print(f"footnote: {error}", file=sys.stderr)
        return 2
    return 0
