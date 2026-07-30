"""
Performance metrics for TaskSwitch, MIST, and ImageViewing data.

Run with analysis/ as the working directory (or analysis/ on sys.path).
"""
from __future__ import annotations

from pathlib import Path

import pandas as pd

from loader import (
    load_baseline_phase,
    load_image_viewing,
    load_mist,
    load_phase_timeline,
    load_task_switch,
    session_conditions,
)

OUTPUT_DIR = Path(__file__).resolve().parent / "output"


def _phase_role(name: str) -> str:
    if "baseline" in name.lower() or "pre-experiment" in name.lower():
        return "baseline"
    if "post-stress" in name.lower():
        return "post-stress"
    if "recovery" in name.lower():
        return "recovery"
    return name


def compute_task_switch_metrics() -> pd.DataFrame:
    ts = load_task_switch()
    timeline = pd.concat([load_baseline_phase(), load_phase_timeline()], ignore_index=True)
    phase_lookup = timeline.dropna(subset=["data_file"]).set_index("data_file")

    rows = []
    for source_file, g in ts.groupby("source_file"):
        phase = phase_lookup.loc[source_file]
        session = phase["session"]
        condition = phase["condition"]
        phase_role = _phase_role(phase["name"])

        # Convention: timed-out trials are scored as incorrect (not excluded from
        # the accuracy denominator) -- this matches how task-switch/flanker
        # paradigms typically define accuracy, since a non-response under time
        # pressure is itself an error the manipulation may be inducing.
        n_trials = len(g)
        accuracy_pct = 100 * g["accuracy"].sum() / n_trials

        correct = g[(g["accuracy"] == 1) & (g["timed_out"] == 0)]
        mean_rt_correct_s = correct["rt"].mean()

        switch_rt = correct.loc[correct["is_switch"] == 1, "rt"].mean()
        repeat_rt = correct.loc[correct["is_switch"] == 0, "rt"].mean()
        switch_cost_rt_s = switch_rt - repeat_rt

        switch_mask = g["is_switch"] == 1
        repeat_mask = g["is_switch"] == 0
        switch_acc = 100 * g.loc[switch_mask, "accuracy"].mean()
        repeat_acc = 100 * g.loc[repeat_mask, "accuracy"].mean()
        switch_cost_acc_pct = repeat_acc - switch_acc

        incong_rt = correct.loc[correct["congruent"] == 0, "rt"].mean()
        cong_rt = correct.loc[correct["congruent"] == 1, "rt"].mean()
        congruency_effect_rt_s = incong_rt - cong_rt

        cong_acc = 100 * g.loc[g["congruent"] == 1, "accuracy"].mean()
        incong_acc = 100 * g.loc[g["congruent"] == 0, "accuracy"].mean()
        congruency_effect_acc_pct = cong_acc - incong_acc

        rows.append(dict(
            session=session,
            condition=condition,
            phase_role=phase_role,
            n_trials=n_trials,
            accuracy_pct=accuracy_pct,
            mean_rt_correct_s=mean_rt_correct_s,
            switch_cost_rt_s=switch_cost_rt_s,
            switch_cost_acc_pct=switch_cost_acc_pct,
            congruency_effect_rt_s=congruency_effect_rt_s,
            congruency_effect_acc_pct=congruency_effect_acc_pct,
        ))

    return pd.DataFrame(rows).sort_values(["session", "phase_role"]).reset_index(drop=True)


def compute_mist_metrics() -> pd.DataFrame:
    mist = load_mist()
    conditions = session_conditions()

    rows = []
    for (source_file, block), g in mist.groupby(["source_file", "block"]):
        session = g["session"].iloc[0]
        condition = conditions[session]
        n_trials = len(g)
        answered = g[g["answered"] == 1]
        rows.append(dict(
            session=session,
            condition=condition,
            block=block,
            n_trials=n_trials,
            accuracy_pct=100 * g["accuracy"].sum() / n_trials,
            mean_rt_s=answered["rt"].mean(),
            pct_unanswered=100 * (g["answered"] == 0).sum() / n_trials,
        ))

    return pd.DataFrame(rows).sort_values(["session", "block"]).reset_index(drop=True)


def compute_image_viewing_summary() -> pd.DataFrame:
    # No rating column is collected -- ImageViewing_*.csv only records which
    # image/category was shown and its onset/offset. So the summary here is
    # a viewing-time / composition check per session x category rather than
    # an affective rating.
    iv = load_image_viewing()
    iv["duration_s"] = (iv["offset_time"] - iv["onset_time"]).dt.total_seconds()

    rows = []
    for (session, category), g in iv.groupby(["session", "category"]):
        condition = g["image_set"].iloc[0]
        rows.append(dict(
            session=session,
            condition=condition,
            category=category,
            n_images=len(g),
            mean_duration_s=g["duration_s"].mean(),
            total_duration_s=g["duration_s"].sum(),
        ))

    return pd.DataFrame(rows).sort_values(["session", "category"]).reset_index(drop=True)


if __name__ == "__main__":
    OUTPUT_DIR.mkdir(exist_ok=True)

    task_switch_metrics = compute_task_switch_metrics()
    mist_metrics = compute_mist_metrics()
    image_viewing_summary = compute_image_viewing_summary()

    print("=== Task-Switch metrics ===")
    print(task_switch_metrics.to_string(index=False))
    print("\n=== MIST metrics ===")
    print(mist_metrics.to_string(index=False))
    print("\n=== Image Viewing summary ===")
    print(image_viewing_summary.to_string(index=False))

    task_switch_metrics.to_csv(OUTPUT_DIR / "task_switch_metrics.csv", index=False)
    mist_metrics.to_csv(OUTPUT_DIR / "mist_metrics.csv", index=False)
    image_viewing_summary.to_csv(OUTPUT_DIR / "image_viewing_summary.csv", index=False)
