"""
Static PNG plots for the frontal alpha power / F3-F4 asymmetry results
(manually ICA-cleaned dataset, userICA CSVs), matching the color/style used
in the interactive report artifact.
"""

from __future__ import annotations

from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "output"

PHASES = [
    "blank_baseline",
    "mist_stress",
    "taskswitch_poststress",
    "image_viewing",
    "blank_recovery",
    "taskswitch_recovery",
]
PHASE_LABELS = [
    "Baseline",
    "MIST\nstress",
    "Task-switch\n(post)",
    "Image\nviewing",
    "Blank\nrecovery",
    "Task-switch\n(recovery)",
]

CONDITIONS = ["neutral", "positive", "negative"]
COLORS = {"neutral": "#2a78d6", "positive": "#1baf7a", "negative": "#e34948"}
LABELS = {"neutral": "Neutral", "positive": "Positive", "negative": "Negative"}

TEXT_PRIMARY = "#0b0b0b"
TEXT_SECONDARY = "#52514e"
TEXT_MUTED = "#898781"
GRID = "#e1e0d9"
SURFACE = "#fcfcfb"

plt.rcParams.update({
    "font.family": "sans-serif",
    "font.sans-serif": ["Segoe UI", "DejaVu Sans", "Arial"],
    "axes.edgecolor": GRID,
    "axes.labelcolor": TEXT_SECONDARY,
    "text.color": TEXT_PRIMARY,
    "xtick.color": TEXT_SECONDARY,
    "ytick.color": TEXT_SECONDARY,
    "figure.facecolor": SURFACE,
    "axes.facecolor": SURFACE,
    "savefig.facecolor": SURFACE,
})


def _pivot(df: pd.DataFrame, value_col: str) -> dict[str, list[float]]:
    df = df.set_index(["condition", "phase"])
    return {
        cond: [df.loc[(cond, p), value_col] for p in PHASES]
        for cond in CONDITIONS
    }


def plot_trajectory(data: dict, ylabel: str, title: str, out_path: Path,
                     zero_ref: bool = False, truncated_last: set[str] = frozenset()) -> None:
    fig, ax = plt.subplots(figsize=(9, 4.2), dpi=150)
    x = range(len(PHASES))

    for cond in CONDITIONS:
        vals = data[cond]
        color = COLORS[cond]
        if cond in truncated_last:
            ax.plot(x[:-1], vals[:-1], color=color, linewidth=2, marker="o",
                    markersize=6, markerfacecolor=color, markeredgecolor=SURFACE,
                    markeredgewidth=1.2, zorder=3)
            ax.plot(x[-2:], vals[-2:], color=color, linewidth=2, linestyle=(0, (4, 3)),
                    zorder=2)
            ax.plot(x[-1], vals[-1], marker="o", markersize=6, markerfacecolor=color,
                    markeredgecolor=SURFACE, markeredgewidth=1.2, zorder=3)
        else:
            ax.plot(x, vals, color=color, linewidth=2, marker="o", markersize=6,
                    markerfacecolor=color, markeredgecolor=SURFACE, markeredgewidth=1.2,
                    label=LABELS[cond], zorder=3)
        # direct end-label
        ax.annotate(f"{vals[-1]:.2f}" if not zero_ref else f"{vals[-1]:.3f}",
                    xy=(x[-1], vals[-1]), xytext=(8, 0), textcoords="offset points",
                    va="center", fontsize=9, fontweight="bold", color=TEXT_PRIMARY)

    if zero_ref:
        ax.axhline(0, color=TEXT_MUTED, linewidth=1, linestyle=(0, (3, 3)), zorder=1)

    ax.set_xticks(list(x))
    ax.set_xticklabels(PHASE_LABELS, fontsize=9)
    ax.set_ylabel(ylabel, fontsize=10)
    ax.set_title(title, fontsize=12, loc="left", color=TEXT_PRIMARY, pad=12)
    ax.grid(axis="y", color=GRID, linewidth=1, zorder=0)
    ax.set_axisbelow(True)
    for spine in ("top", "right", "left"):
        ax.spines[spine].set_visible(False)
    ax.spines["bottom"].set_color("#c3c2b7")
    ax.tick_params(length=0)

    handles = [plt.Line2D([0], [0], color=COLORS[c], linewidth=2, marker="o",
                          markersize=6, markerfacecolor=COLORS[c], markeredgecolor=SURFACE)
               for c in CONDITIONS]
    ax.legend(handles, [LABELS[c] for c in CONDITIONS], loc="upper left",
              bbox_to_anchor=(0, -0.18), ncol=3, frameon=False, fontsize=9,
              handlelength=1.8, columnspacing=1.5)

    fig.tight_layout()
    fig.savefig(out_path, bbox_inches="tight")
    plt.close(fig)
    print(f"Wrote {out_path}")


def main() -> None:
    power_df = pd.read_csv(OUT / "frontal_alpha_power_userICA.csv")
    asym_df = pd.read_csv(OUT / "frontal_alpha_asymmetry_userICA.csv")

    power_data = _pivot(power_df, "frontal_alpha_power_uv2")
    asym_data = _pivot(asym_df, "asymmetry_ln_f4_minus_ln_f3")

    plot_trajectory(
        power_data,
        ylabel="Frontal alpha power (µV²)",
        title="Pooled frontal alpha power (Fp1, Fp2, F3, F4, Fz) — manually ICA-cleaned data",
        out_path=OUT / "frontal_alpha_power_trajectory.png",
        truncated_last={"negative"},
    )
    plot_trajectory(
        asym_data,
        ylabel="Asymmetry (ln F4 − ln F3)",
        title="F3 vs F4 frontal alpha asymmetry — manually ICA-cleaned data",
        out_path=OUT / "frontal_alpha_asymmetry_trajectory.png",
        zero_ref=True,
        truncated_last={"negative"},
    )


if __name__ == "__main__":
    main()
