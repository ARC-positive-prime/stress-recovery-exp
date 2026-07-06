# MIST — Task Flow

## Phase sequence

```
[Training]  →  Rest  →  Control  →  Experimental
```

Training is skipped when `SKIP_TRAINING = True` (default); fallback RTs are used instead.

---

## Phase details

### 1. Training *(optional — skipped by default)*

| Parameter | Value | Notes |
|-----------|-------|-------|
| `N_TRAINING_TRIALS_PER_LEVEL` | 1 | × 5 levels = **5 trials total** |
| Trial order | Shuffled across levels | |
| Time limit | None | Participant works at own pace |
| Feedback | Correct / Incorrect | Shown for `FEEDBACK_DURATION` (0.5 s) |
| ITI | `ITI_BASE` = 1.0 s | Fixed |
| Output | Mean RT per level | Used to set experimental time limits |

When skipped, `TRAINING_FALLBACK_RT = {1: 3.0, 2: 5.0, 3: 8.0, 4: 10.0, 5: 12.0}` seconds per level is used.

---

### 2. Rest

| Parameter | Value |
|-----------|-------|
| `REST_DURATION` | 10 s (default; set to 90 s for real sessions) |
| Display | "Please rest. The experiment will continue shortly." + countdown |
| Response required | No — timer counts down automatically |
| Early exit | Escape key |

---

### 3. Control *(pre-stress baseline)*

| Parameter | Value | Notes |
|-----------|-------|-------|
| `N_CTRL_TRIALS_PER_LEVEL` | 1 | × 5 levels = **5 trials total** |
| Trial order | Shuffled across levels | |
| Time limit | None | |
| Performance bar | No | |
| Feedback | Correct / Incorrect | |
| ITI | `ITI_BASE` = 1.0 s | Fixed |

Establishes a within-session arithmetic baseline with no stress manipulation.

---

### 4. Experimental *(stress induction)*

| Parameter | Value | Notes |
|-----------|-------|-------|
| `N_EXP_TRIALS_PER_LEVEL` | 1 | × 5 levels = **5 trials total** |
| Trial order | Shuffled across levels | |
| Initial time limit | `mean_RT[level] × EXP_TIME_FRACTION` | Per level; fraction = 0.90 |
| Performance bar | Yes | Rolling accuracy vs. fixed group average (85 %) |
| Feedback | Correct / Incorrect / Too Slow | |
| ITI | Adaptive (see below) | |

#### Adaptive time limit

Checked every `ADAPTIVE_WINDOW` (3) trials **per level** using a rolling window over the accumulated buffer:

| Outcome of last 3 trials (same level) | Effect |
|---------------------------------------|--------|
| All correct | Time limit × 0.90 (tighter) |
| All wrong / timeout | Time limit × 1.10 (looser) |
| Mixed | No change |

Goal: maintain ~50 % accuracy to sustain time pressure throughout the block.

#### Adaptive ITI

```
ITI = ITI_BASE + (time_limit − last_RT)
    clamped to [ITI_MIN, ITI_MAX] = [0.5, 3.0] s
```

Faster responses yield a longer blank; slower responses yield a shorter blank, keeping the total trial epoch roughly constant.

---

## Trial structure (experimental phase)

```
Blank ITI (adaptive, 0.5–3.0 s)
  ↓
Problem + dial + countdown timer  (up to time_limit seconds)
  ↓  [participant presses digit → Enter, or timer expires]
Feedback: CORRECT / INCORRECT / Too Slow  (0.5 s)
```

Control and training trials omit the countdown and performance bar; otherwise the structure is identical.

---

## Stimulus layout

| Element | Position (norm) | Visible in |
|---------|-----------------|-----------|
| Problem box + text | `[−0.10, 0.36]` | Training, Control, Experimental |
| Dial (10 digit buttons) | Right side, centred at height `[0.56, −0.02]` | All trial phases |
| Timer box + MM:SS | `[−0.10, 0.08]` | Experimental only |
| Performance bar | Top of screen (`y = 0.82`) | Experimental only |
| Feedback box + text | `[−0.42, −0.28]` | All trial phases |
| Rest text | `[0, 0.15]` | Rest phase |
| Rest timer | `[0, −0.25]` (repositioned during rest) | Rest phase |

---

## EEG triggers

| Event | Code |
|-------|------|
| Block start — training | 10 |
| Block start — experimental | 20 |
| Block start — rest | 30 |
| Block start — control | 40 |
| Trial onset (flip-locked) | 1 |
| Response submitted | 2 |
| Feedback onset (flip-locked) | 3 |
| Block end | 9 |

---

## Approximate durations (production config)

| Phase | Trials | Approx. time |
|-------|--------|--------------|
| Training | 15 (3/level) | ~5 min |
| Rest | — | 90 s |
| Control | 15 (3/level) | ~5 min |
| Experimental | 30 (6/level) | ~10 min |
| **Total** | | **~22 min** |

Times assume mean RT ~5 s (training) and adaptive limits near 4–10 s depending on level.

> **Current test config** (`N_*_PER_LEVEL = 1`, `REST_DURATION = 10 s`) runs in under 5 minutes and is suitable for development/piloting only.
