# MIST-stress

An EEG stress-recovery experiment: the Montreal Imaging Stress Task (MIST)
induces psychosocial stress via timed arithmetic, followed by an emotional
image-viewing intervention (positive / negative / neutral / sham) and a
recovery period, with task-switch performance and VAS stress ratings
measured throughout. Each participant runs the full protocol once per
condition, across 4 sessions.

## Prerequisites

- Python 3.10
- [uv](https://docs.astral.sh/uv/) package manager
- PsychoPy (installed via `uv sync`; see `doc/usage.md` for Windows-specific notes)
- An LSL-compatible EEG recorder (e.g. LabRecorder) if you want markers captured — required by default, see Configure below
- Three image datasets, obtained separately (not included in this repo — see licensing for each): [EmoSet-118K](https://vcc.tech/EmoSet) (positive/negative), [GAPED](https://www.unige.ch/cisa/gaped/), and [OASIS](https://db.tt/w3G1t3TR) (neutral)

## Setup

1. **Install dependencies:**
   ```bash
   uv sync
   ```

2. **Configure:** copy `config.example.json` to `config.json` and fill in
   the paths to your image datasets:
   ```bash
   cp config.example.json config.json
   ```
   Edit `config.json`:
   - `image_sets.positive.base_dir` / `image_sets.negative.base_dir` — EmoSet-118K category folders
   - `image_sets.neutral.categories.gaped` / `.oasis` — see `doc/neutral_image_supplementation.md`
   - `image_sets.sham.base_dir` — generate with `python generate_sham_images.py` after the above are set up (defaults to `stimuli/sham_images/`)
   - `display.screen_size` / `display.fullscreen` — match your monitor
   - `hardware.require_lsl` — `true` (default) fails fast if no LSL recorder/pylsl is available; set `false` for local development without one

   `experiment.py` validates these paths at startup and reports exactly what's
   missing before any window opens.

## Running a participant

Each participant needs a one-time baseline, then 4 experiment sessions (one
per condition):

```bash
uv run python baseline_arithmetic.py   # once per participant — sets MIST difficulty
uv run python experiment.py            # run 4 times, once per session
```

`experiment.py` only asks for the **Participant ID**. On a participant's
first run, a condition order (positive / negative / neutral / sham) is
randomised and saved to `data/metadata/condition_assignments.json`; each
subsequent run automatically picks the next un-completed condition and
session number — no hand-editing source or tracking order yourself. A
confirmation screen shows the session number, condition, and MIST level
before the session begins. Once all 4 conditions are done, running it again
reports that and exits. A session that's aborted (crash or Escape) leaves
its condition pending for next time.

## Protocol walkthrough

One session runs the phases below in order, with a 3 s fixation cross
between each. Screenshots are representative frames rendered by
`doc/capture_phase_screens.py` (regenerate them with
`uv run python doc/capture_phase_screens.py`).

### Start screen

`experiment.py` asks only for the Participant ID, then shows a confirmation
screen with the participant and session number. The image condition is
**deliberately not shown** — the experimenter stays blind to it; it is
recorded only in the session log and `condition_assignments.json`.

![Start screen](doc/screenshots/01_start_confirmation.png)

### Fixation

A centred `+` shown for 3 s between every phase, to standardise gaze and
give a clean pre-phase EEG baseline.

![Fixation cross](doc/screenshots/02_fixation.png)

### Phase 1 — Blank baseline (2 min)

A blank grey screen. Resting EEG before any stress, used as the
within-session reference for later change scores.

![Blank screen](doc/screenshots/03_blank.png)

### VAS — Stress rating (self-paced, x3)

Three click-anywhere slider questions (stressed / tense / calm; calm is
reverse-scored), shown back to back. Administered three times: before MIST,
immediately after MIST, and after the recovery period.

![VAS stress rating](doc/screenshots/04_vas.png)

### Phase 2 — MIST L5 (~5 min)

Montreal Imaging Stress Task at maximum difficulty: 4-operand timed
arithmetic, with a countdown timer and a tri-colour performance bar rigged
so the participant sits mostly in the red zone. Background white noise
plays throughout as an additional stressor. This is the stress-induction
phase; MIST level and per-trial time limit come from the participant's
baseline run.

**Responding:** the participant presses a number key (0–9) to select that
digit, which highlights on the on-screen dial. The answer is always a
single digit. Pressing a different number key replaces the selection;
Backspace clears it. Pressing **Enter** submits the highlighted digit —
the response can be changed freely until then. If the countdown reaches
zero first, the trial auto-submits as a timeout (counted as incorrect).

![MIST L5 trial](doc/screenshots/05_mist.png)

### Phase 3 — Task-Switch (~3 min, post-stress)

Cued parity/magnitude judgements on a digit, alternating between rules to
measure switch cost. Run once here (post-stress) and again in Phase 6
(recovery) for a within-session comparison.

![Task-switch trial](doc/screenshots/06_taskswitch.png)

### Phase 4 — Image Viewing (5 min)

The intervention. After a short instruction screen, emotional images from
the assigned condition (positive / negative / neutral / sham) are shown
full-screen for 2.5 s each in a fixed, participant-ordered sequence. The
frame below uses a phase-scrambled ("sham") image.

![Image-viewing instructions](doc/screenshots/07a_image_viewing_instructions.png)

![Image-viewing stimulus](doc/screenshots/07b_image_viewing_stimulus.png)

### Phase 5 — Blank screen (5 min)

A second blank grey screen — the recovery period, during which stress
markers are expected to return toward baseline (identical to Phase 1).

### Phase 6 — Task-Switch (~3 min, recovery)

The Phase 3 task-switch block repeated, to measure cognitive recovery.

### Completion

![Completion screen](doc/screenshots/08_completion.png)

Only a run that reaches this screen is recorded as complete; an aborted run
leaves its condition pending for next time.

## Output

Per-session CSVs and a phase-timeline log land in `data/`:

```
data/Experiment_<pid>_ses<n>_<condition>_<timestamp>.log
data/MIST_<pid>_ses<n>_<timestamp>.csv
data/TaskSwitch_<pid>_ses<n>_<timestamp>.csv
data/ImageViewing_<pid>_ses<n>_<condition>_<timestamp>.csv
data/VAS_<pid>_ses<n>_<timestamp>.csv
data/baseline_level_<pid>.json
data/metadata/condition_assignments.json
data/metadata/participant_conditions.json
```

## Event markers (LSL triggers)

Each task module opens its own named LSL outlet (see `lsl.py`) and pushes an
integer code per event; all four outlets are created up front in
`experiment.py` so one recording (e.g. LabRecorder) captures every stream
for the whole session, timestamped on the same clock as the EEG.

### `MIST_Markers` / `Baseline_Markers`
(MIST task and the pre-experiment baseline arithmetic staircase share the
same trigger logic — `baseline_arithmetic.py` reuses `mist.py`'s `TRIGGERS`.)

| Code | Event |
|---|---|
| `10` | Training block start |
| `20` | Experimental block start |
| `30` | Rest block start |
| `40` | Control block start |
| `1`  | Trial onset (flip-locked) |
| `2`  | Participant response |
| `3`  | Feedback onset (flip-locked) |
| `9`  | Block end |

### `TaskSwitch_Markers`

| Code | Event |
|---|---|
| `10` | Pure-parity block start |
| `11` | Pure-magnitude block start |
| `12` | Mixed block start |
| `1`  | Fixation onset |
| `21` | Cue: parity |
| `22` | Cue: magnitude |
| `30` | Target onset — first trial of a run (no switch/repeat classification) |
| `31` | Target onset — switch trial |
| `32` | Target onset — repeat trial |
| `41` | Response: correct |
| `42` | Response: incorrect |
| `43` | Response: timeout |
| `9`  | Block end |

### `ImageTask_Markers`

| Code | Event |
|---|---|
| `50` | Viewing phase start |
| `51` | Image onset |
| `52` | Image offset |
| `99` | Task end |

### `VAS_Markers`

| Code | Event |
|---|---|
| `60` | VAS question onset |
| `61` | VAS response (click) |

## More detail

- `doc/usage.md`, `doc/config.md` — MIST module reference (trial counts, timing)
- `doc/mist_flow.md`, `doc/mist_l5_flow.md`, `doc/task_switch.md` — per-phase flow diagrams
- `doc/hr_preprocessing.md` — heart-rate data pipeline (Zephyr BioHarness)
- `research/` — analysis of this project's own pilot dataset; not part of the runnable protocol (see `research/README.md`)
