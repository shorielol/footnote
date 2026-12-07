"""Find the primary statements among hundreds of pages."""

from __future__ import annotations

import re
from collections.abc import Callable, Sequence

from .models import FootnoteError

ANCHORS: dict[str, tuple[str, ...]] = {
    "pl": ("revenue from operation", "employee benefit", "finance cost", "total expenses"),
    "bs": ("trade receivable", "non.?\\s?current assets", "inventor", "borrowing"),
    "cf": ("operating activities", "depreciation", "before (income )?tax", "working capital"),
}
TITLES: dict[str, str] = {
    "pl": r"profit (and|&) loss|financial results?|\bresults?\b",
    "bs": r"balance sheet|assets (and|&) liabilities",
    "cf": r"cash flows?",
}
FINANCIAL_COMPANY = re.compile(r"interest earned|loans and advances to customers"
                               r"|net interest income|schedule iii.{0,20}division iii", re.I)
LENDER_LAW = re.compile(r"banking\s+regulation\s+act|division\s+iii\s+(of|to)\s+(the\s+)?schedule"
                        r"|schedule\s+iii.{0,20}division\s+iii\b", re.I)
NOT_PRIMARY = re.compile(r"notes? (to|forming)|first.time adoption|auditor.?s.? report"
                         r"|financial highlights|management discussion", re.I)

ONLY_SET = "only"  # a company without subsidiaries publishes one set, labelled neither way


def _has_anchors(kind: str, text: str) -> bool:
    flat = re.sub(r"\s+", " ", text).lower()
    return all(re.search(anchor, flat) for anchor in ANCHORS[kind])


def _is_titled(kind: str, header: str, basis: str) -> bool:
    top = header.lower()
    if basis == ONLY_SET:
        right_basis = "consolidated" not in top and "standalone" not in top
    else:
        right_basis = basis in top
    return bool(re.search(TITLES[kind], top)) and right_basis and not NOT_PRIMARY.search(top)


def locate(pages: Sequence[str], header_of: Callable[[int], str],
           basis: str = "consolidated") -> dict[str, int]:
    """Return the positions in `pages` of the three statements.

    `pages` is raw text in storage order, good enough to shortlist. `header_of` returns the
    words printed at the top of a page, which storage order does not tell us.
    """
    found = {}
    for kind in ("pl", "bs", "cf"):
        shortlist = (i for i, text in enumerate(pages) if _has_anchors(kind, text))
        hit = next((i for i in shortlist if _is_titled(kind, header_of(i), basis)), None)
        if hit is None:
            refuse_financial_companies(" ".join(pages), LENDER_LAW)
            empty = sum(len(t.strip()) < 80 for t in pages)
            hint = f"; {empty} pages have no text layer and may be scans" if empty else ""
            raise FootnoteError(f"no {basis} {kind} statement found{hint}")
        found[kind] = hit
    return found


def refuse_financial_companies(text: str, sign: re.Pattern[str] = FINANCIAL_COMPANY) -> None:
    if match := sign.search(text):
        raise FootnoteError(
            f"looks like a bank or lender ('{match.group()}'); these models do not apply to it")


def gaap(pages: Sequence[str], at: Sequence[int]) -> str:
    """Read the framework from the statement pages, then from the whole filing."""
    near = " ".join(pages[i] for i in at)
    if re.search(r"indian gaap|accounting standard\s*-?\s*3\b", near, re.I):
        return "Indian GAAP"
    if re.search(r"ind\s?as\b", near, re.I):
        return "Ind AS"
    return "Ind AS" if re.search(r"indian accounting standards|ind\s?as\b", " ".join(pages),
                                 re.I) else "not stated"
