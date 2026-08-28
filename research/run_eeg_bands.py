"""Frontal delta/theta/alpha/beta/gamma trajectories for P1 and P2.

Separate from run_all.py / run_all_p2.py (HRV+behavior pipelines) since this
reads EEG checkpoints directly rather than going through loader.py. Writes
new files only -- does not touch frontal_alpha_epoched.m's existing
frontal_alpha_* outputs.
"""
from pathlib import Path

import eeg_bands

OUT = Path(__file__).resolve().parent / "output"

if __name__ == "__main__":
    print("Computing P1 frontal band power (epoched)...")
    df_p1 = eeg_bands.compute_p1_band_power_epoched()
    df_p1.to_csv(OUT / "frontal_band_power_epoched_p1.csv", index=False)
    eeg_bands.plot_band_power_trajectory(df_p1, eeg_bands.P1_SESSIONS,
                                          OUT / "frontal_band_power_trajectory_p1.png", "P1")
    eeg_bands.plot_band_power_condition_comparison(df_p1, eeg_bands.P1_SESSIONS,
                                                    OUT / "frontal_band_power_condition_comparison_p1.png", "P1")
    print(f"Wrote {OUT / 'frontal_band_power_epoched_p1.csv'}, _trajectory_p1.png, and _condition_comparison_p1.png")

    print("Computing P2 frontal band power (epoched)...")
    df_p2 = eeg_bands.compute_p2_band_power_epoched()
    df_p2.to_csv(OUT / "frontal_band_power_epoched_p2.csv", index=False)
    eeg_bands.plot_band_power_trajectory(df_p2, eeg_bands.P2_SESSIONS,
                                          OUT / "frontal_band_power_trajectory_p2.png", "P2")
    eeg_bands.plot_band_power_condition_comparison(df_p2, eeg_bands.P2_SESSIONS,
                                                    OUT / "frontal_band_power_condition_comparison_p2.png", "P2")
    print(f"Wrote {OUT / 'frontal_band_power_epoched_p2.csv'}, _trajectory_p2.png, and _condition_comparison_p2.png")

    print("Computing P3 frontal band power (epoched)...")
    df_p3 = eeg_bands.compute_p3_band_power_epoched()
    df_p3.to_csv(OUT / "frontal_band_power_epoched_p3.csv", index=False)
    eeg_bands.plot_band_power_trajectory(df_p3, eeg_bands.P3_SESSIONS,
                                          OUT / "frontal_band_power_trajectory_p3.png", "P3")
    eeg_bands.plot_band_power_condition_comparison(df_p3, eeg_bands.P3_SESSIONS,
                                                    OUT / "frontal_band_power_condition_comparison_p3.png", "P3")
    print(f"Wrote {OUT / 'frontal_band_power_epoched_p3.csv'}, _trajectory_p3.png, and _condition_comparison_p3.png")
