"""
Parity / Magnitude Task-Switching Test — PsychoPy + LSL

Phase order
-----------
  [Practice Pure Parity]  →  Pure Parity block
  [Practice Pure Magnitude] →  Pure Magnitude block
  [Practice Mixed]        →  Mixed blocks  (N_MIXED_BLOCKS × N_MIXED_TRIALS)

Trial structure
---------------
  Blank ITI  →  Fixation  →  Cue alone (CTI)  →  Cue + Digit (until response / timeout)  →  Feedback

Response mapping (fixed throughout)
------------------------------------
  Left  arrow  =  Odd  (parity)  /  Lower than 5  (magnitude)
  Right arrow  =  Even (parity)  /  Bigger than 5 (magnitude)
"""

from __future__ import annotations

import csv
import datetime
import logging
import os
import random
from dataclasses import dataclass
from typing import Optional

from psychopy import core, event, gui, visual
from psychopy.hardware import keyboard

# ── Config ────────────────────────────────────────────────────────────────────

N_PRACTICE_PURE   = 0    # practicehv trials per pure-task block
N_PURE_TRIALS     = 0   # experimental trials per pure block (parity + magnitude = 64 total)
N_PRACTICE_MIXED  = 8   # practice trials before mixed blocks
N_MIXED_TRIALS    = 50   # trials per mixed experimental block
N_MIXED_BLOCKS    = 1    # number of mixed blocks → 192 mixed trials total

FIXATION_DUR   = 0.500   # seconds
CTI_DUR        = 0.200   # cue-to-target interval (seconds) — short CTI maximises switch cost
TARGET_TIMEOUT = 2.000   # max response window (seconds)
FEEDBACK_DUR   = 0.500   # seconds
ITI_DUR        = 0.500   # blank screen between trials (seconds)

RESP_ODD_LOWER  = "left"    # left arrow: Odd (parity) / Lower than 5 (magnitude)
RESP_EVEN_BIGGER = "right"  # right arrow: Even (parity) / Bigger than 5 (magnitude)

DIGITS = [1, 2, 3, 4, 6, 7, 8, 9]   # exclude 5 — ambiguous for magnitude

CUE_COLOR = "white"

LSL_STREAM_NAME = "TaskSwitch_Markers"
DATA_DIR        = "data"
FULLSCREEN      = True
SCREEN_SIZE     = [3840, 2400]
SKIP_PRACTICE   = False   # set True to skip all practice blocks during testing

TRIGGERS = {
    "block_start_pure_parity":     10,
    "block_start_pure_magnitude":  11,
    "block_start_mixed":           12,
    "fixation":                     1,
    "cue_parity":                  21,
    "cue_magnitude":               22,
    "target_first":                30,   # first trial — no switch/repeat classification
    "target_switch":               31,
    "target_repeat":               32,
    "response_correct":            41,
    "response_incorrect":          42,
    "response_timeout":            43,
    "block_end":                    9,
}

# ── Instructions ──────────────────────────────────────────────────────────────

_REMINDER = "←  Odd / Lower than 5                  Even / Bigger than 5  →"

INSTRUCT_GENERAL = """\
TASK SWITCHING TEST

On each trial a digit (1, 2, 3, 4, 6, 7, 8, or 9) appears on screen.
A coloured cue tells you which judgment to make:

  PARITY ?     Is the digit  Odd  or  Even?
  MAGNITUDE ?  Is the digit  Lower than 5  or  Bigger than 5?

The same two keys are used for both tasks:

  ←  Left  arrow  =  Odd  /  Lower than 5
  →  Right arrow  =  Even /  Bigger than 5

Respond as quickly and accurately as possible.

Press SPACE to continue."""

INSTRUCT_PURE_PARITY_PRACTICE = """\
PRACTICE  —  PARITY TASK

For this block, only the PARITY task will appear.

Is the digit  Odd  or  Even?

  ←  Odd          Even  →

Press SPACE to begin practice."""

INSTRUCT_PURE_PARITY = """\
PARITY TASK

Is the digit  Odd  or  Even?

  ←  Odd          Even  →

Press SPACE to begin."""

INSTRUCT_PURE_MAGNITUDE_PRACTICE = """\
PRACTICE  —  MAGNITUDE TASK

For this block, only the MAGNITUDE task will appear.

Is the digit  Lower than 5  or  Bigger than 5?

  ←  Lower than 5          Bigger than 5  →

Press SPACE to begin practice."""

INSTRUCT_PURE_MAGNITUDE = """\
MAGNITUDE TASK

Is the digit  Lower than 5  or  Bigger than 5?

  ←  Lower than 5          Bigger than 5  →

Press SPACE to begin."""

INSTRUCT_MIXED_PRACTICE = """\
PRACTICE  —  MIXED TASK

Both PARITY and MAGNITUDE trials will now appear randomly.
Watch the coloured cue on every trial!

  ←  Odd / Lower than 5          Even / Bigger than 5  →

Press SPACE to begin practice."""

INSTRUCT_MIXED = """\
MIXED TASK  —  Block {{block}} of {{total}}

Both PARITY and MAGNITUDE trials appear randomly.
Watch the coloured cue on every trial!

  ←  Odd / Lower than 5          Even / Bigger than 5  →

Press SPACE to begin."""

INSTRUCT_BREAK = """\
BREAK

Block {done} of {total} complete.

Take a short rest, then press SPACE to continue."""

INSTRUCT_END = """\
Task complete.  Thank you!

Please wait for the experimenter."""

# ── LSL trigger sender ────────────────────────────────────────────────────────

class TriggerSender:
    def __init__(self, stream_name: str) -> None:
        self._outlet = None
        try:
            from pylsl import StreamInfo, StreamOutlet
            info = StreamInfo(stream_name, "Markers", 1, 0, "int32", stream_name)
            self._outlet = StreamOutlet(info)
            logging.info("LSL outlet created: %s", stream_name)
        except Exception as exc:
            logging.warning("pylsl unavailable (%s) — triggers logged only.", exc)

    def send(self, code: int) -> None:
        if self._outlet is not None:
            self._outlet.push_sample([code])
        logging.debug("TRIGGER %d", code)

# ── CSV data writer ───────────────────────────────────────────────────────────

FIELDS = [
    "participant_id", "session",
    "block_type", "block_num",
    "trial", "task", "digit",
    "correct_response", "participant_response",
    "accuracy", "rt", "timed_out",
    "is_switch", "congruent",
    "trial_onset_time",
]


class DataWriter:
    def __init__(self, participant_id: str, session: str) -> None:
        self.participant_id = participant_id
        self.session = session
        os.makedirs(DATA_DIR, exist_ok=True)
        ts   = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        path = os.path.join(DATA_DIR, f"TaskSwitch_{participant_id}_ses{session}_{ts}.csv")
        self._fh     = open(path, "w", newline="", encoding="utf-8")
        self._writer = csv.DictWriter(self._fh, fieldnames=FIELDS)
        self._writer.writeheader()
        self._fh.flush()
        logging.info("Data file: %s", path)

    def write(self, row: dict) -> None:
        self._writer.writerow(row)
        self._fh.flush()

    def close(self) -> None:
        self._fh.close()

# ── Trial dataclass + sequence generators ─────────────────────────────────────

@dataclass
class Trial:
    task:         str            # "parity" or "magnitude"
    digit:        int
    correct_resp: str            # "left" or "right"
    is_switch:    Optional[bool] # None = pure block or first mixed trial
    congruent:    int            # 1 = both tasks map to same key, 0 = conflict


def _correct_resp(task: str, digit: int) -> str:
    if task == "parity":
        return RESP_ODD_LOWER if digit % 2 == 1 else RESP_EVEN_BIGGER
    return RESP_ODD_LOWER if digit <= 4 else RESP_EVEN_BIGGER


def _is_congruent(digit: int) -> int:
    """1 if parity and magnitude responses map to the same key, 0 if they conflict."""
    parity_resp    = RESP_ODD_LOWER if digit % 2 == 1 else RESP_EVEN_BIGGER
    magnitude_resp = RESP_ODD_LOWER if digit <= 4    else RESP_EVEN_BIGGER
    return int(parity_resp == magnitude_resp)


def make_pure_sequence(task: str, n: int) -> list[Trial]:
    trials = []
    for _ in range(n):
        d = random.choice(DIGITS)
        trials.append(Trial(task=task, digit=d, correct_resp=_correct_resp(task, d),
                            is_switch=None, congruent=_is_congruent(d)))
    return trials


def make_mixed_sequence(n: int, prev_task: Optional[str] = None) -> tuple[list[Trial], str]:
    """Return (trials, last_task_used) so blocks can chain without an artificial repeat."""
    trials   = []
    cur_task = prev_task
    for _ in range(n):
        if cur_task is None:
            cur_task  = random.choice(["parity", "magnitude"])
            is_switch = None
        elif random.random() < 0.5:
            cur_task  = "magnitude" if cur_task == "parity" else "parity"
            is_switch = True
        else:
            is_switch = False
        d = random.choice(DIGITS)
        trials.append(Trial(task=cur_task, digit=d, correct_resp=_correct_resp(cur_task, d),
                            is_switch=is_switch, congruent=_is_congruent(d)))
    return trials, cur_task   # type: ignore[return-value]

# ── Single-trial runner ───────────────────────────────────────────────────────

def run_trial(
    win:    visual.Window,
    sender: TriggerSender,
    stims:  dict,
    kb:     keyboard.Keyboard,
    trial:  Trial,
) -> tuple[Optional[str], float, bool, float]:
    """Execute one trial.  Returns (response_key, rt, timed_out, onset_time)."""

    # Blank ITI
    win.flip()
    core.wait(ITI_DUR)

    # Fixation
    stims["fixation"].draw()
    stims["reminder"].draw()
    win.callOnFlip(sender.send, TRIGGERS["fixation"])
    win.flip()
    core.wait(FIXATION_DUR)

    # Cue alone (CTI)
    stims["cue"].text  = "PARITY ?" if trial.task == "parity" else "MAGNITUDE ?"
    stims["cue"].color = CUE_COLOR
    stims["cue"].draw()
    stims["reminder"].draw()
    win.callOnFlip(sender.send, TRIGGERS["cue_parity" if trial.task == "parity" else "cue_magnitude"])
    win.flip()
    core.wait(CTI_DUR)

    # Target — cue stays on screen alongside digit
    if trial.is_switch is None:
        tgt_trigger = TRIGGERS["target_first"]
    elif trial.is_switch:
        tgt_trigger = TRIGGERS["target_switch"]
    else:
        tgt_trigger = TRIGGERS["target_repeat"]

    stims["digit"].text = str(trial.digit)
    stims["cue"].draw()
    stims["digit"].draw()
    stims["reminder"].draw()
    win.callOnFlip(sender.send, tgt_trigger)
    win.callOnFlip(kb.clock.reset)
    kb.clearEvents()
    win.flip()
    onset_time = core.getTime()

    # Response collection — redraw each frame so display stays live
    deadline  = onset_time + TARGET_TIMEOUT
    response  = None
    rt        = TARGET_TIMEOUT

    while core.getTime() < deadline:
        stims["cue"].draw()
        stims["digit"].draw()
        stims["reminder"].draw()
        win.flip()

        for k in kb.getKeys(keyList=["left", "right", "escape"]):
            if k.name == "escape":
                core.quit()
            response = k.name
            rt       = k.rt
            break
        if response is not None:
            break

    timed_out = response is None

    # Response trigger
    if timed_out:
        sender.send(TRIGGERS["response_timeout"])
    elif response == trial.correct_resp:
        sender.send(TRIGGERS["response_correct"])
    else:
        sender.send(TRIGGERS["response_incorrect"])

    return response, rt, timed_out, onset_time

# ── Post-response display ─────────────────────────────────────────────────────

def _post_response_fixation(win: visual.Window, stims: dict) -> None:
    stims["fixation"].draw()
    win.flip()
    core.wait(FEEDBACK_DUR)


def _show_feedback(
    win:       visual.Window,
    stims:     dict,
    response:  Optional[str],
    trial:     Trial,
    timed_out: bool,
) -> None:
    if timed_out:
        stims["feedback"].text  = "Too Slow"
        stims["feedback"].color = "orange"
    elif response == trial.correct_resp:
        stims["feedback"].text  = "Correct"
        stims["feedback"].color = "green"
    else:
        stims["feedback"].text  = "Incorrect"
        stims["feedback"].color = "red"
    stims["feedback"].draw()
    win.flip()
    core.wait(FEEDBACK_DUR)

# ── Block runner ──────────────────────────────────────────────────────────────

def run_block(
    win:           visual.Window,
    sender:        TriggerSender,
    writer:        DataWriter,
    stims:         dict,
    kb:            keyboard.Keyboard,
    trials:        list[Trial],
    block_type:    str,
    block_num:     int,
    block_trigger: int,
    is_practice:   bool = False,
) -> None:
    sender.send(block_trigger)

    for i, trial in enumerate(trials):
        response, rt, timed_out, onset_time = run_trial(win, sender, stims, kb, trial)
        accuracy = int(not timed_out and response == trial.correct_resp)
        if is_practice:
            _show_feedback(win, stims, response, trial, timed_out)
        else:
            _post_response_fixation(win, stims)

        if not is_practice:
            writer.write({
                "participant_id":       writer.participant_id,
                "session":              writer.session,
                "block_type":          block_type,
                "block_num":           block_num,
                "trial":               i + 1,
                "task":                trial.task,
                "digit":               trial.digit,
                "correct_response":    trial.correct_resp,
                "participant_response": response or "",
                "accuracy":            accuracy,
                "rt":                  round(rt, 4),
                "timed_out":           int(timed_out),
                "is_switch":           "" if trial.is_switch is None else int(trial.is_switch),
                "congruent":           trial.congruent,
                "trial_onset_time":    round(onset_time, 4),
            })

    sender.send(TRIGGERS["block_end"])

# ── Instruction / break helpers ───────────────────────────────────────────────

def show_instruct(win: visual.Window, stims: dict, text: str) -> None:
    stims["instruct"].text = text
    stims["instruct"].draw()
    win.flip()
    event.waitKeys(keyList=["space"])


def show_break(win: visual.Window, stims: dict, done: int, total: int) -> None:
    show_instruct(win, stims, INSTRUCT_BREAK.format(done=done, total=total))

# ── Entry point ───────────────────────────────────────────────────────────────

def _make_stims(win: visual.Window) -> dict:
    """Create all visual stimuli. Separated so both run_task and main() can share this."""
    return {
        "fixation": visual.TextStim(
            win, text="+", height=0.12, color="white", bold=True, units="norm",
        ),
        "cue": visual.TextStim(
            win, text="", pos=[0, 0.28], height=0.09, bold=True, units="norm",
        ),
        "digit": visual.TextStim(
            win, text="", pos=[0, 0], height=0.22, color="white", bold=True, units="norm",
        ),
        "feedback": visual.TextStim(
            win, text="", pos=[0, -0.30], height=0.09, bold=True, units="norm",
        ),
        "reminder": visual.TextStim(
            win, text=_REMINDER, pos=[0, -0.82],
            height=0.055, color=[0.55, 0.55, 0.55], units="norm",
        ),
        "instruct": visual.TextStim(
            win, text="", pos=[0, 0.10], height=0.065, color="white",
            wrapWidth=1.8, units="norm",
        ),
    }


def run_task(
    win: visual.Window,
    kb: keyboard.Keyboard,
    participant_id: str,
    session: str,
    skip_practice: bool = SKIP_PRACTICE,
    sender: Optional[TriggerSender] = None,
) -> None:
    """Run the full task-switching sequence on an existing window. Does not close the window.

    If `sender` is not given, creates its own outlet (standalone-run behavior);
    pass an existing TriggerSender to reuse an already-open LSL outlet so it
    exists for the whole experiment session, not just this phase.
    """
    if sender is None:
        sender = TriggerSender(LSL_STREAM_NAME)
    writer = DataWriter(participant_id, session)
    stims = _make_stims(win)

    try:
        # General introduction
        show_instruct(win, stims, INSTRUCT_GENERAL)

        # ── Pure parity ───────────────────────────────────────────────────
        if N_PURE_TRIALS > 0 or N_PRACTICE_PURE > 0:
            if not skip_practice and N_PRACTICE_PURE > 0:
                show_instruct(win, stims, INSTRUCT_PURE_PARITY_PRACTICE)
                run_block(win, sender, writer, stims, kb,
                          make_pure_sequence("parity", N_PRACTICE_PURE),
                          "pure_parity", 0, TRIGGERS["block_start_pure_parity"],
                          is_practice=True)

            if N_PURE_TRIALS > 0:
                show_instruct(win, stims, INSTRUCT_PURE_PARITY)
                run_block(win, sender, writer, stims, kb,
                          make_pure_sequence("parity", N_PURE_TRIALS),
                          "pure_parity", 1, TRIGGERS["block_start_pure_parity"])

        # ── Pure magnitude ────────────────────────────────────────────────
        if N_PURE_TRIALS > 0 or N_PRACTICE_PURE > 0:
            if not skip_practice and N_PRACTICE_PURE > 0:
                show_instruct(win, stims, INSTRUCT_PURE_MAGNITUDE_PRACTICE)
                run_block(win, sender, writer, stims, kb,
                          make_pure_sequence("magnitude", N_PRACTICE_PURE),
                          "pure_magnitude", 0, TRIGGERS["block_start_pure_magnitude"],
                          is_practice=True)

            if N_PURE_TRIALS > 0:
                show_instruct(win, stims, INSTRUCT_PURE_MAGNITUDE)
                run_block(win, sender, writer, stims, kb,
                          make_pure_sequence("magnitude", N_PURE_TRIALS),
                          "pure_magnitude", 1, TRIGGERS["block_start_pure_magnitude"])

        # ── Mixed blocks ──────────────────────────────────────────────────
        if not skip_practice and N_PRACTICE_MIXED > 0:
            show_instruct(win, stims, INSTRUCT_MIXED_PRACTICE)
            seq, _ = make_mixed_sequence(N_PRACTICE_MIXED)
            run_block(win, sender, writer, stims, kb, seq,
                      "mixed", 0, TRIGGERS["block_start_mixed"],
                      is_practice=True)

        prev_task: Optional[str] = None
        for b in range(1, N_MIXED_BLOCKS + 1):
            show_instruct(
                win, stims,
                INSTRUCT_MIXED.replace("{{block}}", str(b)).replace("{{total}}", str(N_MIXED_BLOCKS)),
            )
            seq, prev_task = make_mixed_sequence(N_MIXED_TRIALS, prev_task)
            run_block(win, sender, writer, stims, kb, seq,
                      "mixed", b, TRIGGERS["block_start_mixed"])
            if b < N_MIXED_BLOCKS:
                show_break(win, stims, b, N_MIXED_BLOCKS)

        show_instruct(win, stims, INSTRUCT_END)

    except Exception:
        logging.exception("Unhandled error in task_switch")
    finally:
        writer.close()


def main() -> None:
    logging.basicConfig(level=logging.DEBUG, format="%(levelname)s: %(message)s")

    # Participant dialog
    info = {"Participant ID": "", "Session": "1"}
    dlg  = gui.DlgFromDict(info, title="Task-Switching Test", order=["Participant ID", "Session"])
    if not dlg.OK:
        core.quit()

    participant_id = info["Participant ID"].strip() or "test"
    session        = info["Session"].strip()

    # Window
    win = visual.Window(
        size=SCREEN_SIZE, fullscr=FULLSCREEN, color="grey",
        units="norm", monitor="testMonitor", screen=0,
    )
    win.mouseVisible = False
    kb = keyboard.Keyboard()

    try:
        run_task(win, kb, participant_id, session)
    finally:
        win.close()
        core.quit()


if __name__ == "__main__":
    main()
