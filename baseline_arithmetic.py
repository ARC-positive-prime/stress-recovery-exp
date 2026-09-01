"""
Baseline arithmetic staircase — run once per participant, before their 4
experiment.py sessions, to select a MIST difficulty level (1-5) suited to
that participant's arithmetic ability.

Run standalone: `python baseline_arithmetic.py`. Writes the selected level
to data/baseline_level_{participant_id}.json, which experiment.py reads back
on every subsequent launch for that participant.

Imports shared infrastructure from mist.py; only the staircase driver and
persistence helpers are new.
"""

from __future__ import annotations

import csv
import datetime
import json
import logging

import os
import statistics
from typing import Optional

from psychopy import core, gui, visual
from psychopy.hardware import keyboard

from mist import (
    generate_problem,
    TriggerSender, DataWriter,
    DialWidget,
    collect_response, show_feedback, show_blank, show_instructions,
    TRIGGERS,
    FEEDBACK_DURATION, ITI_BASE,
    DATA_DIR, FULLSCREEN, SCREEN_SIZE,
    INSTRUCT_END,
)

# ── Config ────────────────────────────────────────────────────────────────────

START_LEVEL = 3   # 1-5, start in the middle
MIN_LEVEL   = 1
MAX_LEVEL   = 5

N_TRIALS   = 20
TIME_LIMIT = 5.0   # seconds — matches mist_l5.EXP_TIME_LIMIT so baseline reflects the
                   # actual time pressure participants will face during MIST
UP_STREAK  = 2     # 2 correct in a row -> level up; 1 miss/timeout -> level down

CEILING_CONFIRM = 3   # consecutive correct at MAX_LEVEL -> stop early, ceiling confirmed

# Individualized MIST starting time limit, derived from baseline RTs at the
# participant's resolved level: mean RT at that level plus a buffer, clamped
# so it's never below a sane floor or above the baseline's own cap.
MIN_INITIAL_TIME_LIMIT   = 3.0
INITIAL_TIME_LIMIT_BUFFER = 1.15

LSL_STREAM_NAME = "Baseline_Markers"
LEVEL_FILE_DIR  = DATA_DIR

INSTRUCT_BASELINE = (
    "BASELINE ARITHMETIC TEST\n\n"
    "You will solve a series of arithmetic problems of increasing or "
    "decreasing difficulty, depending on your performance.\n\n"
    "Select your answer on the dial and press ENTER before time runs out.\n\n"
    "Press SPACE to begin."
)

# ── Persistence ───────────────────────────────────────────────────────────────

def _level_file_path(participant_id: str) -> str:
    return os.path.join(LEVEL_FILE_DIR, f"baseline_level_{participant_id}.json")


def save_baseline_result(participant_id: str, level: int, initial_time_limit: float) -> None:
    os.makedirs(LEVEL_FILE_DIR, exist_ok=True)
    payload = {
        "participant_id": participant_id,
        "level": level,
        "initial_time_limit": round(initial_time_limit, 3),
        "timestamp": datetime.datetime.now().isoformat(timespec="seconds"),
    }
    with open(_level_file_path(participant_id), "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2)
    logging.info(
        "Saved baseline result for participant %s: level=%d, initial_time_limit=%.2fs",
        participant_id, level, initial_time_limit,
    )


def load_level(participant_id: str) -> int:
    path = _level_file_path(participant_id)
    if not os.path.exists(path):
        raise FileNotFoundError(
            f"No baseline level found for participant '{participant_id}' at {path}. "
            "Run baseline_arithmetic.py for this participant first."
        )
    with open(path, encoding="utf-8") as f:
        payload = json.load(f)
    return int(payload["level"])


def load_time_limit(participant_id: str, default: float = TIME_LIMIT) -> float:
    """Return the individualized MIST starting time limit saved by a baseline run.

    Falls back to `default` if the participant has no saved baseline (should not
    happen in normal flow, since load_level is always called first and would
    already have raised) or if the file predates this field.
    """
    path = _level_file_path(participant_id)
    if not os.path.exists(path):
        return default
    with open(path, encoding="utf-8") as f:
        payload = json.load(f)
    return float(payload.get("initial_time_limit", default))


# ── Data writer (Baseline_*.csv instead of MIST_*.csv) ──────────────────────

class BaselineDataWriter(DataWriter):
    def __init__(self, participant_id: str, session: str):
        os.makedirs(DATA_DIR, exist_ok=True)
        ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        fname = os.path.join(DATA_DIR, f"Baseline_{participant_id}_ses{session}_{ts}.csv")
        # Bypass DataWriter.__init__ (hardcodes "MIST_..." filename) and set up
        # the same CSV machinery directly against our own file.
        self._file = open(fname, "w", newline="", encoding="utf-8")
        self._writer = csv.DictWriter(self._file, fieldnames=self.FIELDS)
        self._writer.writeheader()
        self._pid = participant_id
        self._ses = session


# ── Staircase ─────────────────────────────────────────────────────────────────

def _run_staircase(
    win: visual.Window,
    sender: TriggerSender,
    writer: BaselineDataWriter,
    problem_bg: visual.Rect,
    problem_stim: visual.TextStim,
    dial: DialWidget,
    timer_bg: visual.Rect,
    timer_stim: visual.TextStim,
    feedback_bg: visual.Rect,
    feedback_stim: visual.TextStim,
    kb: keyboard.Keyboard,
) -> tuple[int, float]:
    """Run the adaptive staircase. Returns (resolved difficulty level 1-5,
    individualized MIST starting time limit in seconds)."""
    level = START_LEVEL
    correct_streak = 0
    ceiling_streak = 0
    level_history: list[int] = []
    rt_history: list[float] = []
    answered_history: list[bool] = []

    sender.send(TRIGGERS["block_start_training"])

    for trial_num in range(N_TRIALS):
        problem = generate_problem(level)
        problem_stim.text = problem.expr_display + " = ?"

        show_blank(win, ITI_BASE)
        trial_start = datetime.datetime.now().isoformat(timespec="milliseconds")
        countdown = core.CountdownTimer(TIME_LIMIT)

        win.callOnFlip(sender._send_raw, TRIGGERS["trial_onset"])
        answer_str, rt, timed_out = collect_response(
            win, problem_bg, problem_stim, dial,
            timer_bg=timer_bg, timer_stim=timer_stim,
            perf_bar=None, countdown=countdown, time_limit=TIME_LIMIT,
            kb=kb,
        )

        trial_end = datetime.datetime.now().isoformat(timespec="milliseconds")
        sender.send(TRIGGERS["response"])
        correct  = (not timed_out) and bool(answer_str) and int(answer_str) == problem.answer
        answered = int(not timed_out and bool(answer_str))

        win.callOnFlip(sender._send_raw, TRIGGERS["feedback_onset"])
        show_feedback(win, correct, timed_out, feedback_bg, feedback_stim, FEEDBACK_DURATION)

        writer.write_trial(
            block="baseline",
            trial=trial_num + 1,
            level=level,
            problem=problem.expr_display,
            correct_answer=problem.answer,
            participant_answer=answer_str,
            accuracy=int(correct),
            answered=answered,
            rt=round(rt if not timed_out else TIME_LIMIT, 4),
            time_limit=TIME_LIMIT,
            trial_start_time=trial_start,
            trial_end_time=trial_end,
        )

        level_history.append(level)
        rt_history.append(rt if not timed_out else TIME_LIMIT)
        answered_history.append(bool(answered))

        if correct:
            correct_streak += 1
            if level == MAX_LEVEL:
                ceiling_streak += 1
            if correct_streak >= UP_STREAK:
                level = min(MAX_LEVEL, level + 1)
                correct_streak = 0
        else:
            level = max(MIN_LEVEL, level - 1)
            correct_streak = 0
            ceiling_streak = 0

        if ceiling_streak >= CEILING_CONFIRM:
            logging.info(
                "Baseline: ceiling (level %d) confirmed after %d consecutive correct "
                "— stopping early at trial %d/%d",
                MAX_LEVEL, CEILING_CONFIRM, trial_num + 1, N_TRIALS,
            )
            break

    sender.send(TRIGGERS["block_end"])

    tail = level_history[-5:] if len(level_history) >= 5 else level_history
    final_level = statistics.mode(tail)
    final_level = max(MIN_LEVEL, min(MAX_LEVEL, final_level))

    final_rts = [
        rt for lvl, rt, answered in zip(level_history, rt_history, answered_history)
        if lvl == final_level and answered
    ]
    if final_rts:
        initial_time_limit = max(
            MIN_INITIAL_TIME_LIMIT,
            min(TIME_LIMIT, statistics.mean(final_rts) * INITIAL_TIME_LIMIT_BUFFER),
        )
    else:
        initial_time_limit = TIME_LIMIT

    return final_level, initial_time_limit


# ── Entry point ───────────────────────────────────────────────────────────────

def _make_stimuli(win: visual.Window) -> dict:
    problem_bg = visual.Rect(
        win, width=0.72, height=0.18, pos=[-0.10, 0.36],
        fillColor="white", lineColor=None, units="norm",
    )
    problem_stim = visual.TextStim(
        win, text="", pos=[-0.10, 0.36], height=0.10,
        color="black", bold=True, units="norm",
    )
    dial = DialWidget(win)
    timer_bg = visual.Rect(
        win, width=0.22, height=0.09, pos=[-0.10, 0.08],
        fillColor="black", lineColor=None, units="norm",
    )
    timer_stim = visual.TextStim(
        win, text="", pos=[-0.10, 0.08], height=0.065,
        color="yellow", bold=True, units="norm",
    )
    feedback_bg = visual.Rect(
        win, width=0.44, height=0.18, pos=[-0.42, -0.28],
        fillColor="white", lineColor=None, units="norm",
    )
    feedback_stim = visual.TextStim(
        win, text="", pos=[-0.42, -0.28], height=0.10,
        color="green", bold=True, units="norm",
    )
    instruct_stim = visual.TextStim(
        win, text="", pos=[0, 0], height=0.06, color="white",
        wrapWidth=1.7, units="norm",
    )
    return dict(
        problem_bg=problem_bg, problem_stim=problem_stim, dial=dial,
        timer_bg=timer_bg, timer_stim=timer_stim,
        feedback_bg=feedback_bg, feedback_stim=feedback_stim,
        instruct_stim=instruct_stim,
    )


def run_task(
    win: visual.Window,
    kb: keyboard.Keyboard,
    participant_id: str,
    session: str,
    sender: Optional[TriggerSender] = None,
) -> int:
    """Run the baseline arithmetic staircase, persist the result, and return
    the selected MIST difficulty level (1-5). Does not close the window."""
    if sender is None:
        sender = TriggerSender(LSL_STREAM_NAME)
    writer = BaselineDataWriter(participant_id, session)
    s = _make_stimuli(win)
    try:
        show_instructions(win, INSTRUCT_BASELINE, s["instruct_stim"])
        level, initial_time_limit = _run_staircase(
            win, sender, writer,
            s["problem_bg"], s["problem_stim"], s["dial"],
            s["timer_bg"], s["timer_stim"],
            s["feedback_bg"], s["feedback_stim"], kb,
        )
        show_instructions(win, INSTRUCT_END, s["instruct_stim"])
    finally:
        writer.close()
    save_baseline_result(participant_id, level, initial_time_limit)
    return level


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")

    info = {"Participant ID": "", "Session": "1"}
    dlg  = gui.DlgFromDict(info, title="Baseline Arithmetic Test", order=["Participant ID", "Session"])
    if not dlg.OK:
        core.quit()

    participant_id = str(info["Participant ID"]).strip() or "test"
    session        = str(info["Session"]).strip()

    win = visual.Window(
        size=SCREEN_SIZE, fullscr=FULLSCREEN, color="grey",
        units="norm", monitor="testMonitor", screen=0,
    )
    win.mouseVisible = False
    kb = keyboard.Keyboard()

    try:
        level = run_task(win, kb, participant_id, session)
        initial_time_limit = load_time_limit(participant_id)
        logging.info(
            "Baseline complete for %s: MIST level = %d, initial time limit = %.2fs",
            participant_id, level, initial_time_limit,
        )
    finally:
        win.close()
        core.quit()


if __name__ == "__main__":
    main()
