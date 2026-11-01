"""Ch5 figure: what simulated phone data would add to the CNN (2026-10-29).

x = how well the phone features alone rank bad seasons (phone-only
within-season AUC), the axis the literature reports on; y = gain in the
CNN's within-season AUC when they are added. Real Findex answer profiles
(study D of run_mobile_capacity.py, no SIM sharing), mean over 10 seeds with
the min-max range shaded. The literature band (phone-only AUC 0.60-0.76,
thin-file studies outside Malaysia) is shaded on x. A SIMULATION: the
figure says what phone data WOULD add at that strength, not that it does.

Run:  PYTHONPATH=src .venv/bin/python notebooks/mobile_figure.py
"""

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

SRC = Path("data/mobile/capacity_lift_curve_joint.csv")
OUT = Path("docs/figures/mobile")
BAND = (0.60, 0.76)
SERIES = {2024: ("#2a78d6", "-"), 2025: ("#eb6834", "--")}   # categorical slots 1-2; dash for greyscale
INK, MUTED, GRID = "#1f1f1e", "#6b6a64", "#e4e3de"


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    d = pd.read_csv(SRC)
    d = d[d.sim_share == 0]
    g = d.groupby(["fold", "r"]).agg(x=("phone_eq", "mean"), y=("d_eq", "mean"),
                                     lo=("d_eq", "min"), hi=("d_eq", "max")).reset_index()
    g = g[g.r > 0]

    plt.rcParams.update({"font.family": "sans-serif", "font.size": 10})
    fig, ax = plt.subplots(figsize=(7.2, 4.4), dpi=200)
    ax.axvspan(*BAND, color="#efeee9", zorder=0)
    ax.text(sum(BAND) / 2, 0.198, "Range reported for phone data\nin other thin-file markets",
            ha="center", va="top", fontsize=8.5, color=MUTED)
    for fold, (col, ls) in SERIES.items():
        s = g[g.fold == fold].sort_values("x")
        ax.fill_between(s.x, s.lo, s.hi, color=col, alpha=0.15, lw=0, zorder=1)
        ax.plot(s.x, s.y, ls, color=col, lw=2, zorder=2, label=f"{fold} seasons")
        ax.plot(s.x, s.y, "o", ms=4.5, color=col, mec="white", mew=1, zorder=3)
        end = s.iloc[-1]
        ax.annotate(str(fold), (end.x, end.y), xytext=(6, 0), textcoords="offset points",
                    va="center", fontsize=9, color=INK)
    ax.axhline(0, color=MUTED, lw=0.8)
    ax.set_xlim(0.5, 1.0)
    ax.set_ylim(-0.01, 0.2)
    ax.set_xlabel("Phone features alone: within-season AUC", color=INK)
    ax.set_ylabel("Gain in the CNN's within-season AUC", color=INK)
    ax.grid(axis="y", color=GRID, lw=0.8)
    ax.set_axisbelow(True)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color(MUTED)
    ax.tick_params(colors=MUTED)
    ax.legend(loc="lower right", frameon=False, fontsize=9)
    ax.set_title("Simulated: what phone-usage data would add to the satellite score",
                 loc="left", fontsize=11, color=INK, pad=10)
    fig.text(0.01, 0.01, "Simulation on Global Findex 2024 Malaysia profiles (rural, bottom 40% income); "
             "CNN hold-out, served blocks (~4,700); line = mean of 10 runs, shading = min-max.",
             fontsize=7, color=MUTED)
    fig.tight_layout(rect=(0, 0.03, 1, 1))
    path = OUT / "mobile_gain_vs_phone_auc.png"
    fig.savefig(path, bbox_inches="tight")
    print(f"wrote {path}")


if __name__ == "__main__":
    main()
