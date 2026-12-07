"""Accounting identities. If the statements do not tie, nothing is scored."""

from __future__ import annotations

from dataclasses import dataclass

from .mapping import SECTIONS
from .models import FootnoteError, Year
from .scores import COST_LINES

TOLERANCE = 0.06  # Rs crore; covers rounding when a dozen lakh or crore lines are added


@dataclass(frozen=True)
class Check:
    name: str
    left: float
    right: float

    @property
    def ok(self) -> bool:
        return abs(self.left - self.right) <= TOLERANCE


def reconcile(y: Year) -> tuple[Check, ...]:
    try:
        expenses = sum(y.optional(k) for k in (*COST_LINES, "employee", "finance_costs",
                                               "depreciation", "other_expenses"))
        checks = (
            Check("assets = equity + liabilities",
                  y.get("total_assets"), y.get("equity_and_liabilities")),
            Check("current + non-current assets = total assets",
                  y.get("current_assets") + y.get("non_current_assets"), y.get("total_assets")),
            Check("equity + non-current + current liabilities = total",
                  y.get("total_equity") + y.optional("non_current_liabilities")
                  + y.get("current_liabilities"), y.get("equity_and_liabilities")),
            Check("expense lines = total expenses", expenses, y.get("total_expenses")),
            Check("profit before tax agrees between statements", y.get("cf_pbt"), y.get("pbt")),
            Check("profit before tax - tax lines = net profit",
                  y.get("pbt") - y.get("tax"), y.get("net_income")),
            Check("operating + investing + financing = change in cash",
                  y.get("cfo") + y.get("cfi") + y.get("cff") + y.optional("fx_on_cash"),
                  y.get("net_change")),
            Check("opening cash + change = closing cash",
                  y.get("cash_open") + y.get("net_change"), y.get("cash_close")),
            *(Check(f"rows under {name} = printed total", y.get(f"{field}_rows"), y.get(field))
              for field, name in SECTIONS.items() if y.has(f"{field}_rows")),
        )
    except FootnoteError as missing:
        raise FootnoteError(f"cannot check {y.label}: {missing}") from missing
    failed = [f"{c.name} ({c.left:,.2f} vs {c.right:,.2f})" for c in checks if not c.ok]
    if failed:
        raise FootnoteError(f"{y.label} does not reconcile: " + "; ".join(failed))
    return checks
