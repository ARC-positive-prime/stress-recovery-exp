"""
Full experiment orchestrator.

Flow (a 3 s fixation cross is shown between every phase):
  Blank 2 min → + → MIST L5 → + → Task-Switch → + → Image Viewing → + → Blank 5 min → + → Task-Switch

  Phase 1 — Blank baseline    (2 min)       : resting EEG before stress
  Phase 2 — MIST L5           (~5 min)      : stress induction
  Phase 3 — Task-Switch       (~3 min)      : post-stress cognitive assessment
  Phase 4 — Image Viewing     (5 min)       : emotional image intervention
  Phase 5 — Blank screen      (5 min)       : recovery period
  Phase 6 — Task-Switch       (~3 min)      : recovery cognitive assessment

  Total: ~23 min + 5 x 3 s fixation crosses (~15 s)

All module configs (trial counts, durations, skip flags) are controlled in their
respective files (task_switch.py, mist_l5.py, image_viewing.py).
Only the image valence is set here.
"""

from __future__ import annotations

import datetime
import logging
import os

from psychopy import core, event, gui, visual
from psychopy.hardware import keyboard

from task_switch import run_task as run_switch, SCREEN_SIZE, FULLSCREEN
from mist_l5    import run_task as run_mist
from image_viewing import run_task as run_images

# ── Config ────────────────────────────────────────────────────────────────────

IMAGE_SET      = "sham"       # "positive" | "negative" | "neutral" | "sham"
BLANK_DURATION   = 5 * 60     # seconds of blank screen after image viewing
BASELINE_DURATION = 2 * 60   # seconds of blank screen at the start (baseline)
RUN_PRACTICE_TRIALS = True   # set False to skip practice trials for MIST and both Task-Switch blocks
FIXATION_DURATION = 3.0      # seconds of fixation cross shown between phases

DATA_DIR = "data"

# ── Helpers ───────────────────────────────────────────────────────────────────

def _show_text(win: visual.Window, text: str) -> None:
    stim = visual.TextStim(
        win, text=text, height=0.07, color="white",
        wrapWidth=1.6, alignText="center", units="norm",
    )
    stim.draw()
    win.flip()
    event.waitKeys(keyList=["space", "escape"])


def _blank_screen(win: visual.Window, duration: float) -> None:
    clock = core.Clock()
    while clock.getTime() < duration:
        win.flip()
        if event.getKeys(["escape"]):
            win.close()
            core.quit()


def _fixation(win: visual.Window, duration: float = FIXATION_DURATION) -> None:
    stim = visual.TextStim(
        win, text="+", height=0.12, color="white", bold=True, units="norm",
    )
    clock = core.Clock()
    while clock.getTime() < duration:
        stim.draw()
        win.flip()
        if event.getKeys(["escape"]):
            win.close()
            core.quit()


# ── Entry point ───────────────────────────────────────────────────────────────

def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s: %(message)s")

    info = {"Participant ID": "", "Session": "1"}
    dlg  = gui.DlgFromDict(info, title="Experiment", order=["Participant ID", "Session"])
    if not dlg.OK:
        core.quit()

    participant_id = str(info["Participant ID"]).strip() or "unknown"
    session        = str(info["Session"]).strip()

    # Persist phase-level logging to disk — the console output alone is not
    # saved anywhere, so without this, phase start/end times are lost once
    # the terminal closes.
    os.makedirs(DATA_DIR, exist_ok=True)
    ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    log_path = os.path.join(DATA_DIR, f"Experiment_{participant_id}_ses{session}_{ts}.log")
    file_handler = logging.FileHandler(log_path, encoding="utf-8")
    file_handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s: %(message)s"))
    logging.getLogger().addHandler(file_handler)
    logging.info("Log file: %s", log_path)

    win = visual.Window(
        size=SCREEN_SIZE, fullscr=FULLSCREEN, color="grey",
        units="norm", monitor="testMonitor", screen=0,
    )
    win.mouseVisible = False
    kb = keyboard.Keyboard()

    try:
        # 1. Blank baseline
        logging.info("Phase 1: Blank baseline (%d s)", BASELINE_DURATION)
        _blank_screen(win, BASELINE_DURATION)

        _fixation(win)

        # 2. MIST L5 (stress induction)
        logging.info("Phase 2: MIST L5")
        run_mist(win, kb, participant_id, session, skip_practice=not RUN_PRACTICE_TRIALS)

        _fixation(win)

        # 3. Task-switching (post-stress)
        logging.info("Phase 3: Task-Switch (post-stress)")
        run_switch(win, kb, participant_id, session, skip_practice=not RUN_PRACTICE_TRIALS)

        _fixation(win)

        # 4. Image viewing + 8-min rest (intervention)
        logging.info("Phase 4: Image Viewing (%s)", IMAGE_SET)
        run_images(win, participant_id, session, IMAGE_SET)

        _fixation(win)

        # 5. Blank screen (further recovery)
        logging.info("Phase 5: Blank screen (%d s)", BLANK_DURATION)
        _blank_screen(win, BLANK_DURATION)

        _fixation(win)

        # 6. Task-switching (recovery assessment)
        logging.info("Phase 6: Task-Switch (recovery)")
        run_switch(win, kb, participant_id, session, skip_practice=not RUN_PRACTICE_TRIALS)

        _show_text(win, "The experiment is complete.\n\nThank you!\n\nPlease wait for the experimenter.")

    except Exception:
        logging.exception("Unhandled error — experiment aborted")
    finally:
        win.close()
        core.quit()


if __name__ == "__main__":
    main()
