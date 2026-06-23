from __future__ import annotations

import datetime as dt
from pathlib import Path
from typing import Iterable

import matplotlib

matplotlib.use("Agg")

import matplotlib.dates as mdates
import matplotlib.pyplot as plt


def render_chart(
    points: Iterable[tuple[int, int]],
    title: str,
    avg: float,
    timezone: dt.tzinfo,
    outfile: Path,
) -> Path:
    rows = list(points)
    xs = [dt.datetime.fromtimestamp(ts, timezone) for ts, _ in rows]
    ys = [players for _, players in rows]

    if not xs:
        now = dt.datetime.now(timezone)
        xs = [now - dt.timedelta(minutes=10), now]
        ys = [0, 0]

    colors = {
        "bg": "#101114",
        "panel": "#15171c",
        "grid": "#30343d",
        "line": "#7dd3fc",
        "fill": "#0ea5e9",
        "text": "#f4f4f5",
        "muted": "#b6bbc6",
        "edge": "#3f4652",
    }
    rc = {
        "axes.facecolor": colors["bg"],
        "figure.facecolor": colors["bg"],
        "text.color": colors["text"],
        "axes.labelcolor": colors["muted"],
        "xtick.color": colors["muted"],
        "ytick.color": colors["muted"],
        "axes.edgecolor": colors["edge"],
        "font.size": 11,
    }

    outfile.parent.mkdir(parents=True, exist_ok=True)
    with plt.rc_context(rc):
        fig, ax = plt.subplots(figsize=(14, 4.8), dpi=160)
        ax.plot(xs, ys, linewidth=2.2, color=colors["line"], marker="o", markersize=3)
        ax.fill_between(xs, ys, 0, color=colors["fill"], alpha=0.18)
        ax.grid(True, color=colors["grid"], linewidth=0.7, alpha=0.65)
        ax.set_title(title or "Garry's Mod Server", fontsize=18, pad=14, weight="bold")
        ax.set_xlabel("Время")
        ax.set_ylabel("Игроки")
        ax.xaxis.set_major_formatter(mdates.DateFormatter("%H:%M", tz=timezone))

        max_online = max(ys) if ys else 0
        ax.text(
            0.98,
            0.9,
            f"MAX: {max_online}   AVG: {avg:.1f}",
            transform=ax.transAxes,
            ha="right",
            va="top",
            color=colors["text"],
            bbox={
                "boxstyle": "round,pad=0.4",
                "facecolor": colors["panel"],
                "edgecolor": colors["edge"],
                "alpha": 0.9,
            },
        )

        for spine in ax.spines.values():
            spine.set_color(colors["edge"])

        fig.tight_layout()
        fig.savefig(outfile, facecolor=colors["bg"])
        plt.close(fig)

    return outfile

