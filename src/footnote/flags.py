"""Thresholds, fixed on 2026-12-07 before any peer company was scored."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from . import scores
from .models import MissingLine, Year
from .scores import Score

BENEISH_CUTOFF = -1.78
Z2_DISTRESS, Z2_SAFE = 1.1, 2.6
Z_DISTRESS, Z_SAFE = 1.81, 2.99
ACCRUAL_AMBER, ACCRUAL_RED = 0.10, 0.25  # rule of thumb, not an estimated cut-off
WEAK_CONVERSION = 0.5


class Level(Enum):
    CLEAR = "clear"
    AMBER = "amber"
    RED = "red"
    WITHHELD = "withheld"


@dataclass(frozen=True)
class Flag:
    key: str
    level: Level
    reason: str
    score: Score | None = None


def _altman_level(value: float, distress: float, safe: float) -> Level:
    if value < distress:
        return Level.RED
    return Level.CLEAR if value > safe else Level.AMBER


def _accrual_level(value: float) -> Level:
    size = abs(value)
    if size > ACCRUAL_RED:
        return Level.RED
    return Level.AMBER if size > ACCRUAL_AMBER else Level.CLEAR


def grade(score: Score) -> Flag:
    value = score.value
    if value is None:
        return Flag(score.key, Level.WITHHELD, score.withheld, score)
    if score.key == "beneish":
        level = Level.RED if value > BENEISH_CUTOFF else Level.CLEAR
        reason = f"M = {value:.2f} against a cut-off of {BENEISH_CUTOFF}"
    elif score.key == "altman_z2":
        level = _altman_level(value, Z2_DISTRESS, Z2_SAFE)
        reason = f"Z'' = {value:.2f}; distress below {Z2_DISTRESS}, safe above {Z2_SAFE}"
    elif score.key == "altman_z":
        level = _altman_level(value, Z_DISTRESS, Z_SAFE)
        reason = f"Z = {value:.2f}; distress below {Z_DISTRESS}, safe above {Z_SAFE}"
    else:
        level = _accrual_level(value)
        reason = f"{value:.1%} of average assets; amber past 10%, red past 25%"
    return Flag(score.key, level, reason, score)


def divergence(cur: Year, pri: Year | None) -> Flag:
    """The popular check: is profit turning into operating cash?"""
    try:
        profit, cash = cur.get("net_income"), cur.get("cfo")
    except MissingLine as reason:
        return Flag("divergence", Level.WITHHELD, str(reason))
    if profit <= 0:
        return Flag("divergence", Level.CLEAR, "loss-making year, so there is no profit to convert")
    reason = f"profit {profit:,.2f}, operating cash {cash:,.2f}"
    if cash < 0:
        return Flag("divergence", Level.RED, reason)
    if cash / profit < WEAK_CONVERSION and pri is not None and _was_weak(pri):
        return Flag("divergence", Level.AMBER, f"{reason}; second weak year running")
    return Flag("divergence", Level.CLEAR, reason)


def _was_weak(y: Year) -> bool:
    if not (y.has("net_income") and y.has("cfo")) or y.get("net_income") <= 0:
        return False
    return y.get("cfo") / y.get("net_income") < WEAK_CONVERSION


def evaluate(cur: Year, pri: Year, market_cap: float | None = None) -> list[Flag]:
    altman = scores.altman_z2(cur) if market_cap is None else scores.altman_z(cur, market_cap)
    graded = (
        scores.accruals_cfo(cur, pri), scores.accruals_full(cur, pri),
        scores.accruals_ex_deposits(cur, pri), scores.beneish(cur, pri), altman,
    )
    return [divergence(cur, pri), *(grade(s) for s in graded)]
