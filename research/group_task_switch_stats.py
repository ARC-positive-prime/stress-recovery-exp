"""
Statistical analysis of Task-Switch performance across P1/P2/P3, beyond the
raw trajectory plots in group_visualizations.py::plot_task_switch_panel().

1. Repeated-measures test (Friedman + Wilcoxon, participant=block, n=3)
   across the 3 shared conditions, on the post-stress phase -- the only
   phase that exists per-condition ("baseline" is a single ses1
   pre-experiment value, common to all of a participant's conditions).
2. Recovery of performance: post-stress -> recovery change per metric.
3. Inverse Efficiency Score (IES = RT / accuracy): a standard switch-cost/
   congruency-effect composite that disentangles a genuine performance cost
   from a speed-accuracy tradeoff. Computed from raw trials (loader.
   load_task_switch()), not from the already-averaged summary columns in
   performance.py, since IES must be computed per trial-group before
   differencing -- combining separately-averaged RT and accuracy after the
   fact is not equivalent to averaging IES itself.
"""
from __future__ import annotations

import os

import numpy as np
import pandas as pd
from scipy import stats

import loader
from group_hr_analysis import PARTICIPANTS, SHARED_CONDITIONS
from group_visualizations import PHASE_ORDER, build_task_switch_group_table
from loader import load_baseline_phase, load_phase_timeline, load_task_switch
from performance import _phase_role

OUT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "output")


# ---------------------------------------------------------------------------
# 1. Repeated-measures test across shared conditions (post-stress phase)
# ---------------------------------------------------------------------------

def shared_condition_stats(long_df: pd.DataFrame, metric: str, phase_role: str) -> dict:
    """Friedman + pairwise Wilcoxon across the 3 shared conditions, for one
    phase_role, participant=block (n=3). Mirrors group_hr_analysis.py's
    shared_condition_stats()."""
    sub = long_df[long_df["phase_role"] == phase_role]
    wide = (
        sub[sub["condition"].isin(SHARED_CONDITIONS)]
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
    return dict(metric=metric, phase_role=phase_role, wide=wide, friedman_chi2=fr_stat, friedman_p=fr_p, pairwise=pairwise)


# ---------------------------------------------------------------------------
# 2. Recovery of performance (post-stress -> recovery)
# ---------------------------------------------------------------------------

def recovery_change_table(ts_group: pd.DataFrame) -> pd.DataFrame:
    metrics = ["accuracy_pct", "mean_rt_correct_s", "switch_cost_rt_s", "congruency_effect_rt_s"]
    post = ts_group[ts_group["phase_role"] == "post-stress"].set_index(["participant", "condition"])[metrics]
    rec = ts_group[ts_group["phase_role"] == "recovery"].set_index(["participant", "condition"])[metrics]
    delta = (rec - post).add_suffix("_recovery_delta")
    return delta.reset_index()


# ---------------------------------------------------------------------------
# 3. Inverse Efficiency Score, computed from raw trials
# ---------------------------------------------------------------------------

def compute_task_switch_ies_metrics() -> pd.DataFrame:
    ts = load_task_switch()
    timeline = pd.concat([load_baseline_phase(), load_phase_timeline()], ignore_index=True)
    phase_lookup = timeline.dropna(subset=["data_file"]).set_index("data_file")

    def ies(g: pd.DataFrame) -> float:
        """IES for one trial group: mean RT of correct trials / proportion correct."""
        acc = g["accuracy"].mean()
        correct_rt = g.loc[(g["accuracy"] == 1) & (g["timed_out"] == 0), "rt"].mean()
        return correct_rt / acc if acc > 0 else np.nan

    rows = []
    for source_file, g in ts.groupby("source_file"):
        phase = phase_lookup.loc[source_file]
        switch_ies = ies(g[g["is_switch"] == 1])
        repeat_ies = ies(g[g["is_switch"] == 0])
        cong_ies = ies(g[g["congruent"] == 1])
        incong_ies = ies(g[g["congruent"] == 0])

        rows.append(dict(
            session=phase["session"],
            condition=phase["condition"],
            phase_role=_phase_role(phase["name"]),
            switch_ies=switch_ies,
            repeat_ies=repeat_ies,
            switch_cost_ies=switch_ies - repeat_ies,
            congruent_ies=cong_ies,
            incongruent_ies=incong_ies,
            congruency_effect_ies=incong_ies - cong_ies,
        ))
    return pd.DataFrame(rows).sort_values(["session", "phase_role"]).reset_index(drop=True)


def build_ies_group_table() -> pd.DataFrame:
    frames = []
    for p in PARTICIPANTS:
        loader.set_participant(p)
        ies_df = compute_task_switch_ies_metrics()
        ies_df["participant"] = p
        frames.append(ies_df)
    combined = pd.concat(frames, ignore_index=True)
    return combined[combined["phase_role"].isin(PHASE_ORDER)].reset_index(drop=True)


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    ts_group = build_task_switch_group_table()
    ies_group = build_ies_group_table()

    print("=" * 78)
    print("1. Repeated-measures test across shared conditions (post-stress phase)")
    print("=" * 78)
    for metric in ["switch_cost_rt_s", "congruency_effect_rt_s", "accuracy_pct", "mean_rt_correct_s"]:
        res = shared_condition_stats(ts_group, metric, "post-stress")
        print(f"\n-- {metric} --")
        print(res["wide"].round(3).to_string())
        print(f"Friedman chi2={res['friedman_chi2']:.3f}, p={res['friedman_p']:.4f}, n_blocks(participants)=3")
        for row in res["pairwise"]:
            note = f" ({row['note']})" if "note" in row else ""
            print(f"  Wilcoxon {row['label']}: W={row['W']}, p={row['p']}{note}")

    print()
    print("=" * 78)
    print("2. Recovery of performance: post-stress -> recovery delta")
    print("=" * 78)
    delta = recovery_change_table(ts_group)
    print(delta.round(3).to_string(index=False))
    delta_path = os.path.join(OUT_DIR, "group_task_switch_recovery_delta.csv")
    delta.to_csv(delta_path, index=False)
    print(f"\nSaved: {delta_path}")

    print()
    print("=" * 78)
    print("3. Inverse Efficiency Score (IES = RT / accuracy)")
    print("=" * 78)
    print(ies_group.round(3).to_string(index=False))
    ies_path = os.path.join(OUT_DIR, "group_task_switch_ies.csv")
    ies_group.to_csv(ies_path, index=False)
    print(f"\nSaved: {ies_path}")

    print("\n-- switch_cost_ies / congruency_effect_ies: Friedman + Wilcoxon (post-stress) --")
    for metric in ["switch_cost_ies", "congruency_effect_ies"]:
        res = shared_condition_stats(ies_group, metric, "post-stress")
        print(f"\n-- {metric} --")
        print(res["wide"].round(3).to_string())
        print(f"Friedman chi2={res['friedman_chi2']:.3f}, p={res['friedman_p']:.4f}, n_blocks(participants)=3")
        for row in res["pairwise"]:
            note = f" ({row['note']})" if "note" in row else ""
            print(f"  Wilcoxon {row['label']}: W={row['W']}, p={row['p']}{note}")


if __name__ == "__main__":
    main()
