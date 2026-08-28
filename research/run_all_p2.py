"""Run the full HRV + behavioral pipeline for participant 2.

Mirrors run_all.py (participant 1) but switches loader's active participant
first and writes every output with a _p2 suffix so P1's existing
research/output/ files aren't touched. ses5 is excluded (aborted Image
Viewing phase, condition unknown -- see data/metadata/participant_conditions.json);
EEG frontal-alpha analysis is out of scope here (no processed P2 EEG .set yet).
"""
import loader
loader.set_participant("2")

import hrv
import performance
import compare
compare.refresh_condition_sessions()

if __name__ == "__main__":
    OUT = compare.OUTPUT_DIR

    hrv.compute_phase_hrv_table().to_csv(OUT / "phase_hrv_p2.csv", index=False)
    performance.compute_task_switch_metrics().to_csv(OUT / "task_switch_metrics_p2.csv", index=False)
    performance.compute_mist_metrics().to_csv(OUT / "mist_metrics_p2.csv", index=False)
    performance.compute_image_viewing_summary().to_csv(OUT / "image_viewing_summary_p2.csv", index=False)

    merged = compare.build_merged_table()
    merged.to_csv(OUT / "merged_phase_table_p2.csv", index=False)
    effects = compare.stress_recovery_effects(merged)
    effects.to_csv(OUT / "stress_recovery_effects_p2.csv", index=False)
    hrv_bsr = compare.hrv_baseline_stress_recovery_table(merged)
    hrv_bsr.to_csv(OUT / "hrv_baseline_stress_recovery_p2.csv", index=False)
    compare.sdnn_pct_change_table(merged).to_csv(OUT / "sdnn_pct_change_p2.csv", index=False)
    compare.hr_recovery_latency_table().to_csv(OUT / "hr_recovery_latency_p2.csv", index=False)
    compare.hr_recovery_latency_equivalence_table().to_csv(OUT / "hr_recovery_latency_equivalence_p2.csv", index=False)
    compare.sdnn_recovery_latency_table().to_csv(OUT / "sdnn_recovery_latency_p2.csv", index=False)
    compare.rmssd_recovery_latency_table().to_csv(OUT / "rmssd_recovery_latency_p2.csv", index=False)
    auc_pct = compare.rmssd_recovery_auc_pct_table()
    auc_pct.to_csv(OUT / "rmssd_recovery_auc_pct_p2.csv", index=False)
    compare.plot_rmssd_recovery_auc(OUT / "rmssd_recovery_auc_p2.png")
    compare.plot_rmssd_recovery_pct_bars(auc_pct, OUT / "rmssd_recovery_pct_bars_p2.png")
    compare.task_switch_numeric_summary(merged).to_csv(OUT / "task_switch_numeric_summary_p2.csv", index=False)

    compare.plot_rmssd_trajectory(merged, OUT / "rmssd_trajectory_p2.png")
    compare.plot_sdnn_trajectory(merged, OUT / "sdnn_trajectory_p2.png")
    compare.plot_lf_hf_trajectory(merged, OUT / "lf_hf_trajectory_p2.png")
    compare.plot_recovery_bars(effects, OUT / "recovery_comparison_p2.png")
    compare.plot_task_switch_accuracy_rt(merged, OUT / "task_switch_accuracy_rt_p2.png")
    compare.plot_task_switch_switch_cost(merged, OUT / "task_switch_switch_cost_p2.png")
    compare.plot_task_switch_congruency(merged, OUT / "task_switch_congruency_p2.png")
    compare.plot_hr_timeseries(OUT / "hr_timeseries_p2.png")
    compare.plot_rmssd_windowed_timeseries(OUT / "rmssd_windowed_timeseries_p2.png")
    for cond in compare.CONDITION_SESSIONS:
        compare.plot_hr_timeseries_single(cond, OUT / f"hr_timeseries_{cond}_p2.png")

    print("Done. P2 outputs in research/output/*_p2.*")
