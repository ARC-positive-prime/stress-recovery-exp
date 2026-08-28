# HR/HRV data preprocessing

Source: Zephyr BioHarness recording `data/zephyr/2026_07_01-12_11_37/`, one
continuous session spanning ses1 (pre-experiment baseline) through ses2/3/4
(neutral/positive/negative conditions). Implemented in `research/loader.py`
(loading + artifact rejection) and `research/hrv.py` (metric computation).

## Input streams

- **`SummaryEnhanced.csv`** — fixed **1 Hz** sample rate (`Page Period(ms):
  1000` in `SessionInfo.txt`), one row per second with an absolute
  timestamp, HR, breathing rate, posture, `HRConfidence`, etc. Used directly
  for the raw HR-over-time plots, and as an independent cross-check on HR
  derived from the RR stream (below).
- **`RR.csv`** — beat-to-beat R-R intervals (`RtoR`, ms). This is
  event-sampled — one value per detected heartbeat, so its *effective* rate
  tracks instantaneous HR (~65–90 samples/min at 65–90 bpm) rather than a
  fixed clock — and critically has **no per-beat timestamp column**.
- **`ECG.csv`** — raw ECG waveform at **250 Hz**. Not used directly for HRV
  metrics (RR is already beat-detected by the device); available if
  waveform-level inspection is ever needed.

## Steps applied, in order

1. **Timestamp reconstruction.** Beat timestamps are rebuilt by cumulatively
   summing `RtoR` starting from the recording's first `SummaryEnhanced`
   timestamp (12:11:37.458). This is what lets RR data be joined to the
   phase timeline and task CSVs on absolute time.

2. **Artifact rejection**, applied to the raw `RtoR` values *before* the
   cumulative sum (so rejected beats don't get folded into the timestamp
   reconstruction of later beats):
   - *Plausible-range filter*: any RR outside 300–2000 ms (30–200 bpm) is
     marked invalid — catches sensor-dropout sentinels such as the `32767`
     value and the anomalous ~3000 ms interval at the very start of the
     recording.
   - *Beat-to-beat jump filter*: any interval differing by >20% from the
     immediately preceding raw interval is marked invalid — catches motion
     artifacts / missed-beat spikes.
   - Result: 8,431 total beats, 8,400 valid (**99.6%** retained).

3. **Adjacency-aware differencing for RMSSD/pNN50.** These metrics depend on
   successive differences between beats. A naive `diff()` on the filtered
   (valid-only) series would silently bridge across a rejected beat and
   understate the true gap there, so differences are only computed between
   valid beats that were also adjacent in the *original, unfiltered* row
   order; any pair straddling a dropped beat is excluded from the RMSSD/pNN50
   calculation entirely.

4. **Minimum-beat floor.** Any phase window with fewer than 10 valid beats
   returns NaN for all HRV metrics rather than a garbage estimate (didn't
   trigger in practice — every phase here has 150+ valid beats).

5. **Cross-validation check (not a transform).** Mean HR from the
   reconstructed RR stream is compared against the independent 1 Hz
   `SummaryEnhanced` HR channel for every phase window — they agree within
   ~0.3 bpm everywhere, which validates that reconstruction/rejection didn't
   introduce timestamp drift.

6. **HR-artifact sanity check (not a transform).** `HRConfidence` from
   `SummaryEnhanced.csv` was checked against the visually "spiky" sections of
   the raw HR trace: only 59/6,456 samples are low-confidence, and all of
   them fall outside the analyzed phase windows — so the spikes reflect real
   physiological variability, not sensor dropout. `EcgNoise`/`EcgAmplitude`
   (also in `SummaryEnhanced.csv`) are available as a further corroborating
   signal-quality check but are not currently pulled into the pipeline.

## Metric-specific handling

- **RMSSD / SDNN / pNN50** (time domain) are computed directly from the
  artifact-rejected, adjacency-respecting RR series at its native
  event-sampled rate — no smoothing or resampling is applied for these.

- **LF/HF ratio** (frequency domain) requires a continuous-time series, so
  for this metric only (`hrv.py::_compute_lf_hf`) the valid RR series is
  additionally:
  - cubic-spline interpolated onto a uniform **4 Hz** grid,
  - detrended (mean-subtracted),
  - passed through Welch's method (`scipy.signal.welch`,
    `nperseg=min(256, n_samples)`) to get a power spectral density.

  Power is integrated (trapezoidal rule) over the standard **LF band
  (0.04–0.15 Hz)** and **HF band (0.15–0.40 Hz)**; `lf_hf_ratio = LF power /
  HF power`. Per Task Force (1996) short-term HRV guidance, LF in particular
  wants ≥5 min of data for a stable estimate — short phases (the 120 s
  "Blank baseline" windows, ~170–240 s Task-Switch windows) should be read as
  indicative rather than fully-converged spectral estimates; only the 300 s+
  MIST/recovery windows meet the conventional minimum.

## Where this is used

The same pipeline (`loader.load_zephyr_rr(reject_artifacts=True)` →
`hrv.compute_hrv_for_window`) backs every HRV number in
`research/FINDINGS.md`, including the phase-aggregate tables, the
sliding-window RMSSD/SDNN/LF-HF trajectory plots, and the recovery-latency
calculations (threshold-crossing and bootstrap-TOST equivalence testing).
