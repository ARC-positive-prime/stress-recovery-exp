"""
Cross-condition stress-recovery comparison.

Single-participant, within-subject design (n=1 across neutral/positive/negative
image-valence conditions in ses2/3/4, plus a ses1 pre-experiment baseline) --
so this reports descriptive within-subject phase trajectories and effect sizes,
not group-level inferential statistics.
"""
from __future__ import annotations

from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from hrv import compute_hrv_for_window, compute_phase_hrv_table
from loader import condition_sessions, load_phase_timeline, load_zephyr_rr, load_zephyr_summary
from performance import compute_task_switch_metrics

OUTPUT_DIR = Path(__file__).resolve().parent / "output"

PHASE_ORDER = [
    "Pre-experiment baseline",
    "Blank baseline (120 s)",
    "MIST L5",
    "Task-Switch (post-stress)",
    "Image Viewing (neutral)",
    "Image Viewing (positive)",
    "Image Viewing (negative)",
    "Blank screen (300 s)",
    "Task-Switch (recovery)",
]


def build_merged_table() -> pd.DataFrame:
    """One row per phase instance: HRV metrics, plus task-switch performance
    metrics joined on for the phases that are Task-Switch blocks (baseline,
    post-stress, recovery). MIST/ImageViewing/blank phases keep NaN
    performance columns since they're not a task-switch phase."""
    hrv = compute_phase_hrv_table()
    perf = compute_task_switch_metrics()

    perf_role_by_name = {
        "Pre-experiment baseline": "baseline",
        "Task-Switch (post-stress)": "post-stress",
        "Task-Switch (recovery)": "recovery",
    }
    hrv["phase_role"] = hrv["name"].map(perf_role_by_name)

    merged = hrv.merge(
        perf.drop(columns=["condition"]),
        on=["session", "phase_role"],
        how="left",
    )
    return merged


def stress_recovery_effects(merged: pd.DataFrame) -> pd.DataFrame:
    """Per condition (neutral/positive/negative), quantify recovery as the
    change from post-stress to recovery phase for each metric: positive
    delta_rmssd/delta_sdnn = HRV increased (parasympathetic rebound, i.e.
    recovery); positive delta_hr = heart rate dropped (also recovery);
    positive delta_accuracy/negative delta_rt = performance improved."""
    rows = []
    for cond in ["neutral", "positive", "negative"]:
        sub = merged[merged["condition"] == cond]
        post = sub[sub["phase_role"] == "post-stress"].iloc[0]
        rec = sub[sub["phase_role"] == "recovery"].iloc[0]
        mist_block = sub[sub["name"] == "MIST L5"].iloc[0]
        baseline = sub[sub["name"] == "Blank baseline (120 s)"].iloc[0]

        rows.append(dict(
            condition=cond,
            rmssd_baseline=baseline["rmssd_ms"],
            rmssd_mist_stress=mist_block["rmssd_ms"],
            rmssd_post_stress=post["rmssd_ms"],
            rmssd_recovery=rec["rmssd_ms"],
            delta_rmssd_stress_reactivity=mist_block["rmssd_ms"] - baseline["rmssd_ms"],
            delta_rmssd_recovery=rec["rmssd_ms"] - post["rmssd_ms"],
            delta_hr_recovery=post["mean_hr_bpm"] - rec["mean_hr_bpm"],
            delta_accuracy_recovery_pct=rec["accuracy_pct"] - post["accuracy_pct"],
            delta_rt_recovery_s=post["mean_rt_correct_s"] - rec["mean_rt_correct_s"],
            delta_switch_cost_recovery_s=post["switch_cost_rt_s"] - rec["switch_cost_rt_s"],
        ))
    return pd.DataFrame(rows)


def task_switch_numeric_summary(merged: pd.DataFrame) -> pd.DataFrame:
    """Post-stress vs. recovery value, delta (recovery - post-stress, except
    RT where delta is post-stress - recovery so +ve always means 'improved'),
    and percent change vs. the shared pre-experiment (no-stress) baseline, for
    every task-switch metric and condition."""
    metrics = [
        ("accuracy_pct", False),
        ("mean_rt_correct_s", True),
        ("switch_cost_rt_s", False),
        ("switch_cost_acc_pct", False),
        ("congruency_effect_rt_s", False),
        ("congruency_effect_acc_pct", False),
    ]
    baseline_row = merged.loc[merged["condition"] == "baseline"].iloc[0]

    rows = []
    for cond in ["neutral", "positive", "negative"]:
        sub = merged[merged["condition"] == cond]
        post = sub[sub["phase_role"] == "post-stress"].iloc[0]
        rec = sub[sub["phase_role"] == "recovery"].iloc[0]
        for metric, lower_is_better in metrics:
            post_val, rec_val, base_val = post[metric], rec[metric], baseline_row[metric]
            delta = (post_val - rec_val) if lower_is_better else (rec_val - post_val)
            rows.append(dict(
                condition=cond,
                metric=metric,
                pre_experiment_baseline=base_val,
                post_stress=post_val,
                recovery=rec_val,
                delta_recovery_minus_post_stress=delta,
                pct_change_recovery_vs_baseline=(rec_val - base_val) / abs(base_val) * 100 if base_val else np.nan,
            ))
    return pd.DataFrame(rows)


def hrv_baseline_stress_recovery_table(merged: pd.DataFrame) -> pd.DataFrame:
    """SDNN / RMSSD / LF-HF ratio at baseline, stress induction (MIST), and
    recovery, per condition. Baseline = 'Blank baseline (120s)' and recovery =
    'Blank screen (300s)' rather than the Task-Switch blocks, so all three
    phases being compared are passive/no-task windows -- an apples-to-apples
    autonomic comparison uncontaminated by concurrent task-switch cognitive
    load (which the Task-Switch phases would introduce)."""
    rows = []
    for cond in ["neutral", "positive", "negative"]:
        sub = merged[merged["condition"] == cond]
        baseline = sub[sub["name"] == "Blank baseline (120 s)"].iloc[0]
        stress = sub[sub["name"] == "MIST L5"].iloc[0]
        recovery = sub[sub["name"] == "Blank screen (300 s)"].iloc[0]
        for phase_label, row in [("baseline", baseline), ("stress induction", stress), ("recovery", recovery)]:
            rows.append(dict(
                condition=cond,
                phase=phase_label,
                sdnn_ms=row["sdnn_ms"],
                rmssd_ms=row["rmssd_ms"],
                lf_power_ms2=row["lf_power_ms2"],
                hf_power_ms2=row["hf_power_ms2"],
                lf_hf_ratio=row["lf_hf_ratio"],
            ))
    return pd.DataFrame(rows)


def sdnn_pct_change_table(merged: pd.DataFrame) -> pd.DataFrame:
    """SDNN percent change at every within-session phase, relative to that
    condition's own 'Blank baseline (120s)' phase. Recovery is broken out
    into its two constituent phases (Image Viewing, then Blank screen) rather
    than collapsed, per request."""
    phase_order = [
        "Blank baseline (120 s)", "MIST L5", "Task-Switch (post-stress)",
        None,  # Image Viewing -- name includes the condition, filled below
        "Blank screen (300 s)", "Task-Switch (recovery)",
    ]
    rows = []
    for cond in ["neutral", "positive", "negative"]:
        sub = merged[merged["condition"] == cond].set_index("name")
        baseline_sdnn = sub.loc["Blank baseline (120 s)", "sdnn_ms"]
        image_viewing_name = next(n for n in sub.index if n.startswith("Image Viewing"))
        names = [n if n is not None else image_viewing_name for n in phase_order]
        for name in names:
            val = sub.loc[name, "sdnn_ms"]
            rows.append(dict(
                condition=cond,
                phase=name,
                sdnn_ms=val,
                pct_change_vs_baseline=(val - baseline_sdnn) / baseline_sdnn * 100,
            ))
    return pd.DataFrame(rows)


SDNN_WINDOW_S = 60     # sliding window over which each SDNN estimate is computed
SDNN_STEP_S = 10        # slide step
SDNN_RECOVERY_SUSTAIN_STEPS = 3   # 3 * 10s = 30s sustained, same sustain duration as HR


def _sdnn_trajectory(valid_rr: pd.DataFrame, t0: pd.Timestamp, t_end: pd.Timestamp) -> pd.Series:
    """SDNN in a sliding 60s window (needs >=10 beats), stepped every 10s,
    indexed by window-center elapsed seconds since t0. Unlike HR, SDNN is a
    dispersion statistic and can't be read off a single instant, so it needs
    its own windowed trajectory rather than reusing the 1Hz HR stream."""
    total_s = (t_end - t0).total_seconds()
    centers = np.arange(SDNN_WINDOW_S / 2, total_s - SDNN_WINDOW_S / 2, SDNN_STEP_S)
    values = []
    for c in centers:
        wstart = t0 + pd.Timedelta(seconds=c - SDNN_WINDOW_S / 2)
        wend = t0 + pd.Timedelta(seconds=c + SDNN_WINDOW_S / 2)
        w = valid_rr[(valid_rr["timestamp"] >= wstart) & (valid_rr["timestamp"] < wend)]
        values.append(w["rr_ms"].std() if len(w) >= MIN_BEATS_FOR_SDNN else np.nan)
    return pd.Series(values, index=centers)


MIN_BEATS_FOR_SDNN = 10


def sdnn_recovery_latency_table() -> pd.DataFrame:
    """For each condition: the SDNN trough during MIST, and the first point
    after MIST ends where the sliding-window SDNN rises back to >= that
    condition's own pre-MIST baseline SDNN *and stays there for >=30s*.

    Caveat (see FINDINGS.md): SDNN is much noisier than HR at this
    resolution, so a 30s-sustained crossing can still be a brief excursion
    above baseline rather than a durable recovery -- cross-check against the
    phase-level SDNN percent change (sdnn_pct_change_table), which reports
    where each condition's SDNN actually lands by the final phase.
    """
    timeline = load_phase_timeline()
    rr = load_zephyr_rr()
    valid = rr[rr["valid"]]

    rows = []
    for cond, session in CONDITION_SESSIONS.items():
        phases = timeline[timeline["session"] == session].sort_values("phase_num")
        t0 = phases.iloc[0]["start"]
        t_end = phases.iloc[-1]["end"]

        baseline_phase = phases[phases["phase_num"] == 1].iloc[0]
        baseline_sdnn = valid[
            (valid["timestamp"] >= baseline_phase["start"]) & (valid["timestamp"] < baseline_phase["end"])
        ]["rr_ms"].std()

        mist_phase = phases[phases["phase_num"] == 2].iloc[0]
        mist_end_elapsed = (mist_phase["end"] - t0).total_seconds()

        traj = _sdnn_trajectory(valid, t0, t_end)

        mist_traj = traj[(traj.index >= (mist_phase["start"] - t0).total_seconds()) & (traj.index < mist_end_elapsed)]
        trough_val = mist_traj.min()
        trough_elapsed = mist_traj.idxmin()

        post = traj[traj.index >= mist_end_elapsed]
        above = (post >= baseline_sdnn).to_numpy()
        cross_elapsed = None
        for i in range(len(above) - SDNN_RECOVERY_SUSTAIN_STEPS):
            if above[i:i + SDNN_RECOVERY_SUSTAIN_STEPS].all():
                cross_elapsed = post.index[i]
                break

        row = dict(
            condition=cond,
            baseline_sdnn_ms=baseline_sdnn,
            trough_sdnn_ms=trough_val,
            trough_elapsed_min=trough_elapsed / 60,
            mist_end_elapsed_min=mist_end_elapsed / 60,
        )
        if cross_elapsed is not None:
            cross_time = t0 + pd.Timedelta(seconds=cross_elapsed)
            phase_at_cross = phases[(phases["start"] <= cross_time) & (phases["end"] > cross_time)].iloc[0]
            row.update(
                recovered=True,
                recovery_elapsed_min=cross_elapsed / 60,
                time_to_recover_from_mist_end_min=(cross_elapsed - mist_end_elapsed) / 60,
                time_to_recover_from_trough_min=(cross_elapsed - trough_elapsed) / 60,
                recovery_phase=phase_at_cross["name"],
                rise_rate_ms_per_min=(baseline_sdnn - trough_val) / ((cross_elapsed - trough_elapsed) / 60),
            )
        else:
            row.update(
                recovered=False, recovery_elapsed_min=np.nan,
                time_to_recover_from_mist_end_min=np.nan, time_to_recover_from_trough_min=np.nan,
                recovery_phase=None, rise_rate_ms_per_min=np.nan,
            )
        rows.append(row)
    return pd.DataFrame(rows)


RMSSD_RECOVERY_SUSTAIN_STEPS = 3   # 3 * 10s = 30s sustained, same convention as SDNN/HR


def rmssd_recovery_latency_table() -> pd.DataFrame:
    """Same recovery-latency logic as sdnn_recovery_latency_table, but for
    RMSSD: sliding-window RMSSD (60s window, 10s step, via
    _rmssd_windowed_trajectory + compute_hrv_for_window -- the same
    adjacency-aware, artifact-rejected computation as the phase-level RMSSD)
    trough during MIST, then first point after MIST ends where it rises back
    to >= baseline RMSSD and stays there for >=30s.

    Same caveat as SDNN: RMSSD is noisy at this resolution, so treat a
    sustained crossing as 'first touched baseline', and cross-check against
    the phase-level RMSSD table (already in FINDINGS.md section 2) for where
    each condition's RMSSD actually lands by the final phase.
    """
    timeline = load_phase_timeline()
    rr = load_zephyr_rr()

    rows = []
    for cond, session in CONDITION_SESSIONS.items():
        phases = timeline[timeline["session"] == session].sort_values("phase_num")
        t0 = phases.iloc[0]["start"]
        t_end = phases.iloc[-1]["end"]

        baseline_phase = phases[phases["phase_num"] == 1].iloc[0]
        baseline_rmssd = compute_hrv_for_window(rr, baseline_phase["start"], baseline_phase["end"])["rmssd_ms"]

        mist_phase = phases[phases["phase_num"] == 2].iloc[0]
        mist_end_elapsed = (mist_phase["end"] - t0).total_seconds()

        traj = _rmssd_windowed_trajectory(rr, t0, t_end, window_s=60, step_s=10)

        mist_traj = traj[(traj.index >= (mist_phase["start"] - t0).total_seconds()) & (traj.index < mist_end_elapsed)]
        trough_val = mist_traj.min()
        trough_elapsed = mist_traj.idxmin()

        post = traj[traj.index >= mist_end_elapsed]
        above = (post >= baseline_rmssd).to_numpy()
        cross_elapsed = None
        for i in range(len(above) - RMSSD_RECOVERY_SUSTAIN_STEPS):
            if above[i:i + RMSSD_RECOVERY_SUSTAIN_STEPS].all():
                cross_elapsed = post.index[i]
                break

        row = dict(
            condition=cond,
            baseline_rmssd_ms=baseline_rmssd,
            trough_rmssd_ms=trough_val,
            trough_elapsed_min=trough_elapsed / 60,
            mist_end_elapsed_min=mist_end_elapsed / 60,
        )
        if cross_elapsed is not None:
            cross_time = t0 + pd.Timedelta(seconds=cross_elapsed)
            phase_at_cross = phases[(phases["start"] <= cross_time) & (phases["end"] > cross_time)].iloc[0]
            row.update(
                recovered=True,
                recovery_elapsed_min=cross_elapsed / 60,
                time_to_recover_from_mist_end_min=(cross_elapsed - mist_end_elapsed) / 60,
                time_to_recover_from_trough_min=(cross_elapsed - trough_elapsed) / 60,
                recovery_phase=phase_at_cross["name"],
                rise_rate_ms_per_min=(baseline_rmssd - trough_val) / ((cross_elapsed - trough_elapsed) / 60),
            )
        else:
            row.update(
                recovered=False, recovery_elapsed_min=np.nan,
                time_to_recover_from_mist_end_min=np.nan, time_to_recover_from_trough_min=np.nan,
                recovery_phase=None, rise_rate_ms_per_min=np.nan,
            )
        rows.append(row)
    return pd.DataFrame(rows)


HR_RECOVERY_SUSTAIN_S = 30


RMSSD_AUC_WINDOW_MIN = 5.0  # fixed post-MIST window, same for every condition/participant


def rmssd_recovery_auc_pct_table(window_min: float = RMSSD_AUC_WINDOW_MIN) -> pd.DataFrame:
    """Fixed-window alternatives to the threshold-crossing recovery latency
    above: for each condition, look at a fixed `window_min` after MIST ends
    (same window for every condition so conditions are compared at the same
    elapsed time, not at whatever phase they each happened to recover in).

    - auc_deficit_ms_min: trapezoidal-integrated (baseline_rmssd - trajectory)
      over the window. Positive = still below baseline on average (a deficit);
      0 = fully recovered on average; negative = overshot above baseline.
      Uses the whole trajectory shape instead of a single crossing point, so
      it isn't thrown off by one noisy sample happening to tick over baseline.
    - pct_recovery_at_window: (value_at_window_end - trough) / (baseline - trough) * 100,
      i.e. how much of the MIST-induced drop had been recovered by a common,
      fixed time point. 100 = back to baseline, 0 = still at trough, can go
      above 100 (overshoot) or below 0 (still declining).
    """
    timeline = load_phase_timeline()
    rr = load_zephyr_rr()

    rows = []
    for cond, session in CONDITION_SESSIONS.items():
        phases = timeline[timeline["session"] == session].sort_values("phase_num")
        t0 = phases.iloc[0]["start"]
        t_end = phases.iloc[-1]["end"]

        baseline_phase = phases[phases["phase_num"] == 1].iloc[0]
        baseline_rmssd = compute_hrv_for_window(rr, baseline_phase["start"], baseline_phase["end"])["rmssd_ms"]

        mist_phase = phases[phases["phase_num"] == 2].iloc[0]
        mist_end_elapsed = (mist_phase["end"] - t0).total_seconds()

        traj = _rmssd_windowed_trajectory(rr, t0, t_end, window_s=60, step_s=10)

        mist_traj = traj[(traj.index >= (mist_phase["start"] - t0).total_seconds()) & (traj.index < mist_end_elapsed)]
        trough_val = mist_traj.min()

        window_end_elapsed = mist_end_elapsed + window_min * 60
        window = traj[(traj.index >= mist_end_elapsed) & (traj.index <= window_end_elapsed)].dropna()

        row = dict(
            condition=cond,
            baseline_rmssd_ms=baseline_rmssd,
            trough_rmssd_ms=trough_val,
            window_min=window_min,
        )
        if len(window) >= 2:
            deficit = baseline_rmssd - window.to_numpy()
            auc_deficit_ms_min = np.trapz(deficit, window.index.to_numpy() / 60)
            value_at_window_end = window.iloc[-1]
            pct_recovery = 100 * (value_at_window_end - trough_val) / (baseline_rmssd - trough_val)
            row.update(
                auc_deficit_ms_min=auc_deficit_ms_min,
                rmssd_at_window_end_ms=value_at_window_end,
                pct_recovery_at_window=pct_recovery,
            )
        else:
            row.update(
                auc_deficit_ms_min=np.nan,
                rmssd_at_window_end_ms=np.nan,
                pct_recovery_at_window=np.nan,
            )
        rows.append(row)
    return pd.DataFrame(rows)


def hr_recovery_latency_table() -> pd.DataFrame:
    """For each condition: HR peak during MIST, and the first point after
    MIST ends where the 60s-smoothed HR drops to <= that condition's own
    pre-MIST baseline HR *and stays there for >=30s* (a single noisy dip
    below baseline doesn't count as 'recovered'). Reports elapsed time from
    MIST end to that crossing, which phase it falls in, and the average
    rate of decline (bpm/min) from the stress peak to the crossing."""
    timeline = load_phase_timeline()
    summary = load_zephyr_summary()

    rows = []
    for cond, session in CONDITION_SESSIONS.items():
        phases = timeline[timeline["session"] == session].sort_values("phase_num")
        t0 = phases.iloc[0]["start"]

        window = summary[(summary["Time"] >= t0) & (summary["Time"] < phases.iloc[-1]["end"])].copy().reset_index(drop=True)
        window["elapsed_s"] = (window["Time"] - t0).dt.total_seconds()
        window["hr_smooth"] = window["HR"].rolling(60, center=True, min_periods=1).mean()

        baseline_phase = phases[phases["phase_num"] == 1].iloc[0]
        baseline_hr = summary[
            (summary["Time"] >= baseline_phase["start"]) & (summary["Time"] < baseline_phase["end"])
        ]["HR"].mean()

        mist_phase = phases[phases["phase_num"] == 2].iloc[0]
        mist_end_elapsed = (mist_phase["end"] - t0).total_seconds()
        mist_window = window[(window["Time"] >= mist_phase["start"]) & (window["Time"] < mist_phase["end"])]
        peak_idx = mist_window["hr_smooth"].idxmax()
        peak_hr = mist_window.loc[peak_idx, "hr_smooth"]
        peak_elapsed = mist_window.loc[peak_idx, "elapsed_s"]

        post = window[window["elapsed_s"] >= mist_end_elapsed].reset_index(drop=True)
        below = (post["hr_smooth"] <= baseline_hr).to_numpy()
        cross_elapsed = None
        for i in range(len(below) - HR_RECOVERY_SUSTAIN_S):
            if below[i:i + HR_RECOVERY_SUSTAIN_S].all():
                cross_elapsed = post.loc[i, "elapsed_s"]
                break

        row = dict(
            condition=cond,
            baseline_hr_bpm=baseline_hr,
            peak_hr_bpm=peak_hr,
            peak_elapsed_min=peak_elapsed / 60,
            mist_end_elapsed_min=mist_end_elapsed / 60,
        )
        if cross_elapsed is not None:
            cross_time = t0 + pd.Timedelta(seconds=cross_elapsed)
            phase_at_cross = phases[(phases["start"] <= cross_time) & (phases["end"] > cross_time)].iloc[0]
            row.update(
                recovered=True,
                recovery_elapsed_min=cross_elapsed / 60,
                time_to_recover_from_mist_end_min=(cross_elapsed - mist_end_elapsed) / 60,
                time_to_recover_from_peak_min=(cross_elapsed - peak_elapsed) / 60,
                recovery_phase=phase_at_cross["name"],
                decline_rate_bpm_per_min=(peak_hr - baseline_hr) / ((cross_elapsed - peak_elapsed) / 60),
            )
        else:
            row.update(
                recovered=False,
                recovery_elapsed_min=np.nan,
                time_to_recover_from_mist_end_min=np.nan,
                time_to_recover_from_peak_min=np.nan,
                recovery_phase=None,
                decline_rate_bpm_per_min=np.nan,
            )
        rows.append(row)
    return pd.DataFrame(rows)


# ---------------------------------------------------------------------------
# HR recovery via bootstrap equivalence testing (TOST), instead of a raw
# threshold crossing. A plain "window mean <= baseline" crossing doesn't
# account for each window's sampling uncertainty, so a window can look
# "recovered" just from noise, especially when estimated from few samples.
# Equivalence testing asks the sharper question directly: is this window's
# mean HR statistically confirmed to be *within a tolerance* of baseline,
# not merely "not proven different" (a weaker, easily-misread claim -- see
# absence-of-evidence-vs-evidence-of-absence).
# ---------------------------------------------------------------------------

HR_EQUIV_WINDOW_S = 60          # window over which each mean-HR estimate is taken
HR_EQUIV_STEP_S = 10             # slide step
HR_EQUIV_MARGIN_BPM = 3.0        # equivalence margin (tolerance) around baseline mean HR
HR_EQUIV_ALPHA = 0.05            # one-sided alpha per TOST test -> (1 - 2*alpha) CI on the bootstrap difference
HR_EQUIV_N_BOOTSTRAP = 2000
HR_EQUIV_SUSTAIN_STEPS = 3       # require 3 consecutive passing windows (30s) before declaring "recovered"
HR_EQUIV_SEED = 0


def _tost_equivalent(sample: np.ndarray, baseline_sample: np.ndarray, rng: np.random.Generator) -> bool:
    """Bootstrap TOST: resample `sample` and `baseline_sample` independently
    (with replacement) HR_EQUIV_N_BOOTSTRAP times, build the bootstrap
    distribution of (mean(sample) - mean(baseline)), and declare equivalence
    only if the resulting (1 - 2*alpha) central interval falls entirely
    within +/- HR_EQUIV_MARGIN_BPM."""
    boot_sample = rng.choice(sample, size=(HR_EQUIV_N_BOOTSTRAP, len(sample)), replace=True).mean(axis=1)
    boot_baseline = rng.choice(baseline_sample, size=(HR_EQUIV_N_BOOTSTRAP, len(baseline_sample)), replace=True).mean(axis=1)
    diffs = boot_sample - boot_baseline
    lo, hi = np.percentile(diffs, [100 * HR_EQUIV_ALPHA, 100 * (1 - HR_EQUIV_ALPHA)])
    return (lo > -HR_EQUIV_MARGIN_BPM) and (hi < HR_EQUIV_MARGIN_BPM)


def hr_recovery_latency_equivalence_table() -> pd.DataFrame:
    """For each condition: HR peak during MIST (plain window-mean, as in
    hr_recovery_latency_table), then the first point after MIST ends where a
    60s window's mean HR is bootstrap-TOST-equivalent to baseline (within
    +/-3 bpm, alpha=0.05 each side) for >=3 consecutive windows (30s
    sustained). This directly tests statistical equivalence to baseline
    rather than a raw value crossing -- see module-level comment above.

    A run of consecutive passing windows substitutes for a formal multiple-
    comparisons correction: adjacent 60s windows sliding by 10s overlap
    heavily and are far from independent, so a classical Bonferroni
    correction across "all windows tested" would be overly conservative;
    requiring several consecutive passes is a more appropriate defense
    against a single lucky/noisy window here.
    """
    rng = np.random.default_rng(HR_EQUIV_SEED)
    timeline = load_phase_timeline()
    summary = load_zephyr_summary()

    rows = []
    for cond, session in CONDITION_SESSIONS.items():
        phases = timeline[timeline["session"] == session].sort_values("phase_num")
        t0 = phases.iloc[0]["start"]
        t_end = phases.iloc[-1]["end"]

        stream = summary[(summary["Time"] >= t0) & (summary["Time"] < t_end)].copy().reset_index(drop=True)
        stream["elapsed_s"] = (stream["Time"] - t0).dt.total_seconds()

        baseline_phase = phases[phases["phase_num"] == 1].iloc[0]
        baseline_samples = summary[
            (summary["Time"] >= baseline_phase["start"]) & (summary["Time"] < baseline_phase["end"])
        ]["HR"].to_numpy()
        baseline_mean = baseline_samples.mean()

        mist_phase = phases[phases["phase_num"] == 2].iloc[0]
        mist_end_elapsed = (mist_phase["end"] - t0).total_seconds()

        total_s = (t_end - t0).total_seconds()
        centers = np.arange(HR_EQUIV_WINDOW_S / 2, total_s - HR_EQUIV_WINDOW_S / 2, HR_EQUIV_STEP_S)

        def _window_samples(center: float) -> np.ndarray:
            wstart, wend = center - HR_EQUIV_WINDOW_S / 2, center + HR_EQUIV_WINDOW_S / 2
            return stream[(stream["elapsed_s"] >= wstart) & (stream["elapsed_s"] < wend)]["HR"].to_numpy()

        mist_centers = centers[(centers >= (mist_phase["start"] - t0).total_seconds()) & (centers < mist_end_elapsed)]
        peak_mean, peak_elapsed = -np.inf, None
        for c in mist_centers:
            samp = _window_samples(c)
            if len(samp) == 0:
                continue
            if samp.mean() > peak_mean:
                peak_mean, peak_elapsed = samp.mean(), c

        post_centers = centers[centers >= mist_end_elapsed]
        recent_pass: list[bool] = []
        cross_elapsed = None
        for c in post_centers:
            samp = _window_samples(c)
            passed = len(samp) >= 10 and _tost_equivalent(samp, baseline_samples, rng)
            recent_pass.append(passed)
            if len(recent_pass) > HR_EQUIV_SUSTAIN_STEPS:
                recent_pass.pop(0)
            if len(recent_pass) == HR_EQUIV_SUSTAIN_STEPS and all(recent_pass):
                cross_elapsed = c - (HR_EQUIV_SUSTAIN_STEPS - 1) * HR_EQUIV_STEP_S
                break

        row = dict(
            condition=cond,
            baseline_hr_bpm=baseline_mean,
            equivalence_margin_bpm=HR_EQUIV_MARGIN_BPM,
            peak_hr_bpm=peak_mean,
            peak_elapsed_min=(peak_elapsed / 60 if peak_elapsed is not None else np.nan),
            mist_end_elapsed_min=mist_end_elapsed / 60,
        )
        if cross_elapsed is not None:
            cross_time = t0 + pd.Timedelta(seconds=cross_elapsed)
            phase_at_cross = phases[(phases["start"] <= cross_time) & (phases["end"] > cross_time)].iloc[0]
            row.update(
                recovered=True,
                recovery_elapsed_min=cross_elapsed / 60,
                time_to_recover_from_mist_end_min=(cross_elapsed - mist_end_elapsed) / 60,
                time_to_recover_from_peak_min=(cross_elapsed - peak_elapsed) / 60,
                recovery_phase=phase_at_cross["name"],
            )
        else:
            row.update(
                recovered=False, recovery_elapsed_min=np.nan,
                time_to_recover_from_mist_end_min=np.nan, time_to_recover_from_peak_min=np.nan,
                recovery_phase=None,
            )
        rows.append(row)
    return pd.DataFrame(rows)


# Phase name is condition-specific for Image Viewing (embeds the valence),
# so it's resolved per-condition at plot time; x-axis labels are generic
# stage names rather than the raw phase names, for slide-readability.
WITHIN_SESSION_PHASE_LABELS = [
    ("Blank baseline (120 s)", "baseline"),
    ("MIST L5", "stressor"),
    ("Task-Switch (post-stress)", "cognitive task"),
    (None, "image onset"),   # Image Viewing (<condition>) -- resolved per condition
    ("Blank screen (300 s)", "blank screen"),
    ("Task-Switch (recovery)", "cognitive task"),
]


def plot_hrv_metric_trajectory(merged: pd.DataFrame, path: Path, metric_col: str, metric_label: str) -> None:
    """One dot per phase = that metric computed once over the whole phase
    window (see compute_hrv_for_window), not an average of sub-window values."""
    fig, ax = plt.subplots(figsize=(9, 5))
    colors = {"neutral": "tab:blue", "positive": "tab:green", "negative": "tab:red"}
    x_labels = [label for _, label in WITHIN_SESSION_PHASE_LABELS]
    x_pos = range(len(x_labels))

    for cond in ["neutral", "positive", "negative"]:
        sub = merged[merged["condition"] == cond].set_index("name")
        image_viewing_name = next(n for n in sub.index if n.startswith("Image Viewing"))
        phase_names = [n if n is not None else image_viewing_name for n, _ in WITHIN_SESSION_PHASE_LABELS]
        ax.plot(x_pos, sub.loc[phase_names, metric_col], marker="o", label=cond, color=colors[cond])

    baseline_val = merged.loc[merged["condition"] == "baseline", metric_col].iloc[0]
    ax.axhline(baseline_val, linestyle="--", color="gray", label="pre-experiment baseline")

    ax.set_ylabel(metric_label)
    ax.set_title(f"{metric_label} across stress/recovery phases, by image-valence condition")
    ax.set_xticks(range(len(x_labels)))
    ax.set_xticklabels(x_labels, rotation=30, ha="right")
    ax.legend()
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def plot_rmssd_trajectory(merged: pd.DataFrame, path: Path) -> None:
    plot_hrv_metric_trajectory(merged, path, "rmssd_ms", "RMSSD (ms)")


def plot_sdnn_trajectory(merged: pd.DataFrame, path: Path) -> None:
    plot_hrv_metric_trajectory(merged, path, "sdnn_ms", "SDNN (ms)")


def plot_lf_hf_trajectory(merged: pd.DataFrame, path: Path) -> None:
    plot_hrv_metric_trajectory(merged, path, "lf_hf_ratio", "LF/HF ratio")


EVENT_LABELS = {
    2: "MIST starts",
    3: "Task-switch\n(post-stress) starts",
    4: "Image viewing starts",
    5: "Recovery (blank)\nstarts",
    6: "Task-switch\n(recovery) starts",
}


def plot_hr_timeseries(path: Path, smoothing_window_s: int = 60) -> None:
    """1Hz HR over time for each condition, aligned on elapsed minutes since
    that session's own 'Blank baseline' phase start (each session's absolute
    clock time differs, so raw timestamps aren't directly comparable across
    conditions). Vertical lines mark each phase transition, averaged across
    the 3 sessions since each phase's actual duration differs slightly
    session to session. Horizontal dashed lines mark each condition's own
    pre-MIST baseline mean HR.

    smoothing_window_s: centered rolling-mean window (seconds, since HR is
    1Hz) applied only for this visualization -- the underlying HRV metrics
    (RMSSD/SDNN/LF-HF) are computed elsewhere from the raw, unsmoothed beat
    data and are unaffected by this choice.
    """
    timeline = load_phase_timeline()
    summary = load_zephyr_summary()

    styles = {
        "neutral": dict(color="tab:blue", linestyle="-"),
        "positive": dict(color="tab:green", linestyle="--"),
        "negative": dict(color="tab:red", linestyle=":"),
    }

    fig, ax = plt.subplots(figsize=(12, 6))
    event_elapsed_min = {phase_num: [] for phase_num in EVENT_LABELS}
    baseline_hrs = {}

    for cond, session in CONDITION_SESSIONS.items():
        phases = timeline[timeline["session"] == session].sort_values("phase_num")
        t0 = phases.iloc[0]["start"]
        t_end = phases.iloc[-1]["end"]

        window = summary[(summary["Time"] >= t0) & (summary["Time"] < t_end)]
        elapsed_min = (window["Time"] - t0).dt.total_seconds() / 60
        hr_smooth = window["HR"].rolling(smoothing_window_s, center=True, min_periods=1).mean()

        baseline_phase = phases[phases["phase_num"] == 1].iloc[0]
        baseline_hr = summary[
            (summary["Time"] >= baseline_phase["start"]) & (summary["Time"] < baseline_phase["end"])
        ]["HR"].mean()
        baseline_hrs[cond] = baseline_hr

        ax.plot(
            elapsed_min, hr_smooth,
            label=f"{cond} (baseline {baseline_hr:.1f} bpm)",
            linewidth=1.6, **styles[cond],
        )
        ax.axhline(baseline_hr, color=styles[cond]["color"], linestyle="-", linewidth=0.8, alpha=0.5)

        for phase_num in EVENT_LABELS:
            phase_start = phases[phases["phase_num"] == phase_num].iloc[0]["start"]
            event_elapsed_min[phase_num].append((phase_start - t0).total_seconds() / 60)

    ymin, ymax = ax.get_ylim()
    for phase_num, label in EVENT_LABELS.items():
        x = sum(event_elapsed_min[phase_num]) / len(event_elapsed_min[phase_num])
        ax.axvline(x, color="gray", linestyle="--", linewidth=0.8)
        ax.text(x, ymax, label, rotation=90, va="top", ha="right", fontsize=8, color="dimgray")

    ax.set_xlabel("Elapsed time since session's blank baseline start (min)")
    ax.set_ylabel(f"Heart rate (bpm, {smoothing_window_s}s rolling mean)")
    ax.set_title(f"Heart rate over time by image-valence condition ({smoothing_window_s}s smoothing)\n(solid horizontal lines = each condition's own pre-MIST baseline HR)")
    ax.legend(loc="lower right", title="Condition")
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def _rmssd_windowed_trajectory(rr_df: pd.DataFrame, t0: pd.Timestamp, t_end: pd.Timestamp,
                                window_s: int, step_s: int) -> pd.Series:
    """RMSSD in a sliding window, stepped every step_s, indexed by
    window-center elapsed seconds since t0. Reuses compute_hrv_for_window
    (same artifact-rejection + adjacency-aware successive-difference logic
    as the phase-level RMSSD) so this is directly comparable, just at finer
    time resolution instead of one aggregate value per phase."""
    total_s = (t_end - t0).total_seconds()
    centers = np.arange(window_s / 2, total_s - window_s / 2, step_s)
    values = []
    for c in centers:
        wstart = t0 + pd.Timedelta(seconds=c - window_s / 2)
        wend = t0 + pd.Timedelta(seconds=c + window_s / 2)
        values.append(compute_hrv_for_window(rr_df, wstart, wend)["rmssd_ms"])
    return pd.Series(values, index=centers)


def plot_rmssd_windowed_timeseries(path: Path, window_s: int = 60, step_s: int = 30) -> None:
    """RMSSD over time (sliding window, one line per condition), aligned on
    elapsed minutes since each session's own 'Blank baseline' start -- same
    layout as plot_hr_timeseries, but for RMSSD instead of raw HR, giving
    multiple data points per phase instead of the single phase-aggregate
    dot used in plot_rmssd_trajectory."""
    timeline = load_phase_timeline()
    rr = load_zephyr_rr()

    styles = {
        "neutral": dict(color="tab:blue", linestyle="-"),
        "positive": dict(color="tab:green", linestyle="--"),
        "negative": dict(color="tab:red", linestyle=":"),
    }

    fig, ax = plt.subplots(figsize=(12, 6))
    event_elapsed_min = {phase_num: [] for phase_num in EVENT_LABELS}

    for cond, session in CONDITION_SESSIONS.items():
        phases = timeline[timeline["session"] == session].sort_values("phase_num")
        t0 = phases.iloc[0]["start"]
        t_end = phases.iloc[-1]["end"]

        traj = _rmssd_windowed_trajectory(rr, t0, t_end, window_s, step_s)

        baseline_phase = phases[phases["phase_num"] == 1].iloc[0]
        baseline_rmssd = compute_hrv_for_window(rr, baseline_phase["start"], baseline_phase["end"])["rmssd_ms"]

        ax.plot(
            traj.index / 60, traj.values,
            label=f"{cond} (baseline {baseline_rmssd:.1f} ms)",
            linewidth=1.6, **styles[cond],
        )
        ax.axhline(baseline_rmssd, color=styles[cond]["color"], linestyle="-", linewidth=0.8, alpha=0.5)

        for phase_num in EVENT_LABELS:
            phase_start = phases[phases["phase_num"] == phase_num].iloc[0]["start"]
            event_elapsed_min[phase_num].append((phase_start - t0).total_seconds() / 60)

    ymin, ymax = ax.get_ylim()
    for phase_num, label in EVENT_LABELS.items():
        x = sum(event_elapsed_min[phase_num]) / len(event_elapsed_min[phase_num])
        ax.axvline(x, color="gray", linestyle="--", linewidth=0.8)
        ax.text(x, ymax, label, rotation=90, va="top", ha="right", fontsize=8, color="dimgray")

    ax.set_xlabel("Elapsed time since session's blank baseline start (min)")
    ax.set_ylabel(f"RMSSD (ms, {window_s}s sliding window)")
    ax.set_title(f"RMSSD over time by image-valence condition ({window_s}s window, {step_s}s step)\n(solid horizontal lines = each condition's own pre-MIST baseline RMSSD)")
    ax.legend(loc="upper right", title="Condition")
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


CONDITION_STYLES = {
    "neutral": dict(color="tab:blue", linestyle="-"),
    "positive": dict(color="tab:green", linestyle="--"),
    "negative": dict(color="tab:red", linestyle=":"),
}

# {condition: session}, e.g. P1={neutral:2,positive:3,negative:4} but P2's
# order differs (neutral:2,negative:3,positive:4) -- this can't be a fixed
# literal like CONDITION_STYLES. Call refresh_condition_sessions() after
# loader.set_participant(...) to repoint every function below (they look
# this global up by name at call time, so reassigning it here is sufficient
# -- no per-function participant plumbing needed).
CONDITION_SESSIONS = condition_sessions()


def refresh_condition_sessions() -> None:
    global CONDITION_SESSIONS
    CONDITION_SESSIONS = condition_sessions()


def plot_hr_timeseries_single(cond: str, path: Path, smoothing_window_s: int = 60) -> None:
    """Same as plot_hr_timeseries but a single condition per figure, sharing
    the same event markers, elapsed-time axis, and pre-MIST baseline line."""
    session = CONDITION_SESSIONS[cond]
    timeline = load_phase_timeline()
    summary = load_zephyr_summary()

    phases = timeline[timeline["session"] == session].sort_values("phase_num")
    t0 = phases.iloc[0]["start"]
    t_end = phases.iloc[-1]["end"]

    window = summary[(summary["Time"] >= t0) & (summary["Time"] < t_end)]
    elapsed_min = (window["Time"] - t0).dt.total_seconds() / 60
    hr_smooth = window["HR"].rolling(smoothing_window_s, center=True, min_periods=1).mean()

    baseline_phase = phases[phases["phase_num"] == 1].iloc[0]
    baseline_hr = summary[
        (summary["Time"] >= baseline_phase["start"]) & (summary["Time"] < baseline_phase["end"])
    ]["HR"].mean()

    fig, ax = plt.subplots(figsize=(12, 6))
    ax.plot(elapsed_min, hr_smooth, linewidth=1.8, **CONDITION_STYLES[cond])
    ax.axhline(baseline_hr, color=CONDITION_STYLES[cond]["color"], linestyle="-",
               linewidth=1.0, alpha=0.6, label=f"pre-MIST baseline ({baseline_hr:.1f} bpm)")

    ymin, ymax = ax.get_ylim()
    for phase_num, label in EVENT_LABELS.items():
        phase_start = phases[phases["phase_num"] == phase_num].iloc[0]["start"]
        x = (phase_start - t0).total_seconds() / 60
        ax.axvline(x, color="gray", linestyle="--", linewidth=0.8)
        ax.text(x, ymax, label, rotation=90, va="top", ha="right", fontsize=8, color="dimgray")

    ax.set_xlabel("Elapsed time since session's blank baseline start (min)")
    ax.set_ylabel(f"Heart rate (bpm, {smoothing_window_s}s rolling mean)")
    ax.set_title(f"Heart rate over time -- {cond} condition ({smoothing_window_s}s smoothing)")
    ax.legend(loc="lower right")
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


RECOVERY_EVENT_LABELS = {
    3: "Task-switch\n(post-stress) starts",
    4: "Image viewing starts",
    5: "Recovery (blank)\nstarts",
    6: "Task-switch\n(recovery) starts",
}


def plot_rmssd_recovery_auc(path: Path, window_min: float = RMSSD_AUC_WINDOW_MIN) -> None:
    """Small multiples (one panel per condition) of the windowed RMSSD
    trajectory from MIST-end through the end of the session (post-stress
    task-switch, image viewing, recovery blank, recovery task-switch --
    i.e. the whole post-stress period, not just a fixed early window), with
    the baseline RMSSD as a dashed reference line and the deficit/overshoot
    vs. baseline shaded -- red where the trajectory is still below baseline
    (recovery deficit), green where it's above (overshoot). Vertical dotted
    lines mark each phase transition (same convention as plot_hr_timeseries),
    so cognitive-task phases are visible alongside the physiological
    recovery. The window_min-based %-recovery reference point (from
    rmssd_recovery_auc_pct_table) is still marked, but is now just one point
    on the full trajectory rather than the plot's right edge."""
    timeline = load_phase_timeline()
    rr = load_zephyr_rr()
    conditions = list(CONDITION_SESSIONS.keys())

    fig, axes = plt.subplots(1, len(conditions), figsize=(6 * len(conditions), 5), sharey=True)
    if len(conditions) == 1:
        axes = [axes]

    for ax, cond in zip(axes, conditions):
        session = CONDITION_SESSIONS[cond]
        phases = timeline[timeline["session"] == session].sort_values("phase_num")
        t0 = phases.iloc[0]["start"]
        t_end = phases.iloc[-1]["end"]

        baseline_phase = phases[phases["phase_num"] == 1].iloc[0]
        baseline_rmssd = compute_hrv_for_window(rr, baseline_phase["start"], baseline_phase["end"])["rmssd_ms"]

        mist_phase = phases[phases["phase_num"] == 2].iloc[0]
        mist_end_elapsed = (mist_phase["end"] - t0).total_seconds()
        window_end_elapsed = mist_end_elapsed + window_min * 60

        traj = _rmssd_windowed_trajectory(rr, t0, t_end, window_s=60, step_s=10)
        post = traj[traj.index >= mist_end_elapsed].dropna()
        x_min = (post.index.to_numpy() - mist_end_elapsed) / 60
        y = post.to_numpy()

        ax.plot(x_min, y, color="tab:blue", linewidth=1.5, label="RMSSD (60s window)")
        ax.axhline(baseline_rmssd, color="gray", linestyle="--", linewidth=1.2, label="baseline RMSSD")
        ax.fill_between(x_min, y, baseline_rmssd, where=(y < baseline_rmssd),
                         color="tab:red", alpha=0.3, interpolate=True, label="deficit")
        ax.fill_between(x_min, y, baseline_rmssd, where=(y >= baseline_rmssd),
                         color="tab:green", alpha=0.3, interpolate=True, label="overshoot")

        ymin, ymax = ax.get_ylim()
        for phase_num, label in RECOVERY_EVENT_LABELS.items():
            phase_start = phases[phases["phase_num"] == phase_num].iloc[0]["start"]
            x = (phase_start - t0).total_seconds() / 60 - mist_end_elapsed / 60
            if x < 0 or x > x_min.max():
                continue
            ax.axvline(x, color="gray", linestyle=":", linewidth=0.8)
            ax.text(x, ymax, label, rotation=90, va="top", ha="right", fontsize=7, color="dimgray")

        window_point = post[post.index <= window_end_elapsed]
        if len(window_point) >= 1:
            trough_val = traj[(traj.index >= (mist_phase["start"] - t0).total_seconds())
                               & (traj.index < mist_end_elapsed)].min()
            y_at_window = window_point.iloc[-1]
            pct_recovery = 100 * (y_at_window - trough_val) / (baseline_rmssd - trough_val)
            x_window = window_min
            ax.plot(x_window, y_at_window, marker="o", color="black", markersize=4, zorder=5)
            ax.annotate(f"{pct_recovery:.0f}% recovered\nat {window_min:.0f} min",
                        xy=(x_window, y_at_window), xytext=(8, -25), textcoords="offset points",
                        fontsize=8, ha="left")

        ax.set_title(cond)
        ax.set_xlabel("Minutes since MIST end")

    axes[0].set_ylabel("RMSSD (ms)")
    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="upper center", ncol=4, bbox_to_anchor=(0.5, 1.08))
    fig.suptitle("RMSSD recovery from MIST end through end of session", y=1.18)
    fig.tight_layout()
    fig.savefig(path, dpi=150, bbox_inches="tight")
    plt.close(fig)


def plot_rmssd_recovery_pct_bars(auc_pct: pd.DataFrame, path: Path) -> None:
    """Grouped bar chart of pct_recovery_at_window by condition, with a
    reference line at 100% (fully back to baseline)."""
    conditions = auc_pct["condition"].tolist()
    vals = auc_pct["pct_recovery_at_window"].tolist()
    window_min = auc_pct["window_min"].iloc[0]

    fig, ax = plt.subplots(figsize=(6, 4.5))
    colors = ["tab:green" if v >= 100 else "tab:orange" if v >= 0 else "tab:red" for v in vals]
    ax.bar(conditions, vals, color=colors)
    ax.axhline(100, color="gray", linestyle="--", linewidth=1.2, label="100% = back to baseline")
    ax.axhline(0, color="black", linewidth=0.6)
    ax.set_ylabel(f"% of MIST-induced RMSSD drop recovered\nby {window_min:.0f} min post-MIST")
    ax.set_title(f"RMSSD %-recovery at {window_min:.0f} min, by condition")
    ax.legend()
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def _grouped_phase_bars(ax: plt.Axes, perf: pd.DataFrame, metric_col: str, ylabel: str) -> None:
    """Bar pair (post-stress, recovery) per condition, plus a dashed
    reference line for the shared ses1 pre-experiment (no-stress) baseline."""
    conditions = ["neutral", "positive", "negative"]
    phases = ["post-stress", "recovery"]
    colors = {"post-stress": "tab:orange", "recovery": "tab:blue"}
    x = np.arange(len(conditions))
    width = 0.35

    for i, phase in enumerate(phases):
        vals = [perf.loc[(perf["condition"] == c) & (perf["phase_role"] == phase), metric_col].iloc[0]
                for c in conditions]
        ax.bar(x + (i - 0.5) * width, vals, width, label=phase, color=colors[phase])

    baseline_val = perf.loc[perf["condition"] == "baseline", metric_col].iloc[0]
    ax.axhline(baseline_val, color="gray", linestyle="--", linewidth=1.2, label="pre-experiment baseline")
    ax.axhline(0, color="black", linewidth=0.6)

    ax.set_xticks(x)
    ax.set_xticklabels(conditions)
    ax.set_ylabel(ylabel)


def plot_task_switch_accuracy_rt(perf: pd.DataFrame, path: Path) -> None:
    fig, axes = plt.subplots(1, 2, figsize=(11, 5))
    _grouped_phase_bars(axes[0], perf, "accuracy_pct", "Accuracy (%)")
    axes[0].set_title("Accuracy")
    axes[0].legend()
    _grouped_phase_bars(axes[1], perf, "mean_rt_correct_s", "Mean correct RT (s)")
    axes[1].set_title("RT (correct trials)")
    fig.suptitle("Task-switch overall performance: post-stress vs. recovery, by condition")
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def plot_task_switch_switch_cost(perf: pd.DataFrame, path: Path) -> None:
    fig, axes = plt.subplots(1, 2, figsize=(11, 5))
    _grouped_phase_bars(axes[0], perf, "switch_cost_rt_s", "RT switch cost (s)\n(switch - repeat)")
    axes[0].set_title("Switch cost - RT")
    axes[0].legend()
    _grouped_phase_bars(axes[1], perf, "switch_cost_acc_pct", "Accuracy switch cost (pp)\n(repeat - switch)")
    axes[1].set_title("Switch cost - Accuracy")
    fig.suptitle("Switch cost: post-stress vs. recovery, by condition\n(positive = canonical direction: switch trials worse than repeat)")
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def plot_task_switch_congruency(perf: pd.DataFrame, path: Path) -> None:
    fig, axes = plt.subplots(1, 2, figsize=(11, 5))
    _grouped_phase_bars(axes[0], perf, "congruency_effect_rt_s", "RT congruency effect (s)\n(incongruent - congruent)")
    axes[0].set_title("Congruency effect - RT")
    axes[0].legend()
    _grouped_phase_bars(axes[1], perf, "congruency_effect_acc_pct", "Accuracy congruency effect (pp)\n(congruent - incongruent)")
    axes[1].set_title("Congruency effect - Accuracy")
    fig.suptitle("Congruency effect: post-stress vs. recovery, by condition\n(positive = canonical direction: incongruent trials worse than congruent)")
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def plot_recovery_bars(effects: pd.DataFrame, path: Path) -> None:
    fig, axes = plt.subplots(1, 3, figsize=(13, 4.5))
    colors = {"neutral": "tab:blue", "positive": "tab:green", "negative": "tab:red"}
    bar_colors = [colors[c] for c in effects["condition"]]

    axes[0].bar(effects["condition"], effects["delta_rmssd_recovery"], color=bar_colors)
    axes[0].set_title("RMSSD recovery\n(recovery - post-stress, ms)")
    axes[0].axhline(0, color="black", linewidth=0.8)

    axes[1].bar(effects["condition"], effects["delta_accuracy_recovery_pct"], color=bar_colors)
    axes[1].set_title("Task-switch accuracy recovery\n(recovery - post-stress, pp)")
    axes[1].axhline(0, color="black", linewidth=0.8)

    axes[2].bar(effects["condition"], effects["delta_rt_recovery_s"], color=bar_colors)
    axes[2].set_title("Task-switch RT recovery\n(post-stress - recovery, s; +ve = faster)")
    axes[2].axhline(0, color="black", linewidth=0.8)

    fig.suptitle("Stress recovery by image-valence condition (single participant)")
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


if __name__ == "__main__":
    OUTPUT_DIR.mkdir(exist_ok=True)

    merged = build_merged_table()
    merged.to_csv(OUTPUT_DIR / "merged_phase_table.csv", index=False)
    print("=== Merged phase table (HRV + task-switch performance) ===")
    print(merged.to_string(index=False))

    effects = stress_recovery_effects(merged)
    effects.to_csv(OUTPUT_DIR / "stress_recovery_effects.csv", index=False)
    print("\n=== Stress-recovery effects by condition ===")
    print(effects.to_string(index=False))

    hrv_bsr = hrv_baseline_stress_recovery_table(merged)
    hrv_bsr.to_csv(OUTPUT_DIR / "hrv_baseline_stress_recovery.csv", index=False)
    print("\n=== SDNN / RMSSD / LF-HF at baseline, stress induction, recovery ===")
    print(hrv_bsr.to_string(index=False))

    sdnn_pct = sdnn_pct_change_table(merged)
    sdnn_pct.to_csv(OUTPUT_DIR / "sdnn_pct_change.csv", index=False)
    print("\n=== SDNN percent change per phase vs. own blank baseline ===")
    print(sdnn_pct.to_string(index=False))

    hr_recovery = hr_recovery_latency_table()
    hr_recovery.to_csv(OUTPUT_DIR / "hr_recovery_latency.csv", index=False)
    print("\n=== HR recovery latency (time/rate to return to baseline) ===")
    print(hr_recovery.to_string(index=False))

    hr_recovery_equiv = hr_recovery_latency_equivalence_table()
    hr_recovery_equiv.to_csv(OUTPUT_DIR / "hr_recovery_latency_equivalence.csv", index=False)
    print("\n=== HR recovery latency via bootstrap TOST equivalence testing ===")
    print(hr_recovery_equiv.to_string(index=False))

    sdnn_recovery = sdnn_recovery_latency_table()
    sdnn_recovery.to_csv(OUTPUT_DIR / "sdnn_recovery_latency.csv", index=False)
    print("\n=== SDNN recovery latency (time/rate to return to baseline) ===")
    print(sdnn_recovery.to_string(index=False))

    rmssd_recovery = rmssd_recovery_latency_table()
    rmssd_recovery.to_csv(OUTPUT_DIR / "rmssd_recovery_latency.csv", index=False)
    print("\n=== RMSSD recovery latency (time/rate to return to baseline) ===")
    print(rmssd_recovery.to_string(index=False))

    ts_summary = task_switch_numeric_summary(merged)
    ts_summary.to_csv(OUTPUT_DIR / "task_switch_numeric_summary.csv", index=False)
    print("\n=== Task-switch numeric summary (post-stress vs recovery) ===")
    print(ts_summary.to_string(index=False))

    plot_rmssd_trajectory(merged, OUTPUT_DIR / "rmssd_trajectory.png")
    plot_sdnn_trajectory(merged, OUTPUT_DIR / "sdnn_trajectory.png")
    plot_lf_hf_trajectory(merged, OUTPUT_DIR / "lf_hf_trajectory.png")
    plot_recovery_bars(effects, OUTPUT_DIR / "recovery_comparison.png")
    plot_task_switch_accuracy_rt(merged, OUTPUT_DIR / "task_switch_accuracy_rt.png")
    plot_task_switch_switch_cost(merged, OUTPUT_DIR / "task_switch_switch_cost.png")
    plot_task_switch_congruency(merged, OUTPUT_DIR / "task_switch_congruency.png")
    plot_hr_timeseries(OUTPUT_DIR / "hr_timeseries.png")
    plot_rmssd_windowed_timeseries(OUTPUT_DIR / "rmssd_windowed_timeseries.png")
    for cond in CONDITION_SESSIONS:
        plot_hr_timeseries_single(cond, OUTPUT_DIR / f"hr_timeseries_{cond}.png")
    print(f"\nPlots written to {OUTPUT_DIR}")
