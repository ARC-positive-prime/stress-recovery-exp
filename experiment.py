"""
Full experiment orchestrator.

Flow (a 3 s fixation cross is shown between every phase):
  Blank 2 min → + → VAS → + → MIST L5 → VAS → + → Task-Switch → + → Image Viewing
    → + → Blank 5 min → VAS → + → Task-Switch

  Phase 1 — Blank baseline    (2 min)       : resting EEG before stress
  VAS      — Stress rating    (self-paced)  : pre-stress baseline
  Phase 2 — MIST L5           (~5 min)      : stress induction
  VAS      — Stress rating    (self-paced)  : post-stress
  Phase 3 — Task-Switch       (~3 min)      : post-stress cognitive assessment
  Phase 4 — Image Viewing     (5 min)       : emotional image intervention
  Phase 5 — Blank screen      (5 min)       : recovery period
  VAS      — Stress rating    (self-paced)  : post-recovery
  Phase 6 — Task-Switch       (~3 min)      : recovery cognitive assessment

  Total: ~23 min + 5 x 3 s fixation crosses (~15 s) + VAS x 3 (self-paced)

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

from config import DATA_DIR, FULLSCREEN, SCREEN_SIZE
import conditions
from lsl import TriggerSender
from task_switch import run_task as run_switch, LSL_STREAM_NAME as SWITCH_LSL_STREAM_NAME
from mist_l5    import run_task as run_mist, LSL_STREAM_NAME as MIST_LSL_STREAM_NAME
from image_viewing import run_task as run_images, LSL_STREAM_NAME as IMAGE_LSL_STREAM_NAME
from baseline_arithmetic import load_level, load_time_limit
from vas import run_task as run_vas, VASDataWriter, LSL_STREAM_NAME as VAS_LSL_STREAM_NAME

# ── Config ────────────────────────────────────────────────────────────────────

# Image condition is no longer a constant here — it's assigned per participant
# by conditions.py (randomised once, persisted, one condition per session).
BLANK_DURATION   = 5 * 60     # seconds of blank screen after image viewing
BASELINE_DURATION = 2 * 60   # seconds of blank screen at the start (baseline)
RUN_PRACTICE_TRIALS = False   # set False to skip practice trials for MIST and both Task-Switch blocks
FIXATION_DURATION = 3.0      # seconds of fixation cross shown between phases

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

    info = {"Participant ID": ""}
    dlg  = gui.DlgFromDict(info, title="Experiment", order=["Participant ID"])
    if not dlg.OK:
        core.quit()

    participant_id = str(info["Participant ID"]).strip() or "unknown"

    # Condition + session are derived, not hand-typed: the 4-condition order
    # is randomised once per participant and persisted (see conditions.py),
    # and the session number is simply "how many of the 4 they've completed
    # so far, plus one" — no more off-line bookkeeping of who ran what order.
    image_condition = conditions.next_pending(participant_id)
    if image_condition is None:
        logging.info("Participant %s has already completed all 4 conditions.", participant_id)
        print(f"Participant {participant_id} has already completed all 4 conditions. Nothing to run.")
        core.quit()
        return
    session = str(conditions.next_session_number(participant_id))
    order = conditions.assign_order(participant_id)

    try:
        import config as _config
        import image_viewing as _iv
        min_images = int(_iv.VIEWING_PHASE_DURATION / _iv.IMAGE_DURATION)
        _config.validate_image_set(image_condition, min_images=min_images)
    except Exception:
        logging.exception(
            "Image set '%s' failed validation — fix config.json before running.",
            image_condition,
        )
        core.quit()
        return

    try:
        mist_level = load_level(participant_id)
    except FileNotFoundError:
        logging.error(
            "No baseline level found for participant %s — run baseline_arithmetic.py first.",
            participant_id,
        )
        core.quit()
        return
    mist_time_limit = load_time_limit(participant_id)
    logging.info(
        "Using baseline-derived MIST level %d, time limit %.2fs for participant %s",
        mist_level, mist_time_limit, participant_id,
    )

    # Persist phase-level logging to disk — the console output alone is not
    # saved anywhere, so without this, phase start/end times are lost once
    # the terminal closes.
    os.makedirs(DATA_DIR, exist_ok=True)
    ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    log_path = os.path.join(DATA_DIR, f"Experiment_{participant_id}_ses{session}_{image_condition}_{ts}.log")
    file_handler = logging.FileHandler(log_path, encoding="utf-8")
    file_handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s: %(message)s"))
    logging.getLogger().addHandler(file_handler)
    logging.info("Log file: %s", log_path)
    logging.info(
        "Participant %s: session %s of %d, condition '%s' (full order: %s)",
        participant_id, session, len(order), image_condition, order,
    )

    win = visual.Window(
        size=SCREEN_SIZE, fullscr=FULLSCREEN, color="grey",
        units="norm", monitor="testMonitor", screen=0,
    )
    win.mouseVisible = False
    kb = keyboard.Keyboard()

    stim = visual.TextStim(
        win,
        # Deliberately does NOT show the image condition on screen — the
        # experimenter running the session should stay blind to it. The
        # condition, session and MIST level are still written to the log file.
        text=(
            f"Participant {participant_id} — session {session} of {len(order)}\n\n"
            "Press SPACE to begin, or ESCAPE to abort."
        ),
        height=0.07, color="white", wrapWidth=1.6, alignText="center", units="norm",
    )
    stim.draw()
    win.flip()
    keys = event.waitKeys(keyList=["space", "escape"])
    if "escape" in keys:
        win.close()
        core.quit()
        return

    # Create all three marker outlets up front, before any phase runs, so a
    # recorder (e.g. LabRecorder) started once at the very beginning of the
    # session sees MIST_Markers/TaskSwitch_Markers/ImageTask_Markers already
    # present and captures all of them into one recording — instead of each
    # outlet only existing transiently while its own phase is executing.
    mist_sender   = TriggerSender(MIST_LSL_STREAM_NAME)
    switch_sender = TriggerSender(SWITCH_LSL_STREAM_NAME)
    image_sender  = TriggerSender(IMAGE_LSL_STREAM_NAME)
    vas_sender    = TriggerSender(VAS_LSL_STREAM_NAME)
    vas_writer    = VASDataWriter(participant_id, session)
    image_source_file: str | None = None

    try:
        # 1. Blank baseline
        logging.info("Phase 1: Blank baseline (%d s)", BASELINE_DURATION)
        _blank_screen(win, BASELINE_DURATION)

        _fixation(win)

        # VAS — pre-MIST stress rating
        logging.info("VAS: pre-MIST stress rating")
        run_vas(win, kb, participant_id, session, "pre_mist", vas_writer, sender=vas_sender)

        _fixation(win)

        # 2. MIST L5 (stress induction)
        logging.info("Phase 2: MIST L5 (level %d)", mist_level)
        run_mist(win, kb, participant_id, session, level=mist_level, time_limit=mist_time_limit, skip_practice=not RUN_PRACTICE_TRIALS, sender=mist_sender)

        # VAS — post-MIST stress rating
        logging.info("VAS: post-MIST stress rating")
        run_vas(win, kb, participant_id, session, "post_mist", vas_writer, sender=vas_sender)

        _fixation(win)

        # 3. Task-switching (post-stress)
        logging.info("Phase 3: Task-Switch (post-stress)")
        run_switch(win, kb, participant_id, session, skip_practice=not RUN_PRACTICE_TRIALS, sender=switch_sender)

        _fixation(win)

        # 4. Image viewing + 8-min rest (intervention)
        logging.info("Phase 4: Image Viewing (%s)", image_condition)
        image_source_file = run_images(win, participant_id, session, image_condition, sender=image_sender)

        _fixation(win)

        # 5. Blank screen (further recovery)
        logging.info("Phase 5: Blank screen (%d s)", BLANK_DURATION)
        _blank_screen(win, BLANK_DURATION)

        # VAS — post-recovery stress rating
        logging.info("VAS: post-recovery stress rating")
        run_vas(win, kb, participant_id, session, "post_recovery", vas_writer, sender=vas_sender)

        _fixation(win)

        # 6. Task-switching (recovery assessment)
        logging.info("Phase 6: Task-Switch (recovery)")
        run_switch(win, kb, participant_id, session, skip_practice=not RUN_PRACTICE_TRIALS, sender=switch_sender)

        _show_text(win, "The experiment is complete.\n\nThank you!\n\nPlease wait for the experimenter.")

        # Only a run that reaches this point counts as complete — an aborted
        # run (crash, escape) leaves the condition pending so it's offered
        # again next time this participant is run.
        conditions.record_completion(participant_id, session, image_condition, image_source_file or "")

    except Exception:
        logging.exception("Unhandled error — experiment aborted")
    finally:
        vas_writer.close()
        win.close()
        core.quit()


if __name__ == "__main__":
    main()
