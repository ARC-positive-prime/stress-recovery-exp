"""
Group-level (P1 + P2 + P3) cross-modal correlation: EEG frontal band-power
reactivity vs. HRV/entropy reactivity.

Motivation: a prior session's frontal band-power analysis (eeg_bands.py)
found beta/gamma bands show the clearest condition separation, but which
condition separates (neutral/positive/negative) varies by participant. This
script asks whether that EEG story agrees with the physiological stress
signal already captured in HR/RMSSD/entropy reactivity (group_hr_analysis.py)
-- i.e. does a participant x condition combination with strong band-power
reactivity also show strong HR/RMSSD/entropy reactivity?

Band-power reactivity is defined exactly like HR/RMSSD/entropy reactivity in
group_hr_analysis.py: mean value during the "mist_stress" phase minus mean
value during the "blank_baseline" phase, per participant x condition. Because
the band-power epoched CSVs (eeg_bands.py) store each band already as a raw
power value (not yet a baseline ratio), here each band is first converted to
a ratio-to-that-condition's-own-blank_baseline-mean (matching the plotting
convention already used in eeg_bands.py's plot_band_power_trajectory), and
outlier epochs ({band}_is_outlier) are excluded before averaging.

Note: {band}_baseline_ratio comes out at exactly 1.0 for every row, not just
approximately -- this is an algebraic identity, not a computation artifact.
baseline_ratio is defined as mean(x_i / mean(x)) over the same (outlier-
filtered) set of blank_baseline epochs x used to compute mean(x) itself, and
mean(x_i / mean(x)) = mean(x) / mean(x) = 1 exactly, regardless of outlier
filtering or epoch-to-epoch variance. It is retained as an explicit column
(rather than assumed/hardcoded) so this is verified rather than assumed, per
the task's instruction -- but it carries no information; only stress_ratio
and reactivity vary.

Restricted to the 3 shared conditions (neutral/positive/negative) run by all
3 participants for the correlation analysis -- P3's "sham" condition is
unique to P3 and reported descriptively only, same convention as
group_hr_analysis.py/group_visualizations.py.
"""
from __future__ import annotations

import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy import stats

from eeg_bands import BANDS
from group_hr_analysis import SHARED_CONDITIONS, build_group_table
from group_visualizations import PARTICIPANT_COLOR

OUT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "output")

PARTICIPANTS = ["1", "2", "3"]
BAND_NAMES = list(BANDS)


def _condition_band_reactivity(df: pd.DataFrame, condition: str) -> dict:
    """For one participant's epoched band-power table already filtered to one
    condition: for each band, compute the mean ratio-to-blank_baseline-mean
    during blank_baseline itself (baseline_ratio, expected ~1.0) and during
    mist_stress (stress_ratio), and their difference (reactivity). Outlier
    epochs for that band are excluded from every mean."""
    sub = df[df["condition"] == condition]
    baseline = sub[sub["phase"] == "blank_baseline"]
    stress = sub[sub["phase"] == "mist_stress"]

    row = {}
    for band in BAND_NAMES:
        outlier_col = f"{band}_is_outlier"
        base_clean = baseline.loc[~baseline[outlier_col], band]
        base_mean = base_clean.mean()
        if not np.isfinite(base_mean) or base_mean == 0:
            row[f"{band}_baseline_ratio"] = np.nan
            row[f"{band}_stress_ratio"] = np.nan
            row[f"{band}_reactivity"] = np.nan
            continue

        stress_clean = stress.loc[~stress[outlier_col], band]
        baseline_ratio = (base_clean / base_mean).mean()
        stress_ratio = (stress_clean / base_mean).mean() if len(stress_clean) else np.nan

        row[f"{band}_baseline_ratio"] = baseline_ratio
        row[f"{band}_stress_ratio"] = stress_ratio
        row[f"{band}_reactivity"] = stress_ratio - baseline_ratio if np.isfinite(stress_ratio) else np.nan
    return row


def build_band_power_reactivity_table() -> pd.DataFrame:
    """One row per participant x condition (all conditions each participant
    ran, including P3's 'sham'), with per-band baseline_ratio/stress_ratio/
    reactivity columns."""
    epoched_paths = {
        "1": os.path.join(OUT_DIR, "frontal_band_power_epoched_p1.csv"),
        "2": os.path.join(OUT_DIR, "frontal_band_power_epoched_p2.csv"),
        "3": os.path.join(OUT_DIR, "frontal_band_power_epoched_p3.csv"),
    }
    rows = []
    for p, path in epoched_paths.items():
        df = pd.read_csv(path)
        for condition in df["condition"].unique():
            row = {"participant": p, "condition": condition}
            row.update(_condition_band_reactivity(df, condition))
            rows.append(row)
    return pd.DataFrame(rows)


def build_merged_table(band_group: pd.DataFrame, hrv_group: pd.DataFrame) -> pd.DataFrame:
    keep_hrv_cols = ["participant", "condition", "lf_hf_reactivity", "rmssd_reactivity", "entropy_reactivity"]
    return band_group.merge(hrv_group[keep_hrv_cols], on=["participant", "condition"], how="inner")


PAIRINGS = [
    ("beta_reactivity", "lf_hf_reactivity"),
    ("gamma_reactivity", "lf_hf_reactivity"),
    ("beta_reactivity", "entropy_reactivity"),
    ("gamma_reactivity", "entropy_reactivity"),
    ("alpha_reactivity", "entropy_reactivity"),
    ("beta_reactivity", "rmssd_reactivity"),
    ("gamma_reactivity", "rmssd_reactivity"),
    ("alpha_reactivity", "lf_hf_reactivity"),
    ("alpha_reactivity", "rmssd_reactivity"),
    ("theta_reactivity", "lf_hf_reactivity"),
    ("theta_reactivity", "entropy_reactivity"),
    ("delta_reactivity", "lf_hf_reactivity"),
    ("delta_reactivity", "entropy_reactivity"),
]

PLOT_PANELS = [
    ("beta_reactivity", "lf_hf_reactivity", "Beta reactivity", "LF/HF reactivity"),
    ("gamma_reactivity", "lf_hf_reactivity", "Gamma reactivity", "LF/HF reactivity"),
    ("beta_reactivity", "entropy_reactivity", "Beta reactivity", "Entropy reactivity"),
    ("gamma_reactivity", "entropy_reactivity", "Gamma reactivity", "Entropy reactivity"),
    ("alpha_reactivity", "entropy_reactivity", "Alpha reactivity", "Entropy reactivity"),
]


def compute_all_correlations(merged: pd.DataFrame, shared_only: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for band_metric, hrv_metric in PAIRINGS:
        sub = shared_only[[band_metric, hrv_metric]].dropna()
        n = len(sub)
        if n >= 3:
            rho, p = stats.spearmanr(sub[band_metric], sub[hrv_metric])
            n_agree = int((np.sign(sub[band_metric]) == np.sign(sub[hrv_metric])).sum())
        else:
            rho, p, n_agree = np.nan, np.nan, np.nan
        rows.append(dict(band_metric=band_metric, hrv_metric=hrv_metric, rho=rho, p=p, n=n,
                          n_sign_agree=n_agree, notable=bool(np.isfinite(rho) and abs(rho) > 0.5)))
    return pd.DataFrame(rows)


def plot_bandpower_vs_hrv(shared_only: pd.DataFrame, path: str) -> None:
    n_panels = len(PLOT_PANELS)
    n_cols = 3
    n_rows = int(np.ceil(n_panels / n_cols))
    fig, axes = plt.subplots(n_rows, n_cols, figsize=(6 * n_cols, 5.2 * n_rows))
    axes = np.atleast_1d(axes).flatten()

    for ax, (band_metric, hrv_metric, xlabel, ylabel) in zip(axes, PLOT_PANELS):
        sub = shared_only[["participant", "condition", band_metric, hrv_metric]].dropna()
        for participant, g in sub.groupby("participant"):
            ax.scatter(
                g[band_metric], g[hrv_metric], s=70,
                color=PARTICIPANT_COLOR[participant], label=f"P{participant}",
                edgecolor="white", linewidth=0.5,
            )
            for _, r in g.iterrows():
                ax.annotate(r["condition"], (r[band_metric], r[hrv_metric]), fontsize=7,
                            xytext=(4, 4), textcoords="offset points")

        if len(sub) >= 3:
            rho, p = stats.spearmanr(sub[band_metric], sub[hrv_metric])
            ax.set_title(f"rho={rho:.2f}, p={p:.3f}, n={len(sub)} (exploratory)", fontsize=10)

        ax.axhline(0, color="#9a9a94", linewidth=0.8, linestyle="--")
        ax.axvline(0, color="#9a9a94", linewidth=0.8, linestyle="--")
        ax.set_xlabel(xlabel)
        ax.set_ylabel(ylabel)
        ax.legend(fontsize=8)

    for ax in axes[n_panels:]:
        ax.axis("off")

    fig.suptitle(
        "Frontal band-power reactivity vs. HRV/entropy reactivity (stress - baseline)\n"
        "n=9 (3 participants x 3 shared conditions), exploratory only",
        fontsize=12,
    )
    fig.tight_layout(rect=(0, 0, 1, 0.93))
    fig.savefig(path, dpi=150)
    plt.close(fig)


def main():
    os.makedirs(OUT_DIR, exist_ok=True)

    band_group = build_band_power_reactivity_table()
    band_path = os.path.join(OUT_DIR, "group_band_power_reactivity.csv")
    band_group.to_csv(band_path, index=False)
    print(f"Saved: {band_path}")
    print(band_group.round(4).to_string(index=False))
    print()

    hrv_group = build_group_table()
    merged = build_merged_table(band_group, hrv_group)
    merged_path = os.path.join(OUT_DIR, "group_bandpower_hrv_merged.csv")
    merged.to_csv(merged_path, index=False)
    print(f"Saved: {merged_path}")

    if merged.empty or merged.drop(columns=["participant", "condition"]).isna().all(axis=None):
        raise RuntimeError("Merged band-power/HRV table is empty or all-NaN -- aborting before plotting.")

    shared_only = merged[merged["condition"].isin(SHARED_CONDITIONS)].reset_index(drop=True)
    print(f"Shared-condition rows (neutral/positive/negative, all 3 participants): n={len(shared_only)}")
    print(shared_only.round(4).to_string(index=False))
    print()

    corr_table = compute_all_correlations(merged, shared_only)
    print("=" * 90)
    print("All band-power-reactivity x HRV/entropy-reactivity pairings (Spearman, shared conditions only)")
    print("=" * 90)
    print(corr_table.round(4).to_string(index=False))
    print()

    notable = corr_table[corr_table["notable"]]
    if not notable.empty:
        print("Notable (|rho| > 0.5) -- still exploratory at n<=9, sign-agreement count matters more than p here:")
        for _, r in notable.iterrows():
            print(f"  {r['band_metric']} vs {r['hrv_metric']}: rho={r['rho']:.2f}, p={r['p']:.3f}, "
                  f"n={int(r['n'])}, {int(r['n_sign_agree'])}/{int(r['n'])} points agree in sign")
    else:
        print("No pairing reached |rho| > 0.5.")
    print()

    sham_rows = merged[merged["condition"] == "sham"]
    if not sham_rows.empty:
        print("-- 'sham' condition (P3 only, descriptive only, excluded from correlations above) --")
        print(sham_rows.round(4).to_string(index=False))
        print()

    fig_path = os.path.join(OUT_DIR, "group_bandpower_vs_hrv.png")
    plot_bandpower_vs_hrv(shared_only, fig_path)
    print(f"Saved: {fig_path}")


if __name__ == "__main__":
    main()
