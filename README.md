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

## More detail

- `doc/usage.md`, `doc/config.md` — MIST module reference (trial counts, timing, trigger codes)
- `doc/mist_flow.md`, `doc/mist_l5_flow.md`, `doc/task_switch.md` — per-phase flow diagrams
- `doc/hr_preprocessing.md` — heart-rate data pipeline (Zephyr BioHarness)
- `research/` — analysis of this project's own pilot dataset; not part of the runnable protocol (see `research/README.md`)
