"""
Group-level (P1 + P2 + P3) HR/HRV analysis.

Question: does the stress condition (task phase: pre-stress baseline -> MIST
stress -> recovery) modulate heart rate / HRV consistently across all 3
participants?

Each participant ran the same phase structure per session (phase_num 1 =
"Blank baseline" pre-stress, 2 = MIST stress, 5 = "Blank screen" recovery) but
in a different, participant-specific order of IAPS conditions (see
data/metadata/participant_conditions.json). This script pools across
participants by *condition name*, not session number, and treats each
participant as one repeated-measures block: 3 conditions (neutral / positive
/ negative) were run by all 3 participants and support a (still small, n=3)
non-parametric within-subject test; P3's 4th condition ("sham") is unique to
P3 and reported descriptively only.
"""
from __future__ import annotations

import os

import numpy as np
import pandas as pd
from scipy import stats

import loader
from hrv import compute_phase_hrv_table

OUT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "output")

PARTICIPANTS = ["1", "2", "3"]
SHARED_CONDITIONS = ["neutral", "positive", "negative"]

BASELINE_PHASE_NUM = 1  # "Blank baseline (120 s)", pre-stress
STRESS_PHASE_NUM = 2    # "MIST L5", the stress task itself
RECOVERY_PHASE_NUM = 5  # "Blank screen (300 s)", post-stress recovery


def per_participant_condition_table(participant: str) -> pd.DataFrame:
    loader.set_participant(participant)
    phases = compute_phase_hrv_table()
    phases = phases[phases["condition"] != "baseline"]  # drop the ses1 task-switch baseline row

    rows = []
    for condition, grp in phases.groupby("condition"):
        by_phase = grp.set_index("phase_num")

        def get(phase_num, col):
            return by_phase.loc[phase_num, col] if phase_num in by_phase.index else np.nan

        baseline_hr = get(BASELINE_PHASE_NUM, "mean_hr_bpm")
        stress_hr = get(STRESS_PHASE_NUM, "mean_hr_bpm")
        recovery_hr = get(RECOVERY_PHASE_NUM, "mean_hr_bpm")
        baseline_rmssd = get(BASELINE_PHASE_NUM, "rmssd_ms")
        stress_rmssd = get(STRESS_PHASE_NUM, "rmssd_ms")
        recovery_rmssd = get(RECOVERY_PHASE_NUM, "rmssd_ms")
        baseline_entropy = get(BASELINE_PHASE_NUM, "shannon_entropy_norm")
        stress_entropy = get(STRESS_PHASE_NUM, "shannon_entropy_norm")
        recovery_entropy = get(RECOVERY_PHASE_NUM, "shannon_entropy_norm")
        baseline_lf_hf = get(BASELINE_PHASE_NUM, "lf_hf_ratio")
        stress_lf_hf = get(STRESS_PHASE_NUM, "lf_hf_ratio")
        recovery_lf_hf = get(RECOVERY_PHASE_NUM, "lf_hf_ratio")

        hr_reactivity = stress_hr - baseline_hr
        rmssd_reactivity = stress_rmssd - baseline_rmssd
        entropy_reactivity = stress_entropy - baseline_entropy
        lf_hf_reactivity = stress_lf_hf - baseline_lf_hf
        hr_recovery_pct = (
            (stress_hr - recovery_hr) / hr_reactivity * 100
            if hr_reactivity not in (0, np.nan) and not np.isnan(hr_reactivity)
            else np.nan
        )

        rows.append(dict(
            participant=participant,
            condition=condition,
            baseline_hr=baseline_hr,
            stress_hr=stress_hr,
            recovery_hr=recovery_hr,
            hr_reactivity=hr_reactivity,
            hr_recovery_pct=hr_recovery_pct,
            baseline_rmssd=baseline_rmssd,
            stress_rmssd=stress_rmssd,
            recovery_rmssd=recovery_rmssd,
            rmssd_reactivity=rmssd_reactivity,
            baseline_entropy=baseline_entropy,
            stress_entropy=stress_entropy,
            recovery_entropy=recovery_entropy,
            entropy_reactivity=entropy_reactivity,
            baseline_lf_hf=baseline_lf_hf,
            stress_lf_hf=stress_lf_hf,
            recovery_lf_hf=recovery_lf_hf,
            lf_hf_reactivity=lf_hf_reactivity,
        ))
    return pd.DataFrame(rows)


def build_group_table() -> pd.DataFrame:
    tables = [per_participant_condition_table(p) for p in PARTICIPANTS]
    return pd.concat(tables, ignore_index=True)


def shared_condition_stats(group: pd.DataFrame, metric: str) -> dict:
    """Friedman test (condition as within-subject factor, participant as
    block) + pairwise Wilcoxon, restricted to the 3 conditions all 3
    participants ran."""
    wide = (
        group[group["condition"].isin(SHARED_CONDITIONS)]
        .pivot(index="participant", columns="condition", values=metric)
        .reindex(columns=SHARED_CONDITIONS)
    )
    neutral, positive, negative = wide["neutral"].values, wide["positive"].values, wide["negative"].values

    fr_stat, fr_p = stats.friedmanchisquare(neutral, positive, negative)

    def wilcoxon_safe(a, b, label):
        if np.all(a == b):
            return {"label": label, "W": np.nan, "p": 1.0, "note": "identical"}
        try:
            w, p = stats.wilcoxon(a, b)
            return {"label": label, "W": w, "p": p}
        except ValueError as e:
            return {"label": label, "W": np.nan, "p": np.nan, "note": str(e)}

    pairwise = [
        wilcoxon_safe(positive, neutral, "positive - neutral"),
        wilcoxon_safe(negative, neutral, "negative - neutral"),
        wilcoxon_safe(positive, negative, "positive - negative"),
    ]
    return dict(metric=metric, wide=wide, friedman_chi2=fr_stat, friedman_p=fr_p, pairwise=pairwise)


def main():
    group = build_group_table()
    os.makedirs(OUT_DIR, exist_ok=True)

    print("=" * 78)
    print("Group HR/HRV table (P1, P2, P3 x condition)")
    print("=" * 78)
    print(group.round(2).to_string(index=False))
    print()

    metrics = ["hr_reactivity", "rmssd_reactivity", "hr_recovery_pct", "entropy_reactivity"]
    for metric in metrics:
        print(f"-- {metric}: Friedman + Wilcoxon across shared conditions {SHARED_CONDITIONS} --")
        res = shared_condition_stats(group, metric)
        print(res["wide"].round(2).to_string())
        print(f"  Friedman chi2={res['friedman_chi2']:.3f}, p={res['friedman_p']:.4f}, n_blocks(participants)=3")
        for row in res["pairwise"]:
            note = f" ({row['note']})" if "note" in row else ""
            print(f"  Wilcoxon {row['label']}: W={row['W']}, p={row['p']}{note}")
        print()

    sham = group[group["condition"] == "sham"]
    if not sham.empty:
        print("-- 'sham' condition (P3 only, descriptive, not part of the shared-condition tests) --")
        print(sham.round(2).to_string(index=False))
        print()

    group_path = os.path.join(OUT_DIR, "group_hr_condition_summary.csv")
    group.to_csv(group_path, index=False)
    print(f"Saved: {group_path}")

    try:
        import matplotlib.pyplot as plt
        fig, axes = plt.subplots(1, 2, figsize=(11, 5))
        for ax, metric, title in zip(
            axes, ["hr_reactivity", "rmssd_reactivity"],
            ["HR reactivity (stress - baseline, bpm)", "RMSSD reactivity (stress - baseline, ms)"],
        ):
            wide = (
                group[group["condition"].isin(SHARED_CONDITIONS)]
                .pivot(index="participant", columns="condition", values=metric)
                .reindex(columns=SHARED_CONDITIONS)
            )
            x = np.arange(len(SHARED_CONDITIONS))
            for participant in wide.index:
                ax.plot(x, wide.loc[participant].values, marker="o", label=f"P{participant}")
            ax.set_xticks(x)
            ax.set_xticklabels(SHARED_CONDITIONS)
            ax.axhline(0, color="grey", linewidth=0.8, linestyle="--")
            ax.set_title(title)
            ax.legend()
        fig.tight_layout()
        fig_path = os.path.join(OUT_DIR, "group_hr_reactivity.png")
        fig.savefig(fig_path, dpi=150)
        print(f"Saved: {fig_path}")
    except ImportError:
        pass


if __name__ == "__main__":
    main()
