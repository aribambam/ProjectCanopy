"""One VH-series-with-detected-events figure per plot, all tracks overlaid."""

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

from canopy.features.seasons import Season

TRACK_COLORS = {"ASCENDING": "tab:green", "DESCENDING": "tab:blue"}


def plot_plot_seasons(
    plot_name: str,
    timeseries_df: pd.DataFrame,
    seasons: list[Season],
    out_path: Path,
    highlight_window: tuple = None,
    title_suffix: str = "",
) -> Path:
    """highlight_window: optional (start, end, label) to shade a specific
    labeled window on the figure — used by Task 6 to show a distress
    example in the context of the plot's whole history."""
    fig, ax = plt.subplots(figsize=(13, 4.5))

    if highlight_window is not None:
        start, end, label = highlight_window
        ax.axvspan(start, end, color="purple", alpha=0.08, zorder=0, label=label)

    for (orbit_pass, relative_orbit), track_df in timeseries_df.groupby(["orbit_pass", "relative_orbit"]):
        track_df = track_df.sort_values("date")
        color = TRACK_COLORS.get(orbit_pass, "tab:gray")
        ax.plot(
            track_df.date,
            track_df.VH,
            "o-",
            ms=3,
            lw=1,
            color=color,
            alpha=0.7,
            label=f"{orbit_pass} ({relative_orbit})",
        )

    marker_specs = [
        ("transplant_date", "v", "black", "transplant (dip)"),
        ("peak_date", "^", "darkorange", "peak"),
        ("harvest_date", "s", "firebrick", "harvest"),
    ]
    plotted_labels = set()
    for s in seasons:
        for field, marker, color, label in marker_specs:
            value = getattr(s, field)
            if value is None:
                # in-progress season: harvest hasn't happened yet
                continue
            show_label = label not in plotted_labels
            ax.axvline(value, color=color, alpha=0.15, lw=1)
            ax.scatter(
                [value],
                [timeseries_df.loc[timeseries_df.date == value, "VH"].mean()],
                marker=marker,
                color=color,
                s=70,
                zorder=5,
                edgecolors="black" if s.status == "in_progress" else "none",
                linewidths=1.2 if s.status == "in_progress" else 0,
                label=label if show_label else None,
            )
            plotted_labels.add(label)

    ax.axhline(-21, color="gray", ls="--", lw=1, alpha=0.5)
    ax.set_ylabel("VH (dB)")
    ax.set_xlabel("date")
    ax.set_title(
        f"{plot_name} — {len(seasons)} season(s) detected across tracks "
        f"(dashed line = -21 dB dip threshold){title_suffix}"
    )
    ax.grid(alpha=0.3)
    ax.legend(loc="upper right", fontsize=8, ncol=2)
    fig.tight_layout()

    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, dpi=140, bbox_inches="tight")
    plt.close(fig)
    return out_path
