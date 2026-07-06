# Task-Switching Test — Usage & Config

## Overview

`task_switch.py` is a Parity / Magnitude task-switching paradigm designed to measure cognitive flexibility (switch costs) in EEG experiments.

Participants judge digits on two alternating dimensions — **parity** (Odd / Even) or **magnitude** (Small / Large) — cued on each trial by a coloured word.  Switch costs (slower RT on switch vs. repeat trials) index executive control.

## Phase order

```
[Practice Pure Parity]    →  Pure Parity block  (32 trials)
[Practice Pure Magnitude] →  Pure Magnitude block (32 trials)
[Practice Mixed]          →  Mixed blocks  (4 × 48 = 192 trials, with breaks)
```

Pure blocks establish single-task baselines.  Mixing costs and switch costs are derived from the mixed blocks.

## Running

```bash
uv run python task_switch.py
```

A dialog asks for **Participant ID** and **Session** number.

## Response mapping

| Key | Parity task | Magnitude task |
|-----|-------------|----------------|
| ← Left arrow | Odd | Small (1–4) |
| → Right arrow | Even | Large (6–9) |

The mapping is the same for both tasks throughout the experiment.

## Trial structure

```
Blank ITI (500 ms)
  ↓
Fixation cross (500 ms)
  ↓
Cue alone (200 ms)        — PARITY? (blue) or MAGNITUDE? (orange)
  ↓
Cue + Digit (≤ 2 000 ms)  — respond with ← or →
  ↓
Fixation cross (500 ms)    — no outcome feedback
```

## Config constants

| Constant | Default | Description |
|----------|---------|-------------|
| `N_PRACTICE_PURE` | `8` | Practice trials per pure task before its block. |
| `N_PURE_TRIALS` | `32` | Experimental trials in each pure block. |
| `N_PRACTICE_MIXED` | `16` | Practice trials before the mixed blocks. |
| `N_MIXED_TRIALS` | `48` | Trials per mixed experimental block. |
| `N_MIXED_BLOCKS` | `4` | Number of mixed blocks (break shown between each). |
| `FIXATION_DUR` | `0.500` | Fixation cross duration (seconds). |
| `CTI_DUR` | `0.200` | Cue-to-target interval (seconds). Shorter CTI → larger switch cost. |
| `TARGET_TIMEOUT` | `2.000` | Max response window (seconds). |
| `FEEDBACK_DUR` | `0.500` | Duration of the post-response fixation cross (seconds). |
| `ITI_DUR` | `0.500` | Blank inter-trial interval (seconds). |
| `SKIP_PRACTICE` | `False` | Set `True` to skip all practice blocks during testing. |
| `FULLSCREEN` | `True` | Set `False` for windowed mode. |
| `LSL_STREAM_NAME` | `"TaskSwitch_Markers"` | LSL outlet stream name. |

## EEG trigger codes

| Event | Code |
|-------|------|
| Block start — pure parity | 10 |
| Block start — pure magnitude | 11 |
| Block start — mixed | 12 |
| Fixation onset | 1 |
| Cue onset — parity | 21 |
| Cue onset — magnitude | 22 |
| Target onset — first trial (no classification) | 30 |
| Target onset — switch trial | 31 |
| Target onset — repeat trial | 32 |
| Response — correct | 41 |
| Response — incorrect | 42 |
| Response — timeout | 43 |
| Block end | 9 |

Fixation, cue, and target onset triggers are flip-locked (`win.callOnFlip`).

## CSV output

File written to `data/TaskSwitch_<participant_id>_ses<session>_<timestamp>.csv`.

| Column | Description |
|--------|-------------|
| `participant_id` | From startup dialog. |
| `session` | From startup dialog. |
| `block_type` | `pure_parity`, `pure_magnitude`, or `mixed`. |
| `block_num` | Block index within type (0 = practice, 1… = experimental). |
| `trial` | Trial number within block (1-indexed). |
| `task` | `parity` or `magnitude`. |
| `digit` | The digit shown (1–4 or 6–9). |
| `correct_response` | `left` or `right`. |
| `participant_response` | `left`, `right`, or empty (timeout). |
| `accuracy` | `1` = correct, `0` = incorrect or timeout. |
| `rt` | Response time in seconds from target onset. |
| `timed_out` | `1` if no response within `TARGET_TIMEOUT`. |
| `is_switch` | `1` = switch, `0` = repeat, empty for pure blocks and first mixed trial. |
| `trial_onset_time` | `core.getTime()` at target flip (experiment clock, seconds). |

## Key measures (post-hoc analysis)

- **Switch cost** = mean RT (switch trials) − mean RT (repeat trials) in mixed blocks
- **Mixing cost** = mean RT (mixed repeat trials) − mean RT (pure block trials)
- **Accuracy switch cost** = same contrast on accuracy
