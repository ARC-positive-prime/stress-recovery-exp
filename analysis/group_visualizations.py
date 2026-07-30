"""
Group-level (P1 + P2 + P3) visualization: HRV reactivity + Task-Switch
performance, pooled by condition name (not session number, since condition
order is counterbalanced differently per participant -- see
data/metadata/participant_conditions.json).

Reuses group_hr_analysis.build_group_table() for the HRV side (already
verified against P2's pre-existing single-participant output) and adds the
equivalent pooling for TaskSwitch performance via performance.py.
"""
from __future__ import annotations

import os

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy import stats

import loader
import performance
from group_hr_analysis import SHARED_CONDITIONS, build_group_table

OUT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "output")

PARTICIPANTS = ["1", "2", "3"]
PHASE_ORDER = ["baseline", "post-stress", "recovery"]

# Fixed categorical color per participant (dataviz skill: blue/orange/aqua --
# the 3 slots that validate for all-pairs comparisons, e.g. the scatter plot).
PARTICIPANT_COLOR = {"1": "#2a78d6", "2": "#eb6834", "3": "#1baf7a"}


def build_task_switch_group_table() -> pd.DataFrame:
    frames = []
    for p in PARTICIPANTS:
        loader.set_participant(p)
        ts = performance.compute_task_switch_metrics()
        ts["participant"] = p
        frames.append(ts)
    combined = pd.concat(frames, ignore_index=True)
    return combined[combined["phase_role"].isin(PHASE_ORDER)].reset_index(drop=True)


def _line_panel(ax, wide: pd.DataFrame, x_labels: list[str], title: str, ylabel: str, zero_ref: bool = True):
    x = np.arange(len(x_labels))
    for participant in wide.index:
        ax.plot(
            x, wide.loc[participant].values, marker="o", markersize=6,
            color=PARTICIPANT_COLOR[participant], label=f"P{participant}",
        )
    ax.set_xticks(x)
    ax.set_xticklabels(x_labels)
    if zero_ref:
        ax.axhline(0, color="#9a9a94", linewidth=0.8, linestyle="--")
    ax.set_title(title, fontsize=10)
    ax.set_ylabel(ylabel, fontsize=9)


def plot_hrv_panel(hrv_group: pd.DataFrame, path: str):
    fig, axes = plt.subplots(3, 2, figsize=(11, 12))
    metrics = [
        ("hr_reactivity", "HR reactivity (stress - baseline)", "bpm"),
        ("rmssd_reactivity", "RMSSD reactivity (stress - baseline)", "ms"),
        ("stress_hr", "Mean HR during MIST stress", "bpm"),
        ("stress_rmssd", "Mean RMSSD during MIST stress", "ms"),
        ("entropy_reactivity", "Shannon entropy reactivity (stress - baseline)", "normalized"),
        ("stress_entropy", "Shannon entropy during MIST stress", "normalized"),
    ]
    shared = hrv_group[hrv_group["condition"].isin(SHARED_CONDITIONS)]
    for ax, (metric, title, unit) in zip(axes.flat, metrics):
        wide = shared.pivot(index="participant", columns="condition", values=metric).reindex(columns=SHARED_CONDITIONS)
        _line_panel(ax, wide, SHARED_CONDITIONS, title, unit, zero_ref=metric.endswith("reactivity"))
    axes.flat[0].legend(fontsize=8, loc="best")
    fig.suptitle("Group HRV reactivity by condition (P1, P2, P3)\nP3's 4th condition, \"sham\", omitted here -- not run by P1/P2", fontsize=11)
    fig.tight_layout(rect=(0, 0, 1, 0.93))
    fig.savefig(path, dpi=150)
    plt.close(fig)


def plot_task_switch_panel(ts_group: pd.DataFrame, path: str):
    conditions = [c for c in SHARED_CONDITIONS if c in ts_group["condition"].unique()]
    metrics = [
        ("accuracy_pct", "Accuracy", "%"),
        ("mean_rt_correct_s", "Mean RT (correct)", "s"),
        ("switch_cost_rt_s", "Switch cost (RT)", "s"),
        ("congruency_effect_rt_s", "Congruency effect (RT)", "s"),
    ]
    fig, axes = plt.subplots(len(metrics), len(conditions), figsize=(4 * len(conditions), 3.2 * len(metrics)), sharex=True)
    for row, (metric, title, unit) in enumerate(metrics):
        for col, condition in enumerate(conditions):
            ax = axes[row, col]
            sub = ts_group[ts_group["condition"] == condition]
            wide = sub.pivot(index="participant", columns="phase_role", values=metric).reindex(columns=PHASE_ORDER)
            _line_panel(
                ax, wide, PHASE_ORDER, f"{title} -- {condition}", unit if col == 0 else "",
                zero_ref=metric in ("switch_cost_rt_s", "congruency_effect_rt_s"),
            )
            if row == 0 and col == 0:
                ax.legend(fontsize=8, loc="best")
    fig.suptitle("Task-Switch performance across phases, by condition (P1, P2, P3)", fontsize=12)
    fig.tight_layout(rect=(0, 0, 1, 0.96))
    fig.savefig(path, dpi=150)
    plt.close(fig)


def _performance_change(ts_group: pd.DataFrame, metric: str) -> pd.DataFrame:
    """post-stress value minus that participant's single ses1 baseline value
    for `metric` (task-switch has no per-condition baseline -- see note in
    plot_hrv_vs_performance's docstring, preserved below)."""
    participant_baseline = ts_group[ts_group["phase_role"] == "baseline"].set_index("participant")[metric]
    post_stress = ts_group[(ts_group["phase_role"] == "post-stress") & (ts_group["condition"].isin(SHARED_CONDITIONS))].copy()
    post_stress[f"{metric}_change"] = post_stress[metric] - post_stress["participant"].map(participant_baseline)
    return post_stress[["participant", "condition", f"{metric}_change"]]


def plot_hrv_vs_performance(hrv_group: pd.DataFrame, ts_group: pd.DataFrame, path: str):
    """Descriptive small-multiples scatter: HRV reactivity (HR, entropy) vs.
    task-switch performance change (post-stress - baseline), one point per
    participant x shared-condition (~9 points) per panel. Exploratory only --
    n is small, Spearman rho is annotated, not a claimed causal or
    confirmatory test.

    The task-switch "baseline" phase_role is a single ses1 pre-experiment
    measure per participant (condition == "baseline", not tied to any of
    neutral/positive/negative -- Task-Switch only runs post-stress/recovery
    within a session), so it's the same reference value for all of that
    participant's conditions -- see _performance_change().
    """
    hrv = hrv_group[hrv_group["condition"].isin(SHARED_CONDITIONS)][
        ["participant", "condition", "hr_reactivity", "entropy_reactivity"]
    ]

    panels = [
        ("hr_reactivity", "switch_cost_rt_s", "HR reactivity to MIST stress (bpm)", "Switch-cost change (s)"),
        ("entropy_reactivity", "switch_cost_rt_s", "Entropy reactivity to MIST stress", "Switch-cost change (s)"),
        ("entropy_reactivity", "congruency_effect_rt_s", "Entropy reactivity to MIST stress", "Congruency-effect change (s)"),
    ]

    fig, axes = plt.subplots(1, len(panels), figsize=(6 * len(panels), 5.5))
    for ax, (hrv_metric, perf_metric, xlabel, ylabel) in zip(axes, panels):
        perf = _performance_change(ts_group, perf_metric)
        merged = hrv[["participant", "condition", hrv_metric]].merge(perf, on=["participant", "condition"]).dropna()
        change_col = f"{perf_metric}_change"

        for participant, g in merged.groupby("participant"):
            ax.scatter(
                g[hrv_metric], g[change_col], s=70,
                color=PARTICIPANT_COLOR[participant], label=f"P{participant}", edgecolor="white", linewidth=0.5,
            )
            for _, r in g.iterrows():
                ax.annotate(r["condition"], (r[hrv_metric], r[change_col]), fontsize=7, xytext=(4, 4), textcoords="offset points")

        if len(merged) >= 3:
            rho, p = stats.spearmanr(merged[hrv_metric], merged[change_col])
            ax.set_title(f"rho={rho:.2f}, p={p:.3f}, n={len(merged)} (exploratory)", fontsize=10)

        ax.axhline(0, color="#9a9a94", linewidth=0.8, linestyle="--")
        ax.axvline(0, color="#9a9a94", linewidth=0.8, linestyle="--")
        ax.set_xlabel(xlabel)
        ax.set_ylabel(ylabel)
        ax.legend(fontsize=8)

    fig.suptitle("HRV reactivity vs. task-switch performance change (post-stress - baseline)", fontsize=12)
    fig.tight_layout(rect=(0, 0, 1, 0.95))
    fig.savefig(path, dpi=150)
    plt.close(fig)


def plot_entropy_phase_panel(hrv_group: pd.DataFrame, path: str):
    """Shannon entropy trajectory (baseline -> stress -> recovery), one panel
    per condition (including P3's 'sham', shown descriptively since only P3
    ran it), one line per participant -- same layout as the task-switch phase
    panel, so the two read as a matched pair."""
    conditions = [c for c in [*SHARED_CONDITIONS, "sham"] if c in hrv_group["condition"].unique()]
    entropy_phase_order = ["baseline", "stress", "recovery"]

    fig, axes = plt.subplots(1, len(conditions), figsize=(4 * len(conditions), 4), sharey=True)
    if len(conditions) == 1:
        axes = [axes]
    for ax, condition in zip(axes, conditions):
        sub = hrv_group[hrv_group["condition"] == condition].set_index("participant")
        wide = sub[["baseline_entropy", "stress_entropy", "recovery_entropy"]]
        wide.columns = entropy_phase_order
        _line_panel(ax, wide, entropy_phase_order, condition, "normalized entropy" if ax is axes[0] else "", zero_ref=False)
        if ax is axes[0]:
            ax.legend(fontsize=8, loc="best")
    fig.suptitle("Shannon entropy of RR intervals across phases, by condition (P1, P2, P3)", fontsize=12)
    fig.tight_layout(rect=(0, 0, 1, 0.93))
    fig.savefig(path, dpi=150)
    plt.close(fig)


def main():
    os.makedirs(OUT_DIR, exist_ok=True)

    hrv_group = build_group_table()
    ts_group = build_task_switch_group_table()

    ts_path = os.path.join(OUT_DIR, "group_task_switch_summary.csv")
    ts_group.to_csv(ts_path, index=False)
    print(f"Saved: {ts_path}")
    print(ts_group.round(3).to_string(index=False))
    print()

    hrv_panel_path = os.path.join(OUT_DIR, "group_hrv_panel.png")
    plot_hrv_panel(hrv_group, hrv_panel_path)
    print(f"Saved: {hrv_panel_path}")

    ts_panel_path = os.path.join(OUT_DIR, "group_task_switch_phases.png")
    plot_task_switch_panel(ts_group, ts_panel_path)
    print(f"Saved: {ts_panel_path}")

    joint_path = os.path.join(OUT_DIR, "group_hrv_vs_performance.png")
    plot_hrv_vs_performance(hrv_group, ts_group, joint_path)
    print(f"Saved: {joint_path}")

    entropy_path = os.path.join(OUT_DIR, "group_entropy_phases.png")
    plot_entropy_phase_panel(hrv_group, entropy_path)
    print(f"Saved: {entropy_path}")


if __name__ == "__main__":
    main()
