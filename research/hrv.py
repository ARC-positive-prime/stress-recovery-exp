"""
HRV metrics per experiment phase.

RMSSD and pNN50 depend on successive RR *differences*. Because invalid beats
are dropped rather than interpolated, a naive diff() across the filtered
series would silently bridge over rejected/missing beats and understate the
true interval there. To avoid that, successive differences are only computed
between valid beats that were also temporally adjacent in the original
(unfiltered) RR stream.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
from scipy.interpolate import CubicSpline
from scipy.signal import welch

from loader import load_phase_timeline, load_baseline_phase, load_zephyr_rr, load_zephyr_summary

MIN_BEATS = 10

# Frequency-domain HRV (LF/HF) needs a continuous-time series, so the valid
# RR series is cubic-spline interpolated onto a uniform 4 Hz grid (standard
# practice for RR-interval PSD estimation) before Welch's method is applied.
# LF/HF windows shorter than this are too short for a stable LF (0.04-0.15Hz)
# estimate per Task Force (1996) guidance (which recommends >=5 min); we still
# compute it down to 60s for exploratory short-window comparison but the LF
# component in particular should be read cautiously for the 120s phases.
RESAMPLE_HZ = 4.0
MIN_FREQ_DOMAIN_SECONDS = 60
LF_BAND = (0.04, 0.15)
HF_BAND = (0.15, 0.40)

# Shannon entropy of the RR-interval distribution: a fixed bin range/count
# (matching loader.py's 300-2000ms artifact-rejection bounds) is used for
# every window so entropy values are comparable across windows/participants
# -- an auto-ranged histogram per window would make bin widths (and thus
# entropy) incomparable between windows.
ENTROPY_BINS = 20
ENTROPY_RANGE_MS = (300, 2000)


def _compute_shannon_entropy(rr_ms: np.ndarray) -> dict:
    counts, _ = np.histogram(rr_ms, bins=ENTROPY_BINS, range=ENTROPY_RANGE_MS)
    probs = counts[counts > 0] / counts.sum()
    entropy_bits = -np.sum(probs * np.log2(probs))
    return dict(
        shannon_entropy_bits=entropy_bits,
        shannon_entropy_norm=entropy_bits / np.log2(ENTROPY_BINS),
    )


def _compute_lf_hf(valid: pd.DataFrame, start: pd.Timestamp, end: pd.Timestamp) -> dict:
    duration_s = (end - start).total_seconds()
    if len(valid) < MIN_BEATS or duration_s < MIN_FREQ_DOMAIN_SECONDS:
        return dict(lf_power_ms2=np.nan, hf_power_ms2=np.nan, lf_hf_ratio=np.nan)

    t = (valid["timestamp"] - start).dt.total_seconds().to_numpy()
    rr = valid["rr_ms"].to_numpy()

    t_uniform = np.arange(t[0], t[-1], 1 / RESAMPLE_HZ)
    rr_uniform = CubicSpline(t, rr)(t_uniform)
    rr_detrended = rr_uniform - rr_uniform.mean()

    nperseg = min(256, len(rr_detrended))
    freqs, psd = welch(rr_detrended, fs=RESAMPLE_HZ, nperseg=nperseg)

    lf_mask = (freqs >= LF_BAND[0]) & (freqs < LF_BAND[1])
    hf_mask = (freqs >= HF_BAND[0]) & (freqs < HF_BAND[1])
    lf_power = np.trapz(psd[lf_mask], freqs[lf_mask])
    hf_power = np.trapz(psd[hf_mask], freqs[hf_mask])

    return dict(
        lf_power_ms2=lf_power,
        hf_power_ms2=hf_power,
        lf_hf_ratio=lf_power / hf_power if hf_power > 0 else np.nan,
    )


def compute_hrv_for_window(rr_df: pd.DataFrame, start: pd.Timestamp, end: pd.Timestamp) -> dict:
    window = rr_df[(rr_df["timestamp"] >= start) & (rr_df["timestamp"] < end)]
    valid = window[window["valid"]]
    n_beats = len(valid)

    if n_beats < MIN_BEATS:
        return dict(
            n_beats=n_beats,
            mean_hr_bpm=np.nan,
            mean_rr_ms=np.nan,
            sdnn_ms=np.nan,
            rmssd_ms=np.nan,
            pnn50_pct=np.nan,
            lf_power_ms2=np.nan,
            hf_power_ms2=np.nan,
            lf_hf_ratio=np.nan,
            shannon_entropy_bits=np.nan,
            shannon_entropy_norm=np.nan,
        )

    mean_rr_ms = valid["rr_ms"].mean()
    sdnn_ms = valid["rr_ms"].std()

    adjacent = valid.index.to_series().diff() == 1
    diffs = valid["rr_ms"].diff()[adjacent]

    rmssd_ms = np.sqrt((diffs ** 2).mean())
    pnn50_pct = (diffs.abs() > 50).mean() * 100

    return dict(
        n_beats=n_beats,
        mean_hr_bpm=60000 / mean_rr_ms,
        mean_rr_ms=mean_rr_ms,
        sdnn_ms=sdnn_ms,
        rmssd_ms=rmssd_ms,
        pnn50_pct=pnn50_pct,
        **_compute_lf_hf(valid, start, end),
        **_compute_shannon_entropy(valid["rr_ms"].to_numpy()),
    )


def compute_phase_hrv_table() -> pd.DataFrame:
    timeline = pd.concat([load_baseline_phase(), load_phase_timeline()], ignore_index=True)
    timeline = timeline.sort_values("start").reset_index(drop=True)

    rr = load_zephyr_rr()
    summary = load_zephyr_summary()

    rows = []
    for _, phase in timeline.iterrows():
        hrv = compute_hrv_for_window(rr, phase["start"], phase["end"])
        summary_window = summary[(summary["Time"] >= phase["start"]) & (summary["Time"] < phase["end"])]
        rows.append(
            dict(
                session=phase["session"],
                condition=phase["condition"],
                phase_num=phase["phase_num"],
                name=phase["name"],
                start=phase["start"],
                end=phase["end"],
                phase_duration_s=(phase["end"] - phase["start"]).total_seconds(),
                **hrv,
                mean_hr_bpm_summary1hz=summary_window["HR"].mean(),
            )
        )

    return pd.DataFrame(rows)


if __name__ == "__main__":
    table = compute_phase_hrv_table()
    print(table.to_string(index=False))

    output_dir = Path(__file__).resolve().parent / "output"
    output_dir.mkdir(exist_ok=True)
    table.to_csv(output_dir / "phase_hrv.csv", index=False)
