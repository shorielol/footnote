"""Two charts for a case study: where the cash went, and how the lead company compares."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

from matplotlib.axes import Axes
from matplotlib.figure import Figure as Plot

from .flags import ACCRUAL_RED
from .models import FootnoteError
from .workbook import CHECK_NAMES, Scored

FOCUS, CONTEXT = "#257de0", "#b4b4b0"
INK, MUTED = "#191919", "#666666"
BAR = 0.5
PEER_CHECKS = ("accruals_cfo", "accruals_ex_deposits")
Rows = list[tuple[str, float]]


def cash_rows(item: Scored) -> Rows:
    y = item.current
    return [("Net profit", y.get("net_income")), ("Operating cash flow", y.get("cfo")),
            ("Investing cash flow", y.get("cfi"))]


def peer_rows(items: Sequence[Scored], year: str, check: str) -> Rows:
    """The lead company is the first in the case; the rest follow by size."""
    found = [(i.company, f.score.value) for i in items if i.current.label == year
             for f in i.flags if f.key == check and f.score and f.score.value is not None]
    if not found:
        raise FootnoteError(f"no company has a {CHECK_NAMES[check]} for {year}")
    lead = items[0].company
    return sorted(found, key=lambda row: (row[0] != lead, -row[1]))


def _bars(axes: Axes, rows: Rows, focus: str, label: str) -> None:
    names, values = [r[0] for r in rows], [r[1] for r in rows]
    axes.barh(names, values, height=BAR, color=[FOCUS if n == focus else CONTEXT for n in names])
    for place, (name, value) in enumerate(rows):
        axes.annotate(label.format(value), (value, place), xytext=(5 if value >= 0 else -5, 0),
                      textcoords="offset points", va="center", color=INK, fontsize=10,
                      ha="left" if value >= 0 else "right",
                      fontweight="bold" if name == focus else "normal",
                      bbox={"facecolor": "white", "edgecolor": "none", "pad": 1.5})
    axes.yaxis.set_inverted(True)
    axes.axvline(0, color=MUTED, linewidth=0.8)
    axes.spines[:].set_visible(False)
    axes.tick_params(axis="y", length=0, colors=INK, labelsize=10)
    axes.xaxis.set_visible(False)  # every bar carries its value


def _finish(plot: Plot, title: str, source: str, path: Path) -> Plot:
    plot.suptitle(title, x=0.02, ha="left", fontsize=13, fontweight="bold", color=INK)
    plot.supxlabel(source, x=0.02, ha="left", fontsize=8, color=MUTED)
    plot.savefig(path, dpi=200, facecolor="white")
    return plot


def draw_cash(items: Sequence[Scored], path: Path) -> Plot:
    plot = Plot(figsize=(9, 3.4), layout="constrained")
    panels = plot.subplots(1, len(items), sharex=True, sharey=True, squeeze=False)[0]
    for axes, item in zip(panels, items, strict=True):
        _bars(axes, cash_rows(item), "Investing cash flow", "{:,.0f}")
        axes.set_title(f"{item.current.label}, {item.gaap}", loc="left", fontsize=10, color=MUTED)
        axes.margins(x=0.2)
    return _finish(plot, f"{items[0].company}: the popular check stops at the grey bars",
                   "Rs crore, consolidated, as first filed. Source: company filings on BSE.", path)


def draw_peers(items: Sequence[Scored], year: str, path: Path) -> Plot:
    plot = Plot(figsize=(9, 3.6), layout="constrained")
    panels = plot.subplots(1, len(PEER_CHECKS), sharex=True, sharey=True)
    order = [name for name, _ in peer_rows(items, year, PEER_CHECKS[-1])]
    for axes, check in zip(panels, PEER_CHECKS, strict=True):
        values = dict(peer_rows(items, year, check))
        _bars(axes, [(name, values[name]) for name in order], items[0].company, "{:.1%}")
        axes.axvline(ACCRUAL_RED, color=INK, linewidth=1, zorder=0)
        axes.annotate("25% rule of thumb", (ACCRUAL_RED, 1), xycoords=("data", "axes fraction"),
                      xytext=(0, 2), textcoords="offset points", ha="center", fontsize=8,
                      color=MUTED)
        axes.set_title(CHECK_NAMES[check], loc="left", fontsize=10, color=MUTED, pad=16)
        axes.margins(x=0.25)
    return _finish(plot, f"{year}: ordinary on one ratio, far out on the other",
                   "Share of average total assets. Source: company filings on BSE.", path)
