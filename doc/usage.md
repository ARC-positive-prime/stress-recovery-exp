# MIST — Usage Guide

## Overview

The Montreal Imaging Stress Task (MIST) induces psychosocial stress through difficult mental arithmetic under time pressure combined with negative social comparison feedback. This script is the stress-induction module for an EEG experiment studying image exposure effects on stress recovery.

## Setup

### Prerequisites

- Python 3.10 or later
- [uv](https://docs.astral.sh/uv/) package manager

### Install dependencies

```bash
uv sync
```

This creates a virtual environment in `.venv/` and installs `psychopy` and `pylsl`.

> **Note:** `pylsl` is required only if your lab uses Lab Streaming Layer for EEG triggers. If it is not installed the script runs normally and logs trigger codes to the console instead.

### PsychoPy on Windows

PsychoPy requires a few system-level dependencies on Windows. If you see errors about missing DLLs or wx, install PsychoPy's standalone package first or run:

```bash
uv pip install psychopy --extra-index-url https://extras.psychopy.org/
```

## Running the task

```bash
uv run python mist.py
```

A dialog box will appear asking for **Participant ID** and **Session** number. Fill these in and click OK to start.

### Keyboard controls

| Key | Action |
|-----|--------|
| 0–9 | Enter a digit |
| Backspace | Delete last digit |
| Enter / Return | Submit answer |
| Space | Advance instruction screens |
| Escape | Quit immediately |

## Task phases

| Phase | Order | Duration (approx.) | Description |
|-------|-------|--------------------|-------------|
| Training | 1 | ~5 min | 15 trials (3 per level), no time limit. Establishes per-level baseline RT. |
| Rest | 2 | 60 s | Rest screen with countdown. Separates training from baseline block. |
| Control | 3 | ~5 min | 30 trials, no time limit, no performance bar. Pre-stress arithmetic baseline. |
| Experimental | 4 | ~5 min | 30 trials with countdown timer and performance bar. Stress induction. |

## Output

A CSV file is written to the `data/` directory automatically:

```
data/MIST_<participant_id>_ses<session>_<timestamp>.csv
```

See [config.md](config.md) for a description of all CSV columns.

## EEG triggers

Triggers are sent via Lab Streaming Layer (LSL) using the stream name defined in `LSL_STREAM_NAME` (default: `MIST_Markers`). Connect any LSL-compatible EEG acquisition software (e.g. BrainVision Recorder, OpenBCI GUI, LabRecorder) to receive markers in real time.

Trigger codes are documented in [config.md](config.md#eeg-trigger-codes).
