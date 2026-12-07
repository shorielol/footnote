"""The models, as pure functions. No input or output happens here.

Indian statements carry no cost-of-sales or SG&A line, so both are built from the
expense lines that are reported. See `cost_of_sales` and `overheads`.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field

from .models import MissingLine, Year

BENEISH_CONSTANT = -4.84
BENEISH_WEIGHTS: Mapping[str, float] = {
    "DSRI": 0.920, "GMI": 0.528, "AQI": 0.404, "SGI": 0.892,
    "DEPI": 0.115, "SGAI": -0.172, "TATA": 4.679, "LVGI": -0.327,
}
Z2_WEIGHTS: Mapping[str, float] = {"X1": 6.56, "X2": 3.26, "X3": 6.72, "X4": 1.05}
Z_WEIGHTS: Mapping[str, float] = {"X1": 1.2, "X2": 1.4, "X3": 3.3, "X4": 0.6, "X5": 1.0}

COST_LINES = ("materials", "stock_purchases", "inventory_change", "direct_costs")
FIXED_ASSET_LINES = ("ppe", "cwip", "rou")


class NotComputable(Exception):
    """The formula has no meaning on these numbers, for example a zero denominator."""


@dataclass(frozen=True)
class Score:
    key: str
    value: float | None
    parts: Mapping[str, float] = field(default_factory=dict)
    withheld: str = ""
    note: str = ""


def _ratio(name: str, top: float, bottom: float) -> float:
    if bottom <= 0:
        raise NotComputable(f"{name}: denominator is {bottom:g}")
    return top / bottom


def _score(key: str, build: Callable[[], Score]) -> Score:
    try:
        return build()
    except (MissingLine, NotComputable) as reason:
        return Score(key, None, withheld=str(reason))


def cost_of_sales(y: Year) -> float:
    if not any(y.has(line) for line in COST_LINES):
        raise MissingLine("any cost of sales line", y.label)
    return sum(y.optional(line) for line in COST_LINES)


def overheads(y: Year) -> float:
    return y.get("employee") + y.get("other_expenses")


def fixed_assets(y: Year) -> float:
    return y.get("ppe") + y.optional("cwip") + y.optional("rou")


def gross_margin(y: Year) -> float:
    return _ratio("GMI", y.get("revenue") - cost_of_sales(y), y.get("revenue"))


def beneish_indices(cur: Year, pri: Year) -> dict[str, float]:
    def receivable_days(y: Year) -> float:
        return _ratio("DSRI", y.get("receivables"), y.get("revenue"))

    def soft_assets(y: Year) -> float:
        hard = y.get("current_assets") + fixed_assets(y)
        return 1 - _ratio("AQI", hard, y.get("total_assets"))

    def depreciation_rate(y: Year) -> float:
        return _ratio("DEPI", y.get("depreciation"), y.get("depreciation") + fixed_assets(y))

    def leverage(y: Year) -> float:
        debt = y.optional("lt_borrowings") + y.get("current_liabilities")
        return _ratio("LVGI", debt, y.get("total_assets"))

    def overhead_share(y: Year) -> float:
        return _ratio("SGAI", overheads(y), y.get("revenue"))

    current_margin = gross_margin(cur)
    if gross_margin(pri) <= 0:
        raise NotComputable("GMI: prior gross margin is not positive")
    return {
        "DSRI": _ratio("DSRI", receivable_days(cur), receivable_days(pri)),
        "GMI": _ratio("GMI", gross_margin(pri), current_margin),
        "AQI": _ratio("AQI", soft_assets(cur), soft_assets(pri)),
        "SGI": _ratio("SGI", cur.get("revenue"), pri.get("revenue")),
        "DEPI": _ratio("DEPI", depreciation_rate(pri), depreciation_rate(cur)),
        "SGAI": _ratio("SGAI", overhead_share(cur), overhead_share(pri)),
        "TATA": _ratio("TATA", cur.get("net_income") - cur.get("cfo"), cur.get("total_assets")),
        "LVGI": _ratio("LVGI", leverage(cur), leverage(pri)),
    }


def beneish(cur: Year, pri: Year) -> Score:
    def build() -> Score:
        indices = beneish_indices(cur, pri)
        total = BENEISH_CONSTANT + sum(w * indices[k] for k, w in BENEISH_WEIGHTS.items())
        return Score("beneish", total, indices)

    return _score("beneish", build)


def _accruals(key: str, cur: Year, pri: Year, accruals: Callable[[], float]) -> Score:
    def build() -> Score:
        average = (cur.get("total_assets") + pri.get("total_assets")) / 2
        amount = accruals()
        return Score(key, _ratio(key, amount, average), {"accruals": amount, "average": average})

    return _score(key, build)


def accruals_cfo(cur: Year, pri: Year) -> Score:
    return _accruals("accruals_cfo", cur, pri, lambda: cur.get("net_income") - cur.get("cfo"))


def accruals_full(cur: Year, pri: Year) -> Score:
    return _accruals(
        "accruals_full", cur, pri,
        lambda: cur.get("net_income") - cur.get("cfo") - cur.get("cfi"),
    )


def accruals_ex_deposits(cur: Year, pri: Year) -> Score:
    """Full ratio without money parked in term deposits, which is still cash in all but name."""
    return _accruals(
        "accruals_ex_deposits", cur, pri,
        lambda: cur.get("net_income") - cur.get("cfo")
        - (cur.get("cfi") - cur.optional("term_deposits")),
    )


def _altman_common(y: Year) -> tuple[dict[str, float], str]:
    assets = y.get("total_assets")
    has_retained = y.has("retained_earnings")
    retained = y.get("retained_earnings") if has_retained else y.get("reserves")
    note = "" if has_retained else (
        "X2 uses total reserves, which include share premium, so this score is an upper bound"
    )
    parts = {
        "X1": _ratio("X1", y.get("current_assets") - y.get("current_liabilities"), assets),
        "X2": _ratio("X2", retained, assets),
        "X3": _ratio("X3", y.get("pbt") + y.get("finance_costs"), assets),
    }
    return parts, note


def altman_z2(y: Year) -> Score:
    """Z'' for non-manufacturers, on book equity."""

    def build() -> Score:
        parts, note = _altman_common(y)
        liabilities = y.get("total_assets") - y.get("total_equity")
        parts = {**parts, "X4": _ratio("X4", y.get("total_equity"), liabilities)}
        return Score("altman_z2", sum(w * parts[k] for k, w in Z2_WEIGHTS.items()), parts,
                     note=note)

    return _score("altman_z2", build)


def altman_z(y: Year, market_cap: float | None) -> Score:
    """The 1968 model for listed manufacturers. Market value must be supplied with a source."""

    def build() -> Score:
        if market_cap is None:
            raise NotComputable("market value of equity was not supplied")
        parts, note = _altman_common(y)
        liabilities = y.get("total_assets") - y.get("total_equity")
        parts = {
            **parts,
            "X4": _ratio("X4", market_cap, liabilities),
            "X5": _ratio("X5", y.get("revenue"), y.get("total_assets")),
        }
        return Score("altman_z", sum(w * parts[k] for k, w in Z_WEIGHTS.items()), parts, note=note)

    return _score("altman_z", build)
