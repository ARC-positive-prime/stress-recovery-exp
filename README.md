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
- The image stimulus bundle (not included in this repo). Download it here: **_&lt;download link — request from the study authors&gt;_**. It unpacks to a single folder containing four subfolders — `positive/`, `negative/`, `neutral/`, `sham/` — each a flat folder of image files. This is pre-assembled from EmoSet-118K, GAPED and OASIS (with phase-scrambled sham images derived from them); you do **not** need to download those source datasets yourself.

## Setup

1. **Install dependencies:**
   ```bash
   uv sync
   ```

2. **Get the images:** download the stimulus bundle (see Prerequisites) and
   unpack it anywhere on disk. You should end up with a folder like:
   ```
   mist_images/
   ├── positive/   (image files)
   ├── negative/   (image files)
   ├── neutral/    (image files)
   └── sham/       (image files)
   ```

3. **Configure:** copy `config.example.json` to `config.json` and edit it:
   ```bash
   cp config.example.json config.json
   ```
   - `image_root` — the folder from step 2 that contains `positive/`,
     `negative/`, `neutral/` and `sham/`. Each condition is read from
     `image_root/<condition>/`.
   - `display.screen_size` / `display.fullscreen` — match your monitor
   - `hardware.require_lsl` — `true` (default) fails fast if no LSL
     recorder/pylsl is available; set `false` for local development without one

   `experiment.py` validates `image_root` and each condition folder at
   startup and reports exactly what's missing before any window opens.

   To point one condition at a different folder, add an override, e.g.
   `"image_sets": { "sham": { "base_dir": "/some/other/path" } }`.

## Running a participant

**One run of `experiment.py` = one session = one condition.** It does *not*
loop through all four conditions in a single run — you launch it once per
session (typically on four separate days). What's automatic is the
bookkeeping: you never pick or track the condition yourself.

Each participant needs a one-time baseline, then `experiment.py` run four
times:

```bash
uv run python baseline_arithmetic.py   # once per participant — sets MIST difficulty
uv run python experiment.py            # session 1 — auto-runs condition #1
uv run python experiment.py            # session 2 — auto-runs condition #2
uv run python experiment.py            # session 3 — auto-runs condition #3
uv run python experiment.py            # session 4 — auto-runs condition #4
uv run python experiment.py            # 5th time: prints "all 4 done", exits
```

Every command above is identical. Each time it launches it asks for **only
the Participant ID** (a PsychoPy dialog — type the same ID every time, e.g.
`P001`, and click OK), then shows a confirmation screen with the participant
and session number — press **SPACE** to start or **ESCAPE** to abort.

### Worked example — participant `P001`

| Step | Command | Dialog: Participant ID | What runs |
|------|---------|------------------------|-----------|
| Baseline | `uv run python baseline_arithmetic.py` | `P001` | Arithmetic staircase → writes `data/baseline_level_P001.json` |
| Session 1 | `uv run python experiment.py` | `P001` | Order randomised & saved; runs condition #1 |
| Session 2 | `uv run python experiment.py` | `P001` | Runs condition #2 |
| Session 3 | `uv run python experiment.py` | `P001` | Runs condition #3 |
| Session 4 | `uv run python experiment.py` | `P001` | Runs condition #4 — participant complete |

On the **first** session, the condition order (positive / negative /
neutral / sham) is randomised and saved to
`data/metadata/condition_assignments.json`. Each later run reads that file,
picks the next condition not yet marked complete, and uses the next session
number — no hand-editing source or tracking order yourself. The condition
is **not shown on screen** (the experimenter stays blind); it's recorded in
the session log and the metadata file. A session that's aborted (crash or
Escape) leaves its condition pending, so the next run retries the same one.
Once all four are done, running it again just reports that and exits.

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
