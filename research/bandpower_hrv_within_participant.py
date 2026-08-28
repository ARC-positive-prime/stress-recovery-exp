"""
Within-participant correlation between EEG band-power reactivity and
HRV/entropy reactivity, computed SEPARATELY per participant (n=3 conditions
each: neutral/positive/negative), then checking whether the sign of each
within-person correlation agrees across participants.

Why: the pooled n=9 analysis in group_bandpower_hrv_correlation.py treats
participant x condition as 9 independent points, but 3 of those 9 share
everything idiosyncratic to one person (baseline HR, electrode geometry,
overall reactivity style) -- violating the independence assumption a
correlation test relies on. Computing the correlation within each person
first, then asking whether all 3 participants agree on its direction, is a
more honest way to ask "does this relationship hold within individuals"
without pretending n=9 non-independent points behave like real inferential
power. With only 3 conditions per participant, each individual correlation
is itself very noisy (rho computed from n=3) -- this is exploratory sign-
consistency checking, not a significance test.
"""
from __future__ import annotations

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy import stats

BANDS = ["delta", "theta", "alpha", "beta", "gamma"]
HRV_METRICS = ["lf_hf_reactivity", "rmssd_reactivity", "entropy_reactivity"]
PARTICIPANT_COLOR = {1: "#2a78d6", 2: "#eb6834", 3: "#1baf7a"}


def plot_agreeing_pairs(df: pd.DataFrame, pairs: list[tuple[str, str]], path: str) -> None:
    """One panel per (band, hrv_metric) pair where all 3 participants agree in
    sign. Each participant's 3 condition-points get their own color + a
    least-squares line through just those 3 points (illustrative only, not a
    fit worth trusting statistically at n=3 -- shows the within-person trend
    the sign-agreement table is summarizing numerically)."""
    n = len(pairs)
    ncols = 4
    nrows = int(np.ceil(n / ncols))
    fig, axes = plt.subplots(nrows, ncols, figsize=(4.2 * ncols, 4 * nrows), squeeze=False)

    for ax, (band, metric) in zip(axes.flat, pairs):
        band_col = f"{band}_reactivity"
        for participant, g in df.groupby("participant"):
            g = g.sort_values(band_col)
            x, y = g[band_col].to_numpy(), g[metric].to_numpy()
            ax.scatter(x, y, color=PARTICIPANT_COLOR[participant], s=60,
                       edgecolor="white", linewidth=0.5, label=f"P{participant}", zorder=3)
            if len(x) >= 2 and np.ptp(x) > 0:
                coef = np.polyfit(x, y, 1)
                xs = np.linspace(x.min(), x.max(), 20)
                ax.plot(xs, np.polyval(coef, xs), color=PARTICIPANT_COLOR[participant],
                        linewidth=1.2, alpha=0.6, zorder=2)
            for xi, yi, cond in zip(x, y, g["condition"]):
                ax.annotate(cond, (xi, yi), fontsize=6, xytext=(3, 3), textcoords="offset points")

        ax.axhline(0, color="#9a9a94", linewidth=0.7, linestyle="--")
        ax.axvline(0, color="#9a9a94", linewidth=0.7, linestyle="--")
        ax.set_xlabel(f"{band} reactivity")
        ax.set_ylabel(metric.replace("_", " "))
        ax.set_title(f"{band} x {metric.replace('_reactivity', '')}", fontsize=10)

    for ax in axes.flat[n:]:
        ax.axis("off")

    handles, labels = axes.flat[0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="upper center", ncol=3, bbox_to_anchor=(0.5, 1.03))
    fig.suptitle(
        "Within-participant band-power vs HRV/entropy reactivity\n"
        "(pairings where all 3 participants agree in sign -- lines are illustrative, n=3 per participant)",
        fontsize=11, y=1.09,
    )
    fig.tight_layout()
    fig.savefig(path, dpi=150, bbox_inches="tight")
    plt.close(fig)


def plot_rho_dotplot(out: pd.DataFrame, path: str) -> None:
    """One row per band x HRV-metric pairing, one dot per participant's
    within-person rho, all on a fixed [-1, 1] axis -- avoids the raw-value
    scale/outlier distortion of the scatter-panel version, and puts the
    actual finding (does the sign agree across participants) front and
    center rather than requiring a separate look-up table."""
    metric_order = ["lf_hf_reactivity", "rmssd_reactivity", "entropy_reactivity"]
    out = out.copy()
    out["metric_rank"] = out["hrv_metric"].map({m: i for i, m in enumerate(metric_order)})
    out = out.sort_values(["metric_rank", "band"], ascending=[True, True]).reset_index(drop=True)
    out["row_label"] = out["band"] + " x " + out["hrv_metric"].str.replace("_reactivity", "")

    fig, ax = plt.subplots(figsize=(7, 0.5 * len(out) + 1.5))
    y = np.arange(len(out))

    # With n=3 conditions, rho only takes 5 possible values (-1,-0.5,0,0.5,1),
    # so two participants often tie exactly -- a small fixed vertical offset
    # per participant keeps ties from silently overlapping into invisibility.
    offsets = {1: -0.18, 2: 0.0, 3: 0.18}
    for participant, color in PARTICIPANT_COLOR.items():
        col = f"rho_p{participant}"
        ax.scatter(out[col], y + offsets[participant], color=color, s=70,
                   edgecolor="white", linewidth=0.6, label=f"P{participant}", zorder=3)

    for yi, agree in zip(y, out["all_agree_sign"]):
        if agree:
            ax.axhspan(yi - 0.4, yi + 0.4, color="#f0f0f0", zorder=0)

    ax.axvline(0, color="#9a9a94", linewidth=1, linestyle="--", zorder=1)
    ax.set_yticks(y)
    ax.set_yticklabels(out["row_label"])
    ax.invert_yaxis()
    ax.set_xlim(-1.15, 1.15)
    ax.set_xlabel("Within-participant Spearman rho (n=3 conditions)")
    ax.set_title(
        "Band-power vs HRV/entropy reactivity: within-participant correlation, per pairing\n"
        "(shaded rows = all 3 participants agree in sign)",
        fontsize=11,
    )
    ax.legend(loc="upper left", bbox_to_anchor=(1.01, 1.0))
    fig.tight_layout()
    fig.savefig(path, dpi=150, bbox_inches="tight")
    plt.close(fig)


def main():
    df = pd.read_csv("output/group_bandpower_hrv_merged.csv")

    rows = []
    for band in BANDS:
        band_col = f"{band}_reactivity"
        for metric in HRV_METRICS:
            per_participant = {}
            for participant, g in df.groupby("participant"):
                rho, p = stats.spearmanr(g[band_col], g[metric])
                per_participant[participant] = rho

            signs = [1 if r > 0 else (-1 if r < 0 else 0) for r in per_participant.values()]
            agree = len(set(s for s in signs if s != 0)) <= 1 and any(s != 0 for s in signs)

            rows.append({
                "band": band,
                "hrv_metric": metric,
                **{f"rho_p{p}": per_participant.get(p) for p in sorted(df["participant"].unique())},
                "all_agree_sign": agree,
            })

    out = pd.DataFrame(rows)
    pd.set_option("display.width", 160)
    pd.set_option("display.max_columns", 20)
    print(out.round(3).to_string(index=False))

    agreeing = out[out["all_agree_sign"]]
    print(f"\n{len(agreeing)}/{len(out)} band x HRV-metric pairings have all 3 participants agreeing in sign:")
    print(agreeing[["band", "hrv_metric"]].to_string(index=False))

    out.to_csv("output/bandpower_hrv_within_participant.csv", index=False)
    print("\nSaved: output/bandpower_hrv_within_participant.csv")

    pairs = list(zip(agreeing["band"], agreeing["hrv_metric"]))
    fig_path = "output/bandpower_hrv_within_participant.png"
    plot_agreeing_pairs(df, pairs, fig_path)
    print(f"Saved: {fig_path}")

    dotplot_path = "output/bandpower_hrv_within_participant_dotplot.png"
    plot_rho_dotplot(out, dotplot_path)
    print(f"Saved: {dotplot_path}")


if __name__ == "__main__":
    main()
