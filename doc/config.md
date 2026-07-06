# MIST — Configuration Reference

All configuration is in the constants block near the top of `mist.py`. No external config file is needed — edit the values directly before running.

## Task parameters

| Constant | Default | Description |
|----------|---------|-------------|
| `N_TRAINING_TRIALS_PER_LEVEL` | `3` | Trials per difficulty level in the training phase (15 total). Increase for a more stable RT baseline at the cost of a longer training block. |
| `N_EXP_TRIALS_PER_LEVEL` | `6` | Trials per level in the experimental (stress) phase (30 total). |
| `N_CTRL_TRIALS_PER_LEVEL` | `6` | Trials per level in the control phase (30 total). |
| `REST_DURATION` | `60.0` | Rest phase duration in seconds. |

## Timing

| Constant | Default | Description |
|----------|---------|-------------|
| `EXP_TIME_FRACTION` | `0.90` | Initial time limit for each experimental trial = training mean RT × this value. Lower values create more time pressure. |
| `ADAPTIVE_WINDOW` | `3` | Number of consecutive trials (per level) before the time limit is re-evaluated. |
| `ADAPTIVE_STEP` | `0.10` | Fraction by which the time limit changes after each adaptive window. All-correct → limit shrinks by 10%; all-wrong/timeout → limit grows by 10%. |
| `FEEDBACK_DURATION` | `0.500` | Duration of the per-trial feedback screen in seconds. |
| `ITI_BASE` | `1.0` | Base inter-trial interval in seconds (blank screen between trials). |
| `ITI_MIN` | `0.5` | Minimum adaptive ITI (seconds). |
| `ITI_MAX` | `3.0` | Maximum adaptive ITI (seconds). In the experimental phase, faster responses produce longer ITIs so the total epoch length stays roughly constant. |

## Performance bar

| Constant | Default | Description |
|----------|---------|-------------|
| `TARGET_ACCURACY` | `0.85` | The reference line shown on the performance bar, presented as the "group average". Positioned at 85% of the bar height. |

The bar fill colour reflects the participant's rolling accuracy (last 10 trials):

| Accuracy | Colour |
|----------|--------|
| > 80% | Green |
| 60–80% | White |
| < 60% | Red |

## EEG / LSL

| Constant | Default | Description |
|----------|---------|-------------|
| `LSL_STREAM_NAME` | `"MIST_Markers"` | Name of the LSL outlet stream. Must match the inlet name configured in your EEG acquisition software. |

### EEG trigger codes

| Event | Code |
|-------|------|
| Training block start | `10` |
| Experimental block start | `20` |
| Rest block start | `30` |
| Control block start | `40` |
| Trial onset | `1` |
| Participant response | `2` |
| Feedback onset | `3` |
| Block end | `9` |

Trial onset and feedback onset triggers are flip-locked (sent via `win.callOnFlip`) to align with the exact monitor refresh when the stimulus first appears.

## Display

| Constant | Default | Description |
|----------|---------|-------------|
| `FULLSCREEN` | `True` | Set to `False` for debugging in a window. |

The window uses normalised units (`norm`), grey background, 1920 × 1080 resolution. Adjust `win = visual.Window(size=...)` in `main()` if your monitor differs.

## CSV output columns

| Column | Description |
|--------|-------------|
| `participant_id` | Entered in the startup dialog. |
| `session` | Session number entered in the startup dialog. |
| `block` | `training`, `experimental`, `rest`, or `control`. |
| `trial` | Trial number within the block (1-indexed). |
| `level` | Arithmetic difficulty level (1–5). |
| `problem` | The expression displayed on screen. |
| `correct_answer` | The correct integer answer (0–9). |
| `participant_answer` | The digits typed by the participant (empty string if timed out). |
| `accuracy` | `1` = correct, `0` = incorrect or timed out. |
| `rt` | Response time in seconds. For timed-out trials this equals `time_limit`. |
| `time_limit` | Time limit applied to this trial (seconds). Empty for training and control. |

## Arithmetic difficulty levels

| Level | Operands | Operators | Example |
|-------|----------|-----------|---------|
| 1 | 2 one-digit | + or − | `7 − 3` |
| 2 | 3 one-digit | + or − (no repeated consecutive) | `4 + 2 − 3` |
| 3 | 3 operands (≥1 double-digit) | +, −, * | `12 * 3 − 8` |
| 4 | 4 operands (1–2 double-digit) | +, −, * | `6 + 14 * 2 − 9` |
| 5 | 4 operands (1–4 double-digit) | must include * and / | `36 / 9 + 5 − 2` |

All solutions are guaranteed to be a single digit (0–9). Division in level 5 is always exact (integer).
