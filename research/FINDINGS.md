# MIST-Stress Pilot: Findings Summary

**Data:** single participant (id=1), one recording day (2026-07-01), 4 sessions:
ses1 = pre-experiment task-switch baseline (no stressor), ses2/3/4 = MIST-stress
blocks with image-viewing condition neutral / positive / negative respectively,
run back-to-back in that fixed order. Continuous Zephyr BioHarness ECG/HR
recording (`data/zephyr/2026_07_01-12_11_37/`) covers the entire session.
Full pipeline and all output tables/plots are in `research/` (`run_all.py`
regenerates everything into `research/output/`).

**Important caveat up front:** this is an n=1, non-counterbalanced, single-day
dataset — neutral/positive/negative always occur in that order (ses2→3→4), so
condition is confounded with time-on-task, fatigue, and practice effects.
Everything below is a descriptive, within-subject account of what happened in
*this* recording, not a statistically tested or generalizable effect.

## 1. Stress induction (MIST) worked as intended

| Session | Condition | Accuracy | Mean RT (answered) | % Unanswered |
|---|---|---|---|---|
| 2 | neutral | **45.7%** | 3.60 s | 25.7% |
| 3 | positive | **42.9%** | 4.57 s | 25.7% |
| 4 | negative | **51.4%** | 3.76 s | 34.3% |

Accuracy in the real (rigged) MIST block sits at 43–51% with a quarter to a
third of trials timing out unanswered in every session — the classic MIST
pattern of engineered failure/time pressure. This gives confidence the
physiological "post-stress" readings that follow actually reflect a stress
response, not a null manipulation.

## 2. Heart-rate/HRV picture across phases

### Raw HR trajectory (`output/hr_timeseries.png`)

Before the phase-level HRV summaries below, `output/hr_timeseries.png` plots
the 1Hz HR stream itself (15s rolling mean to cut beat-to-beat noise) for all
three conditions on one shared axis: elapsed minutes since each session's own
`Blank baseline` start (so the three conditions' clocks line up despite
starting at different absolute times), with vertical dashed lines marking
each phase transition (averaged across the 3 sessions, since exact phase
durations differ slightly by a few tens of seconds), and a solid horizontal
line per condition at that condition's own pre-MIST baseline HR.

- HR visibly rises above each condition's own baseline line shortly after
  "MIST starts" in the neutral and negative conditions (positive shows an
  initial elevated spike right at t=0 before the recording stabilizes, so its
  MIST-onset rise is less visually distinct against that noisier start).
- HR does **not** cleanly settle back down at "Recovery (blank) starts" —
  across all three conditions it stays variable and often above baseline
  through Image Viewing and both recovery phases, rather than monotonically
  decaying to the pre-stress line. This is consistent with the phase-mean
  numbers in the table below (mean HR only varies ~74–81 bpm across *all*
  phases, stress included) — the visually "obvious" stress-then-recovery HR
  swing one might expect from a simple stressor is present in RMSSD/SDNN
  more than in raw mean HR, which stays fairly flat throughout.


### Preprocessing (`research/loader.py`, `research/hrv.py`)

The Zephyr BioHarness exports two relevant streams from the single
continuous recording in `data/zephyr/2026_07_01-12_11_37/`:

- **`SummaryEnhanced.csv`** — fixed **1 Hz** sample rate (`Page Period(ms):
  1000` in `SessionInfo.txt`), with an absolute timestamp per row (HR, BR,
  posture, etc.). Used directly, and also as an independent cross-check on
  HR derived from RR (below).
- **`RR.csv`** — beat-to-beat R-R intervals (`RtoR`, ms). This is
  event-sampled (one value per detected heartbeat, so the *effective* rate
  tracks instantaneous HR, ~65–90 samples/min at 65–90 bpm), not a fixed
  clock, and critically **has no per-beat timestamp column**.

Steps applied, in order:

1. **Timestamp reconstruction.** Beat timestamps are rebuilt by
   cumulatively summing `RtoR` starting from the recording's first
   `SummaryEnhanced` timestamp (12:11:37.458). This is what lets RR data be
   joined to the phase timeline and task CSVs on absolute time.
2. **Artifact rejection**, applied to the raw `RtoR` values *before* the
   cumulative sum (so rejected beats don't get folded into the timestamp
   reconstruction of later beats):
   - *Plausible-range filter*: any RR outside 300–2000 ms (30–200 bpm) is
     marked invalid — this catches sensor-dropout sentinels such as the
     `32767` value and the anomalous ~3000 ms interval at the very start of
     the recording.
   - *Beat-to-beat jump filter*: any interval differing by >20% from the
     immediately preceding raw interval is marked invalid — catches motion
     artifacts / missed-beat spikes.
   - Result: 8,431 total beats, 8,400 valid (**99.6%** retained).
3. **Adjacency-aware differencing for RMSSD/pNN50.** These metrics depend
   on successive differences between beats. A naive `diff()` on the
   filtered (valid-only) series would silently bridge across a rejected
   beat and understate the true gap there, so differences are only computed
   between valid beats that were also adjacent in the *original, unfiltered*
   row order; any pair straddling a dropped beat is excluded from the
   RMSSD/pNN50 calculation entirely.
4. **Minimum-beat floor.** Any phase window with fewer than 10 valid beats
   returns NaN for all HRV metrics rather than a garbage estimate (didn't
   trigger in practice — every phase here has 150+ valid beats).
5. **Cross-validation check (not a transform).** Mean HR from the
   reconstructed RR stream is compared against the independent 1 Hz
   `SummaryEnhanced` HR channel for every phase window — they agree within
   ~0.3 bpm everywhere, which validates that reconstruction/rejection didn't
   introduce timestamp drift.

RMSSD/SDNN/pNN50 (time domain) are computed directly from the
artifact-rejected, adjacency-respecting RR series at its native
event-sampled rate — no smoothing/resampling was applied for those.

**LF/HF ratio (frequency domain)** does require a continuous-time series, so
for that metric only (`hrv.py::_compute_lf_hf`) the valid RR series is
additionally cubic-spline interpolated onto a uniform **4 Hz** grid, detrended
(mean-subtracted), and passed through Welch's method (`scipy.signal.welch`,
`nperseg=min(256, n_samples)`) to get a power spectral density. Power is
integrated (trapezoidal rule) over the standard **LF band (0.04–0.15 Hz)**
and **HF band (0.15–0.40 Hz)**; `lf_hf_ratio = LF power / HF power`. Per
Task Force (1996) short-term HRV guidance, LF in particular wants ≥5 min of
data for a stable estimate, so the two 120s "Blank baseline" windows and the
~170–240s Task-Switch windows below should be read as indicative, not
fully-converged spectral estimates; only the 300s+ MIST/recovery windows meet
the conventional minimum.

RMSSD (ms) by phase and condition (see `output/rmssd_trajectory.png`):

| Phase | neutral | positive | negative |
|---|---|---|---|
| Blank baseline (120s) | 25.8 | 23.9 | 22.6 |
| MIST L5 (stressor) | **17.6** | 21.9 | 20.7 |
| Task-Switch (post-stress) | 23.7 | 26.8 | 28.3 |
| Image Viewing | 24.4 | 22.9 | 28.1 |
| Blank screen recovery (300s) | 21.2 | 28.5 | 26.3 |
| Task-Switch (recovery) | 22.5 | 27.6 | 29.8 |
| *(pre-experiment baseline, ses1)* | *20.3* | | |

- **RMSSD drops during MIST stress in all three sessions** relative to the
  preceding blank baseline (delta: −8.3 ms neutral, −2.0 ms positive, −1.9 ms
  negative), consistent with a sympathetic/parasympathetic-withdrawal
  response to the stressor. The drop is clearly largest in the neutral
  (first, ses2) session.
- After MIST, RMSSD rebounds and by the "Task-Switch (post-stress)" phase is
  already back above (or near) the pre-stress baseline in every condition —
  the acute reactivity is short-lived.
- Mean HR stays in a narrow 74–81 bpm band throughout (see
  `output/phase_hrv.csv`), i.e. the RMSSD/vagal changes are not simply
  tracking gross HR shifts.
- The 1Hz Zephyr HR stream and the RR-reconstructed HR agree to within
  ~0.3 bpm at every phase, validating the beat-timestamp reconstruction.

### SDNN, RMSSD, and LF/HF at baseline vs. stress induction vs. recovery

To keep the comparison apples-to-apples, "baseline" = the pre-MIST
`Blank baseline (120s)` phase, "stress induction" = `MIST L5`, and
"recovery" = the post-image-viewing `Blank screen (300s)` phase — all three
are passive, no-task windows, so differences reflect autonomic state rather
than concurrent cognitive load (unlike the Task-Switch blocks). From
`output/hrv_baseline_stress_recovery.csv`:

| Condition | Phase | SDNN (ms) | RMSSD (ms) | LF power (ms²) | HF power (ms²) | LF/HF ratio |
|---|---|---|---|---|---|---|
| neutral | baseline | 47.0 | 25.8 | 329.1 | 296.9 | 1.11 |
| neutral | stress induction | 35.3 | 17.6 | 158.3 | 134.9 | 1.17 |
| neutral | recovery | 45.2 | 21.2 | 374.1 | 179.4 | **2.08** |
| positive | baseline | 55.0 | 23.9 | 686.1 | 182.8 | 3.75 |
| positive | stress induction | 37.4 | 21.9 | 296.2 | 194.4 | 1.52 |
| positive | recovery | 45.9 | 28.5 | 473.8 | 361.7 | 1.31 |
| negative | baseline | 40.2 | 22.6 | 750.8 | 187.5 | 4.00 |
| negative | stress induction | 34.1 | 20.7 | 284.6 | 197.4 | 1.44 |
| negative | recovery | 55.5 | 26.3 | 1323.7 | 275.0 | 4.81 |

- **SDNN drops from baseline to stress induction in all three conditions**
  (neutral 47.0→35.3, positive 55.0→37.4, negative 40.2→34.1) — overall HR
  variability is suppressed under the MIST stressor, consistent with the
  RMSSD drop noted above (both reflect reduced autonomic modulation, largely
  vagal, during acute stress).
- **LF/HF ratio falls from baseline to stress induction in positive (3.75→
  1.52) and negative (4.00→1.44)**, i.e. the sympathetic/parasympathetic
  balance shifts *toward* HF (vagal) power during MIST in those two
  conditions — the opposite of the classic "LF/HF rises under stress"
  expectation, likely because the drop in absolute LF power is even larger
  than the drop in HF power (see LF/HF power columns). **Neutral instead
  shows LF/HF roughly flat (1.11→1.17)** across baseline→stress. This is a
  case where the ratio and the component powers tell different stories, and
  with 120s baseline windows short of the ≥5 min Task Force recommendation
  for LF, these ratios should be treated as suggestive rather than
  definitive.
- **By recovery, SDNN and RMSSD both rebound toward (or above) baseline
  values in every condition** (e.g. negative SDNN 34.1→55.5, above its own
  baseline of 40.2) — consistent with the parasympathetic-rebound pattern
  expected after an acute stressor ends.
- **LF/HF at recovery diverges by condition**: it *overshoots* baseline in
  neutral (1.11→2.08) and negative (4.00→4.81), but stays *below* baseline in
  positive (3.75→1.31). Combined with the RMSSD-recovery pattern in §3
  (RMSSD keeps declining through neutral's Task-Switch recovery window while
  rising in positive/negative), this is another point where neutral looks
  qualitatively different from the two valenced conditions — again, given the
  fixed non-randomized session order, this could reflect either the neutral
  image content or simply being the first (least-practiced/least-fatigued)
  session.

## 3. Recovery deltas by condition (recovery − post-stress)

From `output/stress_recovery_effects.csv`:

| Condition | Δ RMSSD (ms) | Δ HR (bpm, +ve=drop) | Δ Task-switch accuracy (pp) | Δ Task-switch RT (s, +ve=faster) |
|---|---|---|---|---|
| neutral | **−1.15** | +2.43 | +4.0 | +0.13 |
| positive | +0.84 | +2.27 | +4.0 | +0.18 |
| negative | **+1.51** | +0.05 | +2.0 | +0.03 |

- Task-switch accuracy and RT both improve from post-stress to recovery in
  all three conditions (accuracy +2 to +4 points, RT 0.03–0.18 s faster) —
  performance recovers regardless of what was viewed during the interim.
- RMSSD recovery is the one metric that differs by condition: it *keeps
  falling* through the neutral-condition recovery window, but *rises* in the
  positive and (most) negative conditions. Given the fixed session order,
  this is equally consistent with "valence changed autonomic recovery" or
  "the participant was just becoming more physiologically stable/practiced
  over the ~75-minute session" — the design can't separate those explanations
  from a single run.

## 4. Task-switch performance: post-stress vs. recovery

### How these metrics are computed (`research/performance.py::compute_task_switch_metrics`)

Each row of `TaskSwitch_*.csv` is one trial with columns `accuracy` (0/1),
`rt` (seconds), `timed_out` (0/1), `is_switch` (1 = switch trial, 0 = repeat
trial, blank on the first trial of a block since there's no prior trial to
switch from), and `congruent` (1/0). Metrics are computed separately per
block (one block = one phase instance: baseline, post-stress, or recovery):

- **`accuracy_pct`** = `100 × sum(accuracy) / n_trials`, over *all* trials in
  the block. Timed-out trials are scored as incorrect (`accuracy=0`) rather
  than excluded — a non-response under time pressure is treated as an error,
  which is the standard convention for switch-cost/flanker-style paradigms.
- **`mean_rt_correct_s`** = mean `rt`, restricted to trials with
  `accuracy==1` and `timed_out==0` (RT is only meaningful for genuine,
  timely responses).
- **`switch_cost_rt_s`** = mean correct RT on `is_switch==1` trials minus
  mean correct RT on `is_switch==0` trials. Positive = switch trials slower
  than repeat trials (the canonical/expected direction).
- **`switch_cost_acc_pct`** = accuracy on `is_switch==0` trials minus
  accuracy on `is_switch==1` trials (all trials, not just correct ones, since
  accuracy is the outcome being measured). Positive = repeat trials more
  accurate than switch trials (canonical direction).
- **`congruency_effect_rt_s`** = mean correct RT on `congruent==0`
  (incongruent) trials minus mean correct RT on `congruent==1` trials.
  Positive = incongruent trials slower (canonical direction).
- **`congruency_effect_acc_pct`** = accuracy on `congruent==1` trials minus
  accuracy on `congruent==0` trials. Positive = congruent trials more
  accurate (canonical direction).

Each block in this dataset has n=50 trials, so these are single-block point
estimates (no trial-level resampling/bootstrapping or across-block
averaging within a condition), which is why they're described as noisy
rather than statistically confirmed effects.

All blocks are n=50 trials; overall accuracy (92–98%) and correct-RT
(0.87–1.17 s) stay in a plausible range throughout, so nothing looks
behaviorally degraded at the block level. The more diagnostic measures are
the *switch cost* (repeat vs. switch trials) and *congruency effect*
(congruent vs. incongruent), from `output/task_switch_metrics.csv`:

| Phase | Condition | n trials | Accuracy (%) | Mean correct RT (s) | RT switch cost (s) | Acc. switch cost (pp) | RT congruency (s) | Acc. congruency (pp) |
|---|---|---|---|---|---|---|---|---|
| Baseline (ses1, no stress) | — | 50 | 92.0 | 1.141 | +0.062 | **+9.93** | −0.006 | **+14.81** |
| Post-stress | neutral | 50 | 92.0 | 1.168 | +0.044 | −3.49 | +0.194 | −8.00 |
| Recovery | neutral | 50 | 96.0 | 1.039 | −0.072 | −0.50 | +0.281 | +1.31 |
| Post-stress | positive | 50 | 94.0 | 1.051 | −0.072 | −2.86 | −0.135 | −5.52 |
| Recovery | positive | 50 | 98.0 | 0.873 | +0.053 | **+3.57** | +0.025 | +4.55 |
| Post-stress | negative | 50 | 96.0 | 0.960 | +0.080 | −0.17 | −0.055 | +7.14 |
| Recovery | negative | 50 | 98.0 | 0.928 | +0.063 | **+4.35** | +0.121 | −4.76 |

(Positive = canonical direction: switch/incongruent trials slower or less
accurate than repeat/congruent trials.)

- **At baseline (no stressor), the canonical costs are large and clean**:
  switching costs ~10 accuracy points, and congruency costs ~15 accuracy
  points. This is the expected task-switch/congruency signature when the
  participant isn't under acute stress.
- **Post-stress, these costs shrink or invert** in every condition: the
  accuracy switch cost goes slightly negative in neutral and positive
  (switch trials as accurate as, or more accurate than, repeat trials), and
  the congruency effect flips sign in neutral and positive too (incongruent
  trials *more* accurate than congruent). This is consistent with acute
  stress narrowing attentional control enough to blunt the normal
  cost/benefit structure of the task, though at n=50 trials/block these are
  noisy single-block estimates, not statistically confirmed effects.
- **By recovery, the accuracy switch cost returns to the canonical
  (positive) direction in positive (+3.57 pp) and negative (+4.35 pp)
  conditions**, approaching the baseline magnitude — i.e. normal
  switch-cost structure re-emerges after the ~8-minute recovery window in
  those two conditions. Neutral recovery instead stays near zero (−0.50 pp)
  and its RT switch cost is reversed (−0.072 s, switch faster than repeat).
- The congruency effect doesn't show as clean a recovery pattern: it
  improves toward canonical in neutral (−8.00 → +1.31 pp) and stays
  canonical-but-shrinks in positive (recovery ≈ post-stress), but reverses
  sign again in negative (+7.14 → −4.76 pp).
- Net picture: recovery of the *switch cost specifically* (not overall
  accuracy/RT, which recovers similarly in all three conditions per §3) is
  most complete in the positive and negative conditions and least complete
  in neutral — the opposite ordering from the RMSSD recovery trend in §3,
  which is worth flagging rather than resolving, since the two measures
  point in different directions for the neutral condition.

## 5. Bottom line

- The MIST stressor reliably induced acute vagal withdrawal (RMSSD drop)
  alongside a large drop in arithmetic accuracy, in every session — the
  induction is working.
- Overall task-switch accuracy/RT recovers within a few minutes after the
  stressor in all three conditions and doesn't distinguish image valence
  (§3), but the *switch cost* specifically tells a different story: it's
  blunted or reversed post-stress everywhere, and only clearly returns to
  its canonical baseline shape by recovery in the positive and negative
  conditions, not neutral (§4).
- RMSSD recovery (§3) and switch-cost recovery (§4) disagree on the neutral
  condition in particular — RMSSD keeps declining through neutral recovery
  while switch cost also fails to normalize there, but for positive/negative
  the two measures move in the same "recovered" direction. Because
  conditions were run in a fixed, non-randomized order in a single session,
  none of this can be attributed to image valence itself without
  replication across counterbalanced sessions/participants.

## 6. Concise numeric summary (accompanies the graphs)

Computed by `research/compare.py::sdnn_pct_change_table`,
`::hr_recovery_latency_table`, and `::task_switch_numeric_summary`; raw
tables in `output/sdnn_pct_change.csv`, `output/hr_recovery_latency.csv`,
`output/task_switch_numeric_summary.csv`.

### 6.1 SDNN percent change per phase (vs. that condition's own Blank baseline)

Recovery is broken into its two constituent phases separately, as requested,
rather than collapsed into one "recovery" number.

**Neutral** (baseline SDNN = 47.0 ms):
- MIST L5 (stress): 35.3 ms (**−24.9%**)
- Task-Switch post-stress: 33.8 ms (**−28.1%**)
- Image Viewing: 39.8 ms (**−15.2%**)
- Blank screen recovery: 45.2 ms (**−3.8%**)
- Task-Switch recovery: 51.9 ms (**+10.5%**)

**Positive** (baseline SDNN = 55.0 ms):
- MIST L5 (stress): 37.4 ms (**−32.1%**)
- Task-Switch post-stress: 36.8 ms (**−33.2%**)
- Image Viewing: 56.1 ms (**+2.0%**)
- Blank screen recovery: 45.9 ms (**−16.5%**)
- Task-Switch recovery: 52.6 ms (**−4.4%**)

**Negative** (baseline SDNN = 40.2 ms):
- MIST L5 (stress): 34.1 ms (**−15.4%**)
- Task-Switch post-stress: 38.9 ms (**−3.5%**)
- Image Viewing: 57.4 ms (**+42.5%**)
- Blank screen recovery: 55.5 ms (**+37.9%**)
- Task-Switch recovery: 44.0 ms (**+9.3%**)

Reading across conditions: SDNN bottoms out at MIST/post-stress in all three
(−24.9% to −33.2%), but the *recovery* pattern differs sharply by phase —
neutral recovers gradually across both recovery phases (−3.8% → +10.5%),
positive dips *further* during its blank recovery phase before rebounding
in Task-Switch recovery (−16.5% → −4.4%), and negative overshoots massively
during Image Viewing and stays elevated through blank recovery before
settling back near baseline by Task-Switch recovery (+42.5% → +37.9% →
+9.3%).

### 6.2 Time/rate to return to baseline HR (60s-smoothed, sustained ≥30s)

"Recovered" = first point after MIST ends where smoothed HR drops to ≤ that
condition's own pre-MIST baseline HR and stays there for at least 30
consecutive seconds (a single noisy dip doesn't count).

| Condition | Baseline HR | Peak HR (elapsed) | MIST ends (elapsed) | Recovers at (elapsed) | Time from MIST end | Time from peak | Recovery occurs during | Decline rate |
|---|---|---|---|---|---|---|---|---|
| neutral | 74.9 bpm | 84.4 bpm @ 2.53 min | 7.54 min | **17.47 min** | **9.93 min (596 s)** | 14.93 min | Blank screen (300s) recovery | 0.64 bpm/min |
| positive | 79.2 bpm | 82.9 bpm @ 2.87 min | 7.96 min | **7.97 min** | **0.01 min (1 s)** | 5.10 min | Task-Switch (post-stress) | 0.71 bpm/min |
| negative | 77.7 bpm | 80.9 bpm @ 6.88 min | 6.89 min | **7.75 min** | **0.86 min (52 s)** | 0.87 min | Task-Switch (post-stress) | 3.61 bpm/min |

- **Neutral** shows the clearest, most interpretable pattern: a real ~9.5 bpm
  stress peak above baseline, taking nearly 10 minutes after MIST ends to
  sustainedly settle back down — not until well into the Blank screen
  recovery phase.
- **Positive and negative** both show HR "recovering" almost immediately
  (within 1 second to under a minute of MIST ending) — but this is because
  their MIST-induced HR peaks were much smaller (only ~3–4 bpm above
  baseline vs. neutral's ~9.5 bpm), so the smoothed trace re-crosses the
  baseline almost trivially rather than reflecting a meaningfully large
  autonomic rebound. The "decline rate" numbers for these two conditions
  should be read with that caveat — a fast rate over a small gap is not the
  same recovery magnitude as neutral's slower rate over a much larger gap.

### 6.2b Time/rate to return to baseline SDNN (60s sliding window, sustained ≥30s)

SDNN can't be read off a single instant like HR — it's a dispersion
statistic, so it's computed here from a sliding 60s window of RR intervals
(stepped every 10s; same ≥30s sustained-crossing rule as §6.2, using
`research/compare.py::sdnn_recovery_latency_table`). "Recovery" here means
SDNN *rising* back up to baseline (opposite direction from HR, since SDNN
*drops* under stress).

| Condition | Baseline SDNN | Trough SDNN (elapsed) | MIST ends (elapsed) | Recovers at (elapsed) | Time from MIST end | Time from trough | Recovery occurs during | Rise rate |
|---|---|---|---|---|---|---|---|---|
| neutral | 47.0 ms | 18.1 ms @ 6.17 min | 7.54 min | **10.83 min** | **3.29 min (198 s)** | 4.67 min | Task-Switch (post-stress) | 6.18 ms/min |
| positive | 55.0 ms | 17.4 ms @ 4.17 min | 7.96 min | **11.17 min** | **3.20 min (192 s)** | 7.00 min | Image Viewing (positive) | 5.37 ms/min |
| negative | 40.2 ms | 19.8 ms @ 6.17 min | 6.89 min | **7.17 min** | **0.27 min (16 s)** | 1.00 min | Task-Switch (post-stress) | 20.40 ms/min |

**Important caveat, more so than for HR:** SDNN is considerably noisier at
this time resolution than HR, and a ≥30s sustained crossing back above
baseline can still be a *brief excursion* rather than a durable recovery —
the maximum consecutive run neutral and positive spend above baseline
anywhere in the whole post-MIST recording is only 40s (checked directly
against the trajectory), i.e. they touch baseline and dip back below it
again shortly after. This is consistent with §6.1's phase-level numbers:
positive's SDNN is still net **−4.4%** below baseline by the final
Task-Switch recovery phase despite "recovering" at the 11.17-minute mark
here, and neutral only nets positive (**+10.5%**) at the very last phase.
Only negative's crossing (at 7.17 min, only 16s after MIST ends) lines up
with a genuinely sustained upward trend, matching its large, durable
overshoot during Image Viewing seen in §6.1 (+42.5%). In short: treat the
SDNN crossing time as "first touched baseline," not "stayed recovered from
this point on" — the phase-level percent-change table in §6.1 is the more
reliable indicator of where each condition's SDNN actually nets out.

### 6.3 Task-switch metrics: post-stress vs. recovery (all conditions)

Delta is defined so **positive always means "improved/more canonical
direction"**: for accuracy and switch-cost/congruency metrics, delta =
recovery − post-stress; for RT, delta = post-stress − recovery (so positive
= recovery is faster). `pct_change_recovery_vs_baseline` is recovery's %
change from the shared pre-experiment (no-stress) baseline — **omitted below
for switch-cost/congruency metrics**, since their baseline values are close
to zero (e.g. −0.006s), making a percent change explode to meaningless
numbers (thousands of percent) for a tiny absolute shift; deltas are given
instead for those.

**Accuracy (%)** — baseline 92.0%:
- neutral: post-stress 92.0 → recovery 96.0 (Δ **+4.0 pp**, +4.3% vs. baseline)
- positive: post-stress 94.0 → recovery 98.0 (Δ **+4.0 pp**, +6.5% vs. baseline)
- negative: post-stress 96.0 → recovery 98.0 (Δ **+2.0 pp**, +6.5% vs. baseline)

**Correct-trial RT (s)** — baseline 1.141 s:
- neutral: post-stress 1.168 → recovery 1.039 (Δ **+0.129 s faster**, −8.9% vs. baseline)
- positive: post-stress 1.051 → recovery 0.873 (Δ **+0.178 s faster**, −23.4% vs. baseline)
- negative: post-stress 0.960 → recovery 0.928 (Δ **+0.032 s faster**, −18.6% vs. baseline)

**RT switch cost (s)** — baseline +0.062 s:
- neutral: post-stress +0.044 → recovery **−0.072** (Δ −0.116 s, direction reverses)
- positive: post-stress **−0.072** → recovery +0.053 (Δ +0.125 s, direction restores toward baseline)
- negative: post-stress +0.080 → recovery +0.063 (Δ −0.017 s, stays canonical, close to baseline)

**Accuracy switch cost (pp)** — baseline +9.93 pp:
- neutral: post-stress −3.49 → recovery −0.50 (Δ +2.99 pp, still reversed at recovery)
- positive: post-stress −2.86 → recovery **+3.57** (Δ +6.43 pp, restores toward baseline)
- negative: post-stress −0.17 → recovery **+4.35** (Δ +4.51 pp, restores toward baseline)

**RT congruency effect (s)** — baseline −0.006 s (~0):
- neutral: post-stress +0.194 → recovery +0.281 (Δ +0.087 s)
- positive: post-stress −0.135 → recovery +0.025 (Δ +0.160 s)
- negative: post-stress −0.055 → recovery +0.121 (Δ +0.176 s)

**Accuracy congruency effect (pp)** — baseline +14.81 pp:
- neutral: post-stress −8.00 → recovery +1.31 (Δ +9.31 pp, still far below baseline)
- positive: post-stress −5.52 → recovery +4.55 (Δ +10.06 pp, still below baseline but improved most)
- negative: post-stress +7.14 → recovery **−4.76** (Δ −11.90 pp, only condition where recovery is *worse* than post-stress)
