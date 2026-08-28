"""Frontal band-power trajectories (delta/theta/alpha/beta/gamma) across the
full 6-phase session, for both participants.

Generalizes frontal_alpha_epoched.m's approach (2s epochs, 1s step, Welch/
periodogram band power, MAD outlier flag) from alpha-only to five bands, and
from MATLAB to Python so it can share plotting conventions with compare.py's
RMSSD trajectory plots (phase-boundary vertical lines, one figure per
participant, one panel per condition).

Both participants' raw channel data live outside a single "clean continuous
recording + boolean retain-mask" shape that frontal_alpha_epoched.m assumes:
  - P1 (ICA-removed-eye-artifact.set/.fdt): exactly that shape already --
    EEG.etc.clean_sample_mask is a ready-made boolean mask over the original
    continuous recording.
  - P2 (checkpoint_04_runica_iclabel_p2.mat, per user instruction -- this is
    the runICA/ICLabel checkpoint from pipeline_v2_trialwindowed_p2.m, BEFORE
    component rejection): has no such mask. Its data is the 3 experiment
    sessions concatenated (via pop_select 'point', done in stage 1 of that
    pipeline) and then further window-rejected (stage 7, eeg_eegrej). The
    boolean mask used here is reconstructed from that dataset's own
    "boundary" events (latency = cut point in the FINAL kept data, duration =
    how many samples were skipped from the pre-rejection axis at that point)
    against a synthetic "orig axis" = the 3 sessions concatenated
    back-to-back per pipeline_v2_trialwindowed_p2.m's own ANCHOR_WALL/
    wall2idx + session bounds. The first and last boundary events are the
    pipeline's leading/trailing pop_select cuts (recording time outside the
    3 sessions), not internal rejections, and are excluded from the
    reconstruction -- verified numerically: excluding them makes
    final_pnts + sum(remaining durations) match the independently-computed
    3-session total to within 2 samples (rounding), whereas including them
    is off by ~343k samples.
"""
from __future__ import annotations

import datetime as dt
from pathlib import Path

import h5py
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import scipy.io as sio
from scipy.signal import welch

REPO_ROOT = Path(__file__).resolve().parent.parent

BANDS = {
    "delta": (1, 4),
    "theta": (4, 8),
    "alpha": (8, 13),
    "beta": (13, 30),
    "gamma": (30, 45),
}

EPOCH_S = 2.0
STEP_S = 1.0
MAD_K = 3.5

PHASE_NAMES = ["blank_baseline", "mist_stress", "taskswitch_poststress",
               "image_viewing", "blank_recovery", "taskswitch_recovery"]

FRONTAL_LABELS = ["Fp1", "Fp2", "F3", "F4", "Fz"]


def _epoch_band_powers(data_getter, mask: np.ndarray, orig_start: int, orig_end: int,
                        phase_t0_s: float, srate: float, n_chan: int) -> pd.DataFrame:
    """Slice [orig_start, orig_end) (orig-axis indices) into overlapping
    EPOCH_S windows stepped by STEP_S, skipping any epoch not fully covered
    by the retain-mask. data_getter(final_start, final_end) -> (n_chan, n)
    array of the actual retained channel data for a FINAL-axis range."""
    epoch_len = round(EPOCH_S * srate)
    step_len = round(STEP_S * srate)
    final_idx_of_orig = np.cumsum(mask) - 1  # -1 where mask is False (unused)

    rows = []
    starts = range(orig_start, orig_end - epoch_len + 1, step_len)
    for os in starts:
        oe = os + epoch_len
        if not mask[os:oe].all():
            continue
        fs = int(final_idx_of_orig[os])
        fe = fs + epoch_len
        seg = data_getter(fs, fe)  # (n_chan, epoch_len)
        freqs, pxx = welch(seg, fs=srate, window="hamming", nperseg=epoch_len,
                            noverlap=0, axis=-1)
        row = {"t_center_s": phase_t0_s + (os - orig_start + epoch_len / 2) / srate}
        for band, (lo, hi) in BANDS.items():
            band_mask = (freqs >= lo) & (freqs <= hi)
            per_chan = np.trapz(pxx[:, band_mask], freqs[band_mask], axis=-1)
            row[band] = per_chan.mean()
        rows.append(row)

    df = pd.DataFrame(rows)
    if df.empty:
        return df
    for band in BANDS:
        v = df[band].to_numpy()
        med = np.median(v)
        mad = np.median(np.abs(v - med))
        df[f"{band}_is_outlier"] = False
        if mad > 0:
            robust_z = 0.6745 * (v - med) / mad
            df[f"{band}_is_outlier"] = np.abs(robust_z) > MAD_K
    return df


# ---------------------------------------------------------------------------
# Participant 1
# ---------------------------------------------------------------------------

P1_SET_DIR = Path(r"C:\Users\ARCLP\OneDrive - UTS\ARCLP\ImageExperiment\stress recovery trial")
P1_SET = "ICA-removed-eye-artifact.set"
P1_FDT = "ICA-removed-eye-artifact.fdt"

P1_ANCHOR_WALL = dt.datetime(2026, 7, 1, 12, 35, 2)
P1_ANCHOR_LSL = 6948.164418754526
P1_EEG_LAST_LSL = 11733.176275069447

P1_SESSIONS = [
    ("neutral", [
        dt.datetime(2026, 7, 1, 12, 43, 17, 421000), dt.datetime(2026, 7, 1, 12, 45, 17, 423000),
        dt.datetime(2026, 7, 1, 12, 50, 49, 728000), dt.datetime(2026, 7, 1, 12, 54, 12, 574000),
        dt.datetime(2026, 7, 1, 12, 59, 24, 681000), dt.datetime(2026, 7, 1, 13, 4, 24, 682000),
        dt.datetime(2026, 7, 1, 13, 7, 34, 0)]),
    ("positive", [
        dt.datetime(2026, 7, 1, 13, 8, 23, 108000), dt.datetime(2026, 7, 1, 13, 10, 23, 112000),
        dt.datetime(2026, 7, 1, 13, 16, 20, 859000), dt.datetime(2026, 7, 1, 13, 19, 27, 928000),
        dt.datetime(2026, 7, 1, 13, 24, 36, 349000), dt.datetime(2026, 7, 1, 13, 29, 36, 354000),
        dt.datetime(2026, 7, 1, 13, 32, 27, 0)]),
    ("negative", [
        dt.datetime(2026, 7, 1, 13, 33, 14, 361000), dt.datetime(2026, 7, 1, 13, 35, 14, 367000),
        dt.datetime(2026, 7, 1, 13, 40, 7, 889000), dt.datetime(2026, 7, 1, 13, 43, 1, 518000),
        dt.datetime(2026, 7, 1, 13, 48, 7, 593000), dt.datetime(2026, 7, 1, 13, 53, 7, 602000),
        dt.datetime(2026, 7, 1, 13, 55, 58, 0)]),
]


def compute_p1_band_power_epoched() -> pd.DataFrame:
    m = sio.loadmat(str(P1_SET_DIR / P1_SET), struct_as_record=False, squeeze_me=True)
    srate = float(m["srate"])
    nbchan = int(m["nbchan"])
    pnts_final = int(m["pnts"])
    mask = m["etc"].clean_sample_mask.astype(bool)
    orig_n = mask.shape[0]
    labels = [c.labels for c in m["chanlocs"]]
    chan_idx = [labels.index(lbl) for lbl in FRONTAL_LABELS]

    data = np.memmap(str(P1_SET_DIR / P1_FDT), dtype="float32", mode="r",
                      shape=(nbchan, pnts_final), order="F")

    def data_getter(fs: int, fe: int) -> np.ndarray:
        return np.asarray(data[chan_idx, fs:fe])

    def wall2lsl(d: dt.datetime) -> float:
        return P1_ANCHOR_LSL + (d - P1_ANCHOR_WALL).total_seconds()

    def lsl2origidx(lsl_t: float) -> int:
        return round((lsl_t - P1_ANCHOR_LSL) * srate)

    all_rows = []
    for cond, bounds in P1_SESSIONS:
        phase_t0_cum = 0.0
        for pi, phase in enumerate(PHASE_NAMES):
            t_start, t_end = bounds[pi], bounds[pi + 1]
            lsl_start, lsl_end = wall2lsl(t_start), min(wall2lsl(t_end), P1_EEG_LAST_LSL)
            os_ = max(0, lsl2origidx(lsl_start))
            oe_ = min(orig_n, lsl2origidx(lsl_end))
            if oe_ - os_ >= 10 * srate:
                df = _epoch_band_powers(data_getter, mask, os_, oe_, phase_t0_cum, srate, len(chan_idx))
                if not df.empty:
                    df.insert(0, "phase", phase)
                    df.insert(0, "condition", cond)
                    all_rows.append(df)
            phase_t0_cum += (t_end - t_start).total_seconds()

    return pd.concat(all_rows, ignore_index=True)



# ---------------------------------------------------------------------------
# Participant 2
# ---------------------------------------------------------------------------

P2_MAT = REPO_ROOT / "data" / "eeg" / "p2" / "checkpoint_04_runica_iclabel_p2.mat"

P2_ANCHOR_WALL = dt.datetime(2026, 7, 15, 17, 54, 49)
P2_SRATE = 500.0

P2_SESSIONS = [
    ("neutral", [
        dt.datetime(2026, 7, 15, 17, 55, 21, 198000), dt.datetime(2026, 7, 15, 17, 57, 24, 264000),
        dt.datetime(2026, 7, 15, 18, 4, 12, 483000), dt.datetime(2026, 7, 15, 18, 7, 11, 298000),
        dt.datetime(2026, 7, 15, 18, 12, 23, 927000), dt.datetime(2026, 7, 15, 18, 17, 26, 940000),
        dt.datetime(2026, 7, 15, 18, 21, 14, 70000)]),
    ("negative", [
        dt.datetime(2026, 7, 15, 18, 21, 14, 70000), dt.datetime(2026, 7, 15, 18, 23, 17, 144000),
        dt.datetime(2026, 7, 15, 18, 28, 0, 724000), dt.datetime(2026, 7, 15, 18, 30, 36, 314000),
        dt.datetime(2026, 7, 15, 18, 35, 43, 820000), dt.datetime(2026, 7, 15, 18, 40, 46, 840000),
        dt.datetime(2026, 7, 15, 18, 44, 12, 806000)]),
    ("positive", [
        dt.datetime(2026, 7, 15, 18, 44, 12, 806000), dt.datetime(2026, 7, 15, 18, 46, 15, 885000),
        dt.datetime(2026, 7, 15, 18, 53, 27, 499000), dt.datetime(2026, 7, 15, 18, 56, 8, 519000),
        dt.datetime(2026, 7, 15, 19, 1, 17, 716000), dt.datetime(2026, 7, 15, 19, 6, 20, 742000),
        dt.datetime(2026, 7, 15, 19, 9, 23, 152000)]),
]


def _read_h5_str(f: h5py.File, ref) -> str:
    arr = f[ref][()]
    return "".join(chr(c) for c in arr.flatten())


def compute_p2_band_power_epoched() -> pd.DataFrame:
    f = h5py.File(str(P2_MAT), "r")
    eeg = f["EEG04_runica"]
    pnts_final = int(eeg["pnts"][()].item())
    data_ds = eeg["data"]  # (pnts_final, n_chan_all), h5py transposes MATLAB dims

    lab_ds = eeg["chanlocs"]["labels"]
    labels = [_read_h5_str(f, lab_ds[i, 0]) for i in range(lab_ds.shape[0])]
    chan_idx = [labels.index(lbl) for lbl in FRONTAL_LABELS]

    def data_getter(fs: int, fe: int) -> np.ndarray:
        return data_ds[fs:fe, :][:, chan_idx].T.astype(np.float64)

    def wall2idx(d: dt.datetime) -> int:
        return round((d - P2_ANCHOR_WALL).total_seconds() * P2_SRATE)

    # --- build synthetic "orig axis" (3 sessions concatenated back-to-back
    # per the wall-clock bounds), and this dataset's own session offsets ---
    session_orig_starts = {}
    cursor = 0
    for cond, bounds in P2_SESSIONS:
        idx_start = wall2idx(bounds[0])
        idx_end = wall2idx(bounds[-1])
        length = idx_end - idx_start + 1
        session_orig_starts[cond] = (cursor, idx_start)  # (orig-axis offset, this session's own wall2idx origin)
        cursor += length
    orig_n = cursor

    # --- reconstruct retain-mask over the orig axis from this dataset's own
    # boundary events, excluding the leading/trailing pop_select cuts ---
    ev = eeg["event"]
    dur_ds, lat_ds = ev["duration"], ev["latency"]
    n_ev = dur_ds.shape[0]
    events = sorted(
        (f[lat_ds[i, 0]][()].item(), f[dur_ds[i, 0]][()].item())
        for i in range(n_ev)
    )
    internal = [(lat, d) for lat, d in events if lat > 1.0 and lat < pnts_final - 1.0]

    mask = np.ones(orig_n, dtype=bool)
    final_pos, orig_pos = 0, 0
    for lat, d in internal:
        cut = int(round(lat - 0.5))  # last final-axis index (0-indexed, inclusive) before this gap
        seg_len = cut - final_pos + 1
        orig_pos += seg_len
        mask[orig_pos: orig_pos + int(d)] = False
        orig_pos += int(d)
        final_pos = cut + 1
    # trailing segment after the last internal boundary needs no mask changes (all True)

    all_rows = []
    for cond, bounds in P2_SESSIONS:
        orig_offset, wall_origin = session_orig_starts[cond]
        phase_t0_cum = 0.0
        for pi, phase in enumerate(PHASE_NAMES):
            t_start, t_end = bounds[pi], bounds[pi + 1]
            os_ = orig_offset + (wall2idx(t_start) - wall_origin)
            oe_ = orig_offset + (wall2idx(t_end) - wall_origin)
            os_, oe_ = max(0, os_), min(orig_n, oe_)
            if oe_ - os_ >= 10 * P2_SRATE:
                df = _epoch_band_powers(data_getter, mask, os_, oe_, phase_t0_cum, P2_SRATE, len(chan_idx))
                if not df.empty:
                    df.insert(0, "phase", phase)
                    df.insert(0, "condition", cond)
                    all_rows.append(df)
            phase_t0_cum += (t_end - t_start).total_seconds()

    return pd.concat(all_rows, ignore_index=True)


# ---------------------------------------------------------------------------
# Participant 3
# ---------------------------------------------------------------------------

# P3's cleaned recording is a single continuous eegprep dataset (no
# concatenation/window-rejection like P2, no separate clean_sample_mask file
# like P1 -- clean_artifacts' ASR correction, not rejection, was used, so the
# full continuous timeline is retained and no mask reconstruction is needed).
P3_SET = REPO_ROOT / "data" / "eeg" / "p3" / "eeg_cleaned_eegprep.set"

# Anchor: main.xdf header <datetime> (local wall clock, tz stripped) vs. the
# Android_EEG stream's first LSL sample timestamp -- same anchoring approach
# as P1_ANCHOR_WALL/P1_ANCHOR_LSL in reconstruct_markers.py, since P3's EEG
# is likewise LSL-clocked and the phase timeline (from Experiment logs) is
# wall-clock. P3_EEG_LAST_LSL bounds phase windows to the actual recording
# (last analyzed phase's end runs ~7s past the last EEG sample).
P3_ANCHOR_WALL = dt.datetime(2026, 7, 23, 17, 19, 42)
P3_ANCHOR_LSL = 611293.1588264691
P3_EEG_LAST_LSL = 616372.6816618786

P3_SESSIONS = [
    ("positive", [
        dt.datetime(2026, 7, 23, 17, 19, 18, 391000), dt.datetime(2026, 7, 23, 17, 21, 36, 727000),
        dt.datetime(2026, 7, 23, 17, 25, 44, 323000), dt.datetime(2026, 7, 23, 17, 28, 20, 130000),
        dt.datetime(2026, 7, 23, 17, 33, 38, 817000), dt.datetime(2026, 7, 23, 17, 38, 47, 172000),
        dt.datetime(2026, 7, 23, 17, 41, 48, 43000)]),
    ("sham", [
        dt.datetime(2026, 7, 23, 17, 41, 48, 43000), dt.datetime(2026, 7, 23, 17, 43, 58, 851000),
        dt.datetime(2026, 7, 23, 17, 46, 44, 441000), dt.datetime(2026, 7, 23, 17, 49, 30, 148000),
        dt.datetime(2026, 7, 23, 17, 54, 37, 769000), dt.datetime(2026, 7, 23, 17, 59, 46, 690000),
        dt.datetime(2026, 7, 23, 18, 3, 5, 558000)]),
    ("negative", [
        dt.datetime(2026, 7, 23, 18, 3, 5, 558000), dt.datetime(2026, 7, 23, 18, 5, 16, 144000),
        dt.datetime(2026, 7, 23, 18, 8, 26, 558000), dt.datetime(2026, 7, 23, 18, 10, 45, 289000),
        dt.datetime(2026, 7, 23, 18, 15, 53, 71000), dt.datetime(2026, 7, 23, 18, 21, 0, 248000),
        dt.datetime(2026, 7, 23, 18, 24, 0, 442000)]),
    ("neutral", [
        dt.datetime(2026, 7, 23, 18, 24, 0, 442000), dt.datetime(2026, 7, 23, 18, 26, 10, 578000),
        dt.datetime(2026, 7, 23, 18, 29, 8, 709000), dt.datetime(2026, 7, 23, 18, 31, 30, 941000),
        dt.datetime(2026, 7, 23, 18, 36, 38, 321000), dt.datetime(2026, 7, 23, 18, 41, 49, 442000),
        dt.datetime(2026, 7, 23, 18, 44, 8, 265525)]),
]


def compute_p3_band_power_epoched() -> pd.DataFrame:
    from eegprep.functions.popfunc.pop_loadset import pop_loadset

    eeg = pop_loadset(str(P3_SET))
    srate = float(eeg["srate"])
    labels = [c["labels"] for c in eeg["chanlocs"]]
    chan_idx = [labels.index(lbl) for lbl in FRONTAL_LABELS]

    data = eeg["data"]  # (nbchan, pnts), full continuous recording, already in memory
    orig_n = data.shape[1]
    mask = np.ones(orig_n, dtype=bool)  # single continuous recording -- nothing to exclude

    def data_getter(fs: int, fe: int) -> np.ndarray:
        return np.asarray(data[chan_idx, fs:fe])

    def wall2lsl(d: dt.datetime) -> float:
        return P3_ANCHOR_LSL + (d - P3_ANCHOR_WALL).total_seconds()

    def lsl2origidx(lsl_t: float) -> int:
        return round((lsl_t - P3_ANCHOR_LSL) * srate)

    all_rows = []
    for cond, bounds in P3_SESSIONS:
        phase_t0_cum = 0.0
        for pi, phase in enumerate(PHASE_NAMES):
            t_start, t_end = bounds[pi], bounds[pi + 1]
            lsl_start, lsl_end = wall2lsl(t_start), min(wall2lsl(t_end), P3_EEG_LAST_LSL)
            os_ = max(0, lsl2origidx(lsl_start))
            oe_ = min(orig_n, lsl2origidx(lsl_end))
            if oe_ - os_ >= 10 * srate:
                df = _epoch_band_powers(data_getter, mask, os_, oe_, phase_t0_cum, srate, len(chan_idx))
                if not df.empty:
                    df.insert(0, "phase", phase)
                    df.insert(0, "condition", cond)
                    all_rows.append(df)
            phase_t0_cum += (t_end - t_start).total_seconds()

    return pd.concat(all_rows, ignore_index=True)


# ---------------------------------------------------------------------------
# Plotting
# ---------------------------------------------------------------------------

BAND_COLORS = {
    "delta": "tab:brown",
    "theta": "tab:purple",
    "alpha": "tab:blue",
    "beta": "tab:orange",
    "gamma": "tab:red",
}

# Fixed color per condition, consistent across all 3 participants' figures
# (P3 adds "sham", which P1/P2 don't have -- give it its own distinct color).
CONDITION_COLORS = {
    "neutral": "tab:gray",
    "positive": "tab:green",
    "negative": "tab:red",
    "sham": "tab:blue",
}


def plot_band_power_trajectory(df: pd.DataFrame, sessions: list, path, participant_label: str) -> None:
    """One panel per condition (small multiples), each showing all 5 bands'
    power over the full 6-phase session, each band expressed as a ratio to
    that condition's own blank_baseline mean (so bands with very different
    absolute power -- e.g. delta vs. gamma -- are visible on one axis).
    Dotted vertical lines mark each phase transition, same convention as
    compare.py's plot_hr_timeseries."""
    conditions = [cond for cond, _ in sessions]
    fig, axes = plt.subplots(1, len(conditions), figsize=(6 * len(conditions), 5), sharey=True)
    if len(conditions) == 1:
        axes = [axes]

    # Precompute all conditions' ratio series first, since sharey=True links
    # every panel's y-axis: a robust ylim has to be computed once, across all
    # bands/conditions in the figure, and applied before any panel draws.
    # Without this, matplotlib autoscales to each panel's own max, and a
    # handful of extreme-but-not-quite-3.5-MAD points (gamma/delta ratios up
    # to ~10-35x baseline are common even after MAD flagging) squash the
    # bulk of the data -- which sits within roughly 0-3x baseline -- into a
    # thin band near y=1, making bands visually indistinguishable.
    ratio_series = {}
    all_clean_ratios = []
    for cond, _ in sessions:
        sub = df[df["condition"] == cond].sort_values("t_center_s")
        baseline = sub[sub["phase"] == "blank_baseline"]
        for band in BANDS:
            clean = sub[~sub[f"{band}_is_outlier"]]
            base_mean = baseline.loc[~baseline[f"{band}_is_outlier"], band].mean()
            if not np.isfinite(base_mean) or base_mean == 0:
                ratio_series[(cond, band)] = None
                continue
            ratio = clean[band] / base_mean
            ratio_series[(cond, band)] = (clean["t_center_s"], ratio)
            all_clean_ratios.append(ratio.to_numpy())

    all_clean_ratios = np.concatenate(all_clean_ratios) if all_clean_ratios else np.array([1.0])
    y_lo, y_hi = np.nanpercentile(all_clean_ratios, [1, 99])
    pad = 0.05 * (y_hi - y_lo)
    y_lo = max(0.0, y_lo - pad)
    y_hi = y_hi + pad

    for ax, (cond, bounds) in zip(axes, sessions):
        for band in BANDS:
            entry = ratio_series[(cond, band)]
            if entry is None:
                continue
            t_center_s, ratio = entry
            ax.plot(t_center_s / 60, ratio, ".",
                    color=BAND_COLORS[band], markersize=3, alpha=0.5, label=band)

        ax.axhline(1.0, color="gray", linestyle="--", linewidth=1.0)
        ax.set_ylim(y_lo, y_hi)

        cum = 0.0
        ymax = ax.get_ylim()[1]
        for pi, phase in enumerate(PHASE_NAMES):
            ax.axvline(cum / 60, color="gray", linestyle=":", linewidth=0.8)
            ax.text(cum / 60, ymax, phase, rotation=90, va="top", ha="right", fontsize=7, color="dimgray")
            cum += (bounds[pi + 1] - bounds[pi]).total_seconds()

        ax.set_title(cond)
        ax.set_xlabel("Minutes since blank baseline start")

    axes[0].set_ylabel("Band power / that condition's own blank-baseline mean")
    handles, labels = axes[0].get_legend_handles_labels()
    by_label = dict(zip(labels, handles))
    fig.legend(by_label.values(), by_label.keys(), loc="upper center", ncol=5, bbox_to_anchor=(0.5, 1.08), markerscale=3)
    fig.suptitle(f"Frontal (Fp1/Fp2/F3/F4/Fz) band power across the session -- {participant_label}", y=1.18)
    fig.tight_layout()
    fig.savefig(path, dpi=150, bbox_inches="tight")
    plt.close(fig)


def plot_band_power_condition_comparison(df: pd.DataFrame, sessions: list, path, participant_label: str) -> None:
    """One panel per BAND (small multiples), with each condition overlaid as
    a phase-mean +/- SE line (ratio to that condition's own blank_baseline
    mean), so conditions can be compared directly against each other within
    a band -- complementary to plot_band_power_trajectory's one-panel-per-
    condition raw-epoch-scatter view. Additive-only: does not touch that
    function or its output files."""
    conditions = [cond for cond, _ in sessions]
    bands = list(BANDS)

    # 2x3 grid (5 bands + 1 empty) reads better than a single 1x5 row: it
    # keeps each panel wide/tall enough to distinguish overlapping condition
    # lines and error bars, without shrinking font/marker sizes.
    n_cols = 3
    n_rows = 2
    fig, axes = plt.subplots(n_rows, n_cols, figsize=(5.5 * n_cols, 4.5 * n_rows), sharex=True)
    axes = axes.flatten()

    x = np.arange(len(PHASE_NAMES))

    for band, ax in zip(bands, axes):
        for cond in conditions:
            sub = df[df["condition"] == cond]
            baseline = sub[sub["phase"] == "blank_baseline"]
            base_mean = baseline.loc[~baseline[f"{band}_is_outlier"], band].mean()
            if not np.isfinite(base_mean) or base_mean == 0:
                continue
            clean = sub[~sub[f"{band}_is_outlier"]]
            ratio = clean[band] / base_mean

            means = np.full(len(PHASE_NAMES), np.nan)
            ses = np.full(len(PHASE_NAMES), np.nan)
            for pi, phase in enumerate(PHASE_NAMES):
                vals = ratio[clean["phase"] == phase]
                if len(vals) == 0:
                    continue
                means[pi] = vals.mean()
                ses[pi] = vals.std(ddof=1) / np.sqrt(len(vals)) if len(vals) > 1 else 0.0

            color = CONDITION_COLORS.get(cond, "black")
            ax.errorbar(x, means, yerr=ses, marker="o", markersize=4, capsize=3,
                        color=color, label=cond, linewidth=1.5)

        ax.axhline(1.0, color="gray", linestyle="--", linewidth=1.0)
        ax.set_title(band)
        ax.set_xticks(x)
        ax.set_xticklabels(PHASE_NAMES, rotation=45, ha="right", fontsize=7)
        ax.set_ylabel("Power / blank-baseline mean")

    for ax in axes[len(bands):]:
        ax.axis("off")

    handles, labels = axes[0].get_legend_handles_labels()
    by_label = dict(zip(labels, handles))
    fig.legend(by_label.values(), by_label.keys(), loc="upper center", ncol=len(by_label),
               bbox_to_anchor=(0.5, 1.04))
    fig.suptitle(f"Frontal (Fp1/Fp2/F3/F4/Fz) band power by phase, condition comparison -- {participant_label}", y=1.1)
    fig.tight_layout()
    fig.savefig(path, dpi=150, bbox_inches="tight")
    plt.close(fig)

