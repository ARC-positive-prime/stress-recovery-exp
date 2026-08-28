"""Run the full pipeline: HRV metrics -> performance metrics -> comparison."""
import hrv
import performance
import compare

if __name__ == "__main__":
    hrv.compute_phase_hrv_table().to_csv("output/phase_hrv.csv", index=False)
    performance.compute_task_switch_metrics().to_csv("output/task_switch_metrics.csv", index=False)
    performance.compute_mist_metrics().to_csv("output/mist_metrics.csv", index=False)
    performance.compute_image_viewing_summary().to_csv("output/image_viewing_summary.csv", index=False)

    merged = compare.build_merged_table()
    merged.to_csv("output/merged_phase_table.csv", index=False)
    effects = compare.stress_recovery_effects(merged)
    effects.to_csv("output/stress_recovery_effects.csv", index=False)
    hrv_bsr = compare.hrv_baseline_stress_recovery_table(merged)
    hrv_bsr.to_csv("output/hrv_baseline_stress_recovery.csv", index=False)
    compare.sdnn_pct_change_table(merged).to_csv("output/sdnn_pct_change.csv", index=False)
    compare.hr_recovery_latency_table().to_csv("output/hr_recovery_latency.csv", index=False)
    compare.hr_recovery_latency_equivalence_table().to_csv("output/hr_recovery_latency_equivalence.csv", index=False)
    compare.sdnn_recovery_latency_table().to_csv("output/sdnn_recovery_latency.csv", index=False)
    compare.rmssd_recovery_latency_table().to_csv("output/rmssd_recovery_latency.csv", index=False)
    auc_pct = compare.rmssd_recovery_auc_pct_table()
    auc_pct.to_csv("output/rmssd_recovery_auc_pct.csv", index=False)
    compare.plot_rmssd_recovery_auc(compare.OUTPUT_DIR / "rmssd_recovery_auc.png")
    compare.plot_rmssd_recovery_pct_bars(auc_pct, compare.OUTPUT_DIR / "rmssd_recovery_pct_bars.png")
    compare.task_switch_numeric_summary(merged).to_csv("output/task_switch_numeric_summary.csv", index=False)
    compare.plot_rmssd_trajectory(merged, compare.OUTPUT_DIR / "rmssd_trajectory.png")
    compare.plot_sdnn_trajectory(merged, compare.OUTPUT_DIR / "sdnn_trajectory.png")
    compare.plot_lf_hf_trajectory(merged, compare.OUTPUT_DIR / "lf_hf_trajectory.png")
    compare.plot_recovery_bars(effects, compare.OUTPUT_DIR / "recovery_comparison.png")
    compare.plot_task_switch_accuracy_rt(merged, compare.OUTPUT_DIR / "task_switch_accuracy_rt.png")
    compare.plot_task_switch_switch_cost(merged, compare.OUTPUT_DIR / "task_switch_switch_cost.png")
    compare.plot_task_switch_congruency(merged, compare.OUTPUT_DIR / "task_switch_congruency.png")
    compare.plot_hr_timeseries(compare.OUTPUT_DIR / "hr_timeseries.png")
    compare.plot_rmssd_windowed_timeseries(compare.OUTPUT_DIR / "rmssd_windowed_timeseries.png")
    for cond in compare.CONDITION_SESSIONS:
        compare.plot_hr_timeseries_single(cond, compare.OUTPUT_DIR / f"hr_timeseries_{cond}.png")
    print("Done. Outputs in analysis/output/")
