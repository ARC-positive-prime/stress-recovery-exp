# MIST Level 5 — Task Flow (`mist_l5.py`)

Single-level variant of the MIST. All problems are generated at the same difficulty level (`LEVEL`, currently configured to 5). There is no training phase and the experimental time limit is hardcoded rather than derived from baseline RTs.

## Phase sequence

```
Rest  →  Control  →  Experimental
```

No training and no end-of-training RT calibration.

---

## Phase details

### 1. Rest

| Parameter | Value |
|-----------|-------|
| `REST_DURATION` | 10 s (default; set to 60 s for real sessions) |
| Display | "Please rest. The experiment will continue shortly." + countdown |
| Response required | No — timer counts down automatically |
| Early exit | Escape key |

---

### 2. Control *(pre-stress baseline)*

| Parameter | Value | Notes |
|-----------|-------|-------|
| `N_CTRL_TRIALS` | 1 | Flat count (not per-level) |
| Level | `LEVEL` = 5 | All problems at maximum difficulty |
| Time limit | None | |
| Performance bar | No | |
| Feedback | Correct / Incorrect | Shown for `FEEDBACK_DURATION` (0.5 s) |
| ITI | `ITI_BASE` = 1.0 s | Fixed |

---

### 3. Experimental *(stress induction)*

| Parameter | Value | Notes |
|-----------|-------|-------|
| `N_EXP_TRIALS` | 20 | Flat count (not per-level) |
| Level | `LEVEL` = 5 | All problems at maximum difficulty |
| Initial time limit | `EXP_TIME_LIMIT` = 4.0 s | Hardcoded — not derived from training |
| Performance bar | Yes | Rolling accuracy vs. fixed group average (85 %) |
| Feedback | Correct / Incorrect / Too Slow | |
| ITI | Adaptive (see below) | |

#### Adaptive time limit

Checked every `ADAPTIVE_WINDOW` (3) trials over the single shared buffer (no per-level split):

| Outcome of last 3 trials | Effect |
|--------------------------|--------|
| All correct | Time limit × 0.90 (tighter) |
| All wrong / timeout | Time limit × 1.10 (looser) |
| Mixed | No change |

Starting from 4.0 s, the limit can tighten or loosen across the 20 trials (up to 6 adaptation checks).

#### Adaptive ITI

```
ITI = ITI_BASE + (time_limit − last_RT)
    clamped to [ITI_MIN, ITI_MAX] = [0.5, 3.0] s
```

---

## Trial structure (experimental phase)

```
Blank ITI (adaptive, 0.5–3.0 s)
  ↓
Problem + dial + countdown timer  (up to time_limit seconds)
  ↓  [participant presses digit → Enter, or timer expires]
Feedback: CORRECT / INCORRECT / Too Slow  (0.5 s)
```

Control trials omit the countdown and performance bar; otherwise structure is identical.

---

## Key differences from `mist.py`

| Aspect | `mist.py` | `mist_l5.py` |
|--------|-----------|--------------|
| Training phase | Yes (optional) | No |
| Levels | 1–5 mixed | Single level (hardcoded) |
| Exp. trial count | `N_EXP_TRIALS_PER_LEVEL × 5` | `N_EXP_TRIALS` (flat) |
| Initial time limit | `mean_RT[level] × 0.90` | `EXP_TIME_LIMIT` = 4.0 s |
| Adaptation buffer | Per-level | Single shared buffer |
| Rest duration | 90 s (production) | 60 s (production) |
| Control trial count | `N_CTRL_TRIALS_PER_LEVEL × 5` | `N_CTRL_TRIALS` (flat) |

---

## Stimulus layout

Identical to `mist.py` — see [mist_flow.md](mist_flow.md#stimulus-layout).

---

## EEG triggers

Same codes as `mist.py` — see [mist_flow.md](mist_flow.md#eeg-triggers). Imported directly from `mist.py`.

---

## Approximate durations (production config)

| Phase | Trials | Approx. time |
|-------|--------|--------------|
| Rest | — | 60 s |
| Control | 1 | ~1–2 min |
| Experimental | 20 | ~3–5 min |
| **Total** | | **~6–8 min** |

Times assume a 4.0 s time limit with moderate adaptive adjustment and ITI averaging ~1.5 s.

> **Current test config** (`N_CTRL_TRIALS = 1`, `N_EXP_TRIALS = 20`, `REST_DURATION = 10 s`) is close to production except for the short rest.
