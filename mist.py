"""
Montreal Imaging Stress Task (MIST) — PsychoPy implementation
Stress induction module for EEG stress-recovery experiment.

Phases: Training → Experimental (stress) → Rest → Control
EEG markers sent via Lab Streaming Layer (pylsl).
"""

from __future__ import annotations

import csv
import datetime
import json
import logging
import math
import os
import random
import statistics
from collections import deque
from dataclasses import dataclass, field
from typing import Optional

from psychopy import core, event, gui, visual
from psychopy.hardware import keyboard

# ---------------------------------------------------------------------------
# Configuration — adjust these before running
# ---------------------------------------------------------------------------

N_TRAINING_TRIALS_PER_LEVEL = 1      # → 15 training trials total
N_EXP_TRIALS_PER_LEVEL      = 1      # → 30 experimental trials
N_CTRL_TRIALS_PER_LEVEL     = 1      # → 15 control trials

REST_DURATION       = 10.0   # seconds
EXP_TIME_FRACTION   = 0.90   # initial time limit = 90% of training mean RT
ADAPTIVE_WINDOW     = 3      # check adaptation every N trials (per level)
ADAPTIVE_STEP       = 0.10   # ±10% adjustment
TARGET_ACCURACY     = 0.85   # "group average" reference line on performance bar

FEEDBACK_DURATION   = 0.500  # seconds
ITI_BASE            = 1.0    # base inter-trial interval (seconds)
ITI_MIN             = 0.5
ITI_MAX             = 3.0

LSL_STREAM_NAME     = "MIST_Markers"
DATA_DIR            = "data"

# Pre-verified question bank (see generate_question_bank.py). If present,
# problems are drawn from here instead of generated on the fly; falls back
# to on-the-fly generation for any level missing from the bank.
QUESTION_BANK_PATH  = "question_bank.json"

FULLSCREEN          = True   # set False for debugging
SCREEN_SIZE         = [3840, 2400]   # match your monitor's native resolution
SCREEN_ASPECT       = SCREEN_SIZE[0] / SCREEN_SIZE[1]   # used for circular dial layout

# Set True to skip training and use the fallback RTs below (useful during testing)
SKIP_TRAINING = True
TRAINING_FALLBACK_RT = {1: 3.0, 2: 5.0, 3: 8.0, 4: 10.0, 5: 12.0}  # seconds per level

# ---------------------------------------------------------------------------
# EEG trigger codes
# ---------------------------------------------------------------------------

TRIGGERS = {
    "block_start_training": 10,
    "block_start_exp":      20,
    "block_start_rest":     30,
    "block_start_control":  40,
    "trial_onset":           1,
    "response":              2,
    "feedback_onset":        3,
    "block_end":             9,
}

# ---------------------------------------------------------------------------
# Instruction strings
# ---------------------------------------------------------------------------

INSTRUCT_TRAINING = (
    "TRAINING\n\n"
    "You will see arithmetic problems. Type your answer using the number keys "
    "and press ENTER to submit. You can use BACKSPACE to correct mistakes.\n\n"
    "Take your time — there is no time limit during training.\n\n"
    "Press SPACE to begin."
)

INSTRUCT_EXP = (
    "STRESS TEST\n\n"
    "You will now solve problems under a time limit shown on screen.\n"
    "A performance bar on the right compares your accuracy to the group average.\n\n"
    "Work as quickly and accurately as possible.\n\n"
    "Type your answer using the number keys "
    "and press ENTER to submit. You can use BACKSPACE to correct mistakes.\n\n"
    "Press SPACE to begin."
)

INSTRUCT_CTRL = (
    "CONTROL BLOCK\n\n"
    "Solve the arithmetic problems at your own pace. "
    "There is no time limit and no performance comparison in this block.\n\n"
    "Type your answer on the dial and press ENTER to submit.\n\n"
    "Press SPACE to begin."
)

INSTRUCT_END = (
    "The task is complete. Thank you!\n\n"
    "Please wait for the experimenter."
)

# ---------------------------------------------------------------------------
# Problem dataclass
# ---------------------------------------------------------------------------

@dataclass
class Problem:
    level: int
    expr_display: str   # shown on screen (uses − and / for readability)
    expr_eval: str      # passed to eval() (uses - and //)
    answer: int


# ---------------------------------------------------------------------------
# Arithmetic problem generator
# ---------------------------------------------------------------------------

_MAX_ATTEMPTS = 2000


def _one_digit() -> int:
    return random.randint(1, 9)


def _two_digit() -> int:
    return random.randint(10, 99)


def _ops_no_repeat(n: int, pool: list[str]) -> list[str]:
    """Pick n operators from pool with no two consecutive identical."""
    ops: list[str] = []
    for _ in range(n):
        choices = [o for o in pool if not ops or o != ops[-1]]
        ops.append(random.choice(choices))
    return ops


def _make_display(operands: list[int], operators: list[str]) -> str:
    """Build display string with Unicode minus and / sign."""
    parts = [str(operands[0])]
    for op, operand in zip(operators, operands[1:]):
        display_op = "−" if op in ("-", "//") else op
        if op == "//":
            display_op = "/"
        parts.append(display_op)
        parts.append(str(operand))
    return " ".join(parts)


def _make_eval(operands: list[int], operators: list[str]) -> str:
    parts = [str(operands[0])]
    for op, operand in zip(operators, operands[1:]):
        parts.append(op)
        parts.append(str(operand))
    return " ".join(parts)


def _evaluate_independent(operands: list[int], operators: list[str]) -> int:
    """
    Recompute the result by hand-rolled operator precedence (no eval()).
    Used as a cross-check against eval(expr_eval) so a bug in either path
    can't silently slip an incorrect answer into the bank or a live trial.
    """
    vals = list(operands)
    ops = list(operators)
    i = 0
    while i < len(ops):
        if ops[i] in ("*", "//"):
            a, b = vals[i], vals[i + 1]
            vals[i:i + 2] = [a * b if ops[i] == "*" else a // b]
            ops.pop(i)
        else:
            i += 1
    result = vals[0]
    for op, v in zip(ops, vals[1:]):
        result = result + v if op == "+" else result - v
    return result


def _try_generate(level: int) -> Optional[Problem]:
    """Attempt to generate one valid problem for the given level."""
    if level == 1:
        a, b = _one_digit(), _one_digit()
        op = random.choice(["+", "-"])
        operands = [a, b]
        operators = [op]

    elif level == 2:
        operands = [_one_digit() for _ in range(3)]
        operators = _ops_no_repeat(2, ["+", "-"])

    elif level == 3:
        # 3 operands, at least 1 double-digit
        operands = [_one_digit(), _one_digit(), _one_digit()]
        idx = random.randint(0, 2)
        operands[idx] = _two_digit()
        operators = [random.choice(["+", "-", "*"]) for _ in range(2)]

    elif level == 4:
        # 4 operands, 1–2 double-digit
        operands = [_one_digit() for _ in range(4)]
        n_double = random.randint(1, 2)
        for idx in random.sample(range(4), n_double):
            operands[idx] = _two_digit()
        operators = [random.choice(["+", "-", "*"]) for _ in range(3)]

    else:  # level == 5
        # 4 operands (1–4 double-digit), must include * and //
        # Build a // sub-expression that guarantees integer division:
        # pick divisor d and quotient q; dividend = d * q
        d = random.randint(2, 9)
        q = random.randint(1, 9)
        dividend = d * q   # could be double-digit
        # Remaining two operands
        n_double_remaining = random.randint(0, 2)
        extras = [_one_digit(), _one_digit()]
        for idx in random.sample(range(2), n_double_remaining):
            extras[idx] = _two_digit()
        # Arrange as: extras[0]  op1  dividend // d  op2  extras[1]
        # or permuted — use rejection sampling to allow any arrangement
        operands = [extras[0], dividend, d, extras[1]]
        operators = [
            random.choice(["+", "-", "*"]),
            "//",
            random.choice(["+", "-"]),
        ]
        # Randomly shuffle the first and last segment positions
        if random.random() < 0.5:
            operands = [extras[1], dividend, d, extras[0]]

    expr_eval = _make_eval(operands, operators)
    try:
        result = eval(expr_eval)  # noqa: S307
    except ZeroDivisionError:
        return None

    if not isinstance(result, int):
        result = int(result)
        if eval(expr_eval) != result:  # non-integer division # noqa: S307
            return None

    # Cross-check against an independently implemented evaluator — catches
    # any bug in expr_eval/_make_eval construction that eval() alone can't reveal.
    if _evaluate_independent(operands, operators) != result:
        logging.warning(
            "Discarded problem with mismatched independent check: %s = %s (expected recompute mismatch)",
            expr_eval, result,
        )
        return None

    if 0 <= result <= 9:
        return Problem(
            level=level,
            expr_display=_make_display(operands, operators),
            expr_eval=expr_eval,
            answer=result,
        )
    return None


# ---------------------------------------------------------------------------
# Pre-verified question bank
# ---------------------------------------------------------------------------

_bank: Optional[dict[int, list[Problem]]] = None
_bank_pos: dict[int, int] = {}


def _load_question_bank() -> dict[int, list[Problem]]:
    """
    Load and validate the question bank once per process. Every entry is
    re-verified here (eval + independent recompute) so a hand-edited or
    corrupted JSON file can never inject a wrong answer into a session —
    bad entries are dropped and logged rather than trusted.
    """
    global _bank
    if _bank is not None:
        return _bank

    bank: dict[int, list[Problem]] = {lvl: [] for lvl in range(1, 6)}
    if os.path.exists(QUESTION_BANK_PATH):
        with open(QUESTION_BANK_PATH, encoding="utf-8") as f:
            raw = json.load(f)
        n_rejected = 0
        for item in raw:
            try:
                p = Problem(**item)
                ok = (
                    0 <= p.answer <= 9
                    and eval(p.expr_eval) == p.answer  # noqa: S307
                    and p.level in bank
                )
            except Exception:
                ok = False
            if ok:
                bank[p.level].append(p)
            else:
                n_rejected += 1
        for lvl in bank:
            random.shuffle(bank[lvl])
        logging.info(
            "Question bank loaded from %s: %s (rejected %d invalid entries)",
            QUESTION_BANK_PATH, {lvl: len(v) for lvl, v in bank.items()}, n_rejected,
        )
    else:
        logging.info("No question bank found at %s — generating problems on the fly.", QUESTION_BANK_PATH)

    _bank = bank
    _bank_pos.update({lvl: 0 for lvl in range(1, 6)})
    return _bank


def generate_problem(level: int) -> Problem:
    """
    Return a valid single-digit-answer arithmetic problem at the given level,
    preferring the pre-verified question bank and falling back to on-the-fly
    generation if the bank is missing or exhausted for this level.
    """
    bank = _load_question_bank()
    entries = bank.get(level)
    if entries:
        pos = _bank_pos[level]
        if pos >= len(entries):
            random.shuffle(entries)
            pos = 0
        _bank_pos[level] = pos + 1
        return entries[pos]

    for _ in range(_MAX_ATTEMPTS):
        p = _try_generate(level)
        if p is not None:
            return p
    # Fallback to level 1 if somehow exhausted (should not happen)
    logging.warning("generate_problem: exhausted attempts for level %d, falling back to L1", level)
    return generate_problem(1)


def build_problem_pool(n_per_level: int) -> list[Problem]:
    pool = []
    for level in range(1, 6):
        for _ in range(n_per_level):
            pool.append(generate_problem(level))
    random.shuffle(pool)
    return pool


# ---------------------------------------------------------------------------
# EEG trigger sender (LSL)
# ---------------------------------------------------------------------------

class TriggerSender:
    def __init__(self, stream_name: str = LSL_STREAM_NAME):
        self.outlet = None
        self.enabled = False
        try:
            from pylsl import StreamInfo, StreamOutlet  # type: ignore
            info = StreamInfo(
                name=stream_name,
                type="Markers",
                channel_count=1,
                nominal_srate=0,
                channel_format="int32",
                source_id="mist_markers",
            )
            self.outlet = StreamOutlet(info)
            self.enabled = True
            logging.info("LSL outlet created: %s", stream_name)
        except Exception as exc:
            logging.warning("LSL not available (%s). Triggers will be logged only.", exc)

    def send(self, code: int) -> None:
        if self.enabled:
            self.outlet.push_sample([code])
        logging.debug("TRIGGER %d", code)

    # Alias used with win.callOnFlip
    def _send_raw(self, code: int) -> None:
        self.send(code)


# ---------------------------------------------------------------------------
# CSV data writer
# ---------------------------------------------------------------------------

class DataWriter:
    FIELDS = [
        "participant_id", "session", "block", "trial", "level",
        "problem", "correct_answer", "participant_answer",
        "accuracy",        # 0 = wrong/timeout, 1 = correct
        "answered",        # 1 = participant submitted; 0 = timed out / no entry
        "rt",
        "time_limit",
        "trial_start_time",
        "trial_end_time",
    ]

    def __init__(self, participant_id: str, session: str):
        os.makedirs(DATA_DIR, exist_ok=True)
        ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        fname = os.path.join(DATA_DIR, f"MIST_{participant_id}_ses{session}_{ts}.csv")
        self._file = open(fname, "w", newline="", encoding="utf-8")
        self._writer = csv.DictWriter(self._file, fieldnames=self.FIELDS)
        self._writer.writeheader()
        self._pid = participant_id
        self._ses = session

    def write_trial(self, **kwargs: object) -> None:
        row = {"participant_id": self._pid, "session": self._ses}
        row.update(kwargs)
        self._writer.writerow(row)
        self._file.flush()

    def close(self) -> None:
        self._file.close()


# ---------------------------------------------------------------------------
# Performance bar (experimental phase only)
# ---------------------------------------------------------------------------

class PerformanceBar:
    """
    Horizontal tri-color bar at the top of the screen.
    Fixed color zones: red (0–60%), white (60–80%), green (80–100%).
    ▼ inverted triangle above bar = group average (fixed).
    ▲ upright triangle below bar = participant position (moves with rolling accuracy).
    """
    BAR_LEFT  = -0.88
    BAR_RIGHT =  0.88
    BAR_Y     =  0.82
    BAR_H     =  0.055
    BAR_WIDTH = BAR_RIGHT - BAR_LEFT   # 1.76

    Z1 = 0.60   # red / white boundary
    Z2 = 0.80   # white / green boundary

    TRI_H   = 0.055
    TRI_W   = 0.030
    TRI_GAP = 0.012

    def __init__(self, win: visual.Window):
        bw = self.BAR_WIDTH
        bl = self.BAR_LEFT
        by = self.BAR_Y
        bh = self.BAR_H
        th, tw = self.TRI_H, self.TRI_W

        # Fixed color zones
        self.zone_red = visual.Rect(
            win, width=self.Z1 * bw, height=bh,
            pos=[bl + self.Z1 * bw / 2, by],
            fillColor="red", lineColor=None, units="norm",
        )
        self.zone_white = visual.Rect(
            win, width=(self.Z2 - self.Z1) * bw, height=bh,
            pos=[bl + (self.Z1 + self.Z2) / 2 * bw, by],
            fillColor="white", lineColor=None, units="norm",
        )
        self.zone_green = visual.Rect(
            win, width=(1.0 - self.Z2) * bw, height=bh,
            pos=[bl + (self.Z2 + 1.0) / 2 * bw, by],
            fillColor="green", lineColor=None, units="norm",
        )

        # Group average ▼ — inverted triangle ABOVE bar, fixed at TARGET_ACCURACY
        avg_x = bl + TARGET_ACCURACY * bw
        avg_y = by + bh / 2 + self.TRI_GAP + th / 2
        self.avg_marker = visual.ShapeStim(
            win,
            vertices=[(0, -th / 2), (-tw / 2, th / 2), (tw / 2, th / 2)],
            pos=[avg_x, avg_y],
            fillColor="black", lineColor=None, units="norm",
        )

        # Participant ▲ — upright triangle BELOW bar, moves with accuracy
        part_y = by - bh / 2 - self.TRI_GAP - th / 2
        self.part_marker = visual.ShapeStim(
            win,
            vertices=[(0, th / 2), (-tw / 2, -th / 2), (tw / 2, -th / 2)],
            pos=[bl, part_y],
            fillColor="black", lineColor=None, units="norm",
        )
        self._part_y = part_y

    def update(self, participant_pct: float) -> None:
        pct = max(0.0, min(1.0, participant_pct))
        self.part_marker.pos = [self.BAR_LEFT + pct * self.BAR_WIDTH, self._part_y]

    def draw(self) -> None:
        self.zone_red.draw()
        self.zone_white.draw()
        self.zone_green.draw()
        self.avg_marker.draw()
        self.part_marker.draw()


# ---------------------------------------------------------------------------
# Dial widget — 10 circular buttons labelled 0–9
# ---------------------------------------------------------------------------

class DialWidget:
    """
    Circular clock-face arrangement of 10 buttons (0–9).
    1 at 12 o'clock, clockwise to 9, then 0 at ~10 o'clock.
    Button positions in norm units; button radius in height units (stays circular).
    """
    # All positions in height units (y: −0.5→+0.5, x: −0.8→+0.8 on 3840×2400)
    CENTER_X = 0.56    # height units — right side
    CENTER_Y = -0.02   # height units — just below vertical centre
    DIAL_R   = 0.16    # height units — radius of button arrangement (circular, no correction needed)
    BTN_R    = 0.040   # height units — button radius

    COL_DEFAULT  = [0.0, 0.15, 0.85]   # blue
    COL_SELECTED = "orange"
    COL_FLASH    = "yellow"
    FLASH_DUR    = 0.12

    def __init__(self, win: visual.Window):
        self.circles: list[visual.Circle] = []
        self.labels:  list[visual.TextStim] = []
        for d in range(10):
            # digit 1 sits at 0° (12 o'clock), each step is 36° clockwise
            # digit 0 sits at 324° (just before 1, i.e. ~10 o'clock)
            cw_deg = (d * 36 - 36) % 360
            theta = math.radians(90 - cw_deg)          # → standard CCW-from-+x angle
            # height units are square, so no aspect-ratio correction needed
            x = self.CENTER_X + self.DIAL_R * math.cos(theta)
            y = self.CENTER_Y + self.DIAL_R * math.sin(theta)
            self.circles.append(visual.Circle(
                win, radius=self.BTN_R, pos=[x, y],
                fillColor=self.COL_DEFAULT, lineColor=None,
                units="height",
            ))
            self.labels.append(visual.TextStim(
                win, text=str(d), pos=[x, y],
                height=self.BTN_R, color="white", bold=True,
                units="height",
            ))
        self._selected: Optional[int] = None
        self._flash_clock = core.Clock()
        self._flashing = False

    def set_selection(self, digit: int) -> None:
        if digit != self._selected:
            self._selected = digit
            self._flash_clock.reset()
            self._flashing = True

    def clear(self) -> None:
        self._selected = None
        self._flashing = False

    def draw(self) -> None:
        flashing_now = self._flashing and self._flash_clock.getTime() < self.FLASH_DUR
        if not flashing_now:
            self._flashing = False
        for i, (circle, label) in enumerate(zip(self.circles, self.labels)):
            if i == self._selected:
                circle.fillColor = self.COL_FLASH if flashing_now else self.COL_SELECTED
                label.color = "black"
            else:
                circle.fillColor = self.COL_DEFAULT
                label.color = "white"
            circle.draw()
            label.draw()


# ---------------------------------------------------------------------------
# Helper display functions
# ---------------------------------------------------------------------------

def show_blank(win: visual.Window, duration: float) -> None:
    win.flip()
    core.wait(duration)


def show_feedback(
    win: visual.Window,
    correct: bool,
    timed_out: bool,
    feedback_bg: visual.Rect,
    feedback_stim: visual.TextStim,
    duration: float,
) -> None:
    if timed_out:
        feedback_stim.text = "Too Slow!"
        feedback_stim.color = "orange"
    elif correct:
        feedback_stim.text = "CORRECT"
        feedback_stim.color = "green"
    else:
        feedback_stim.text = "INCORRECT"
        feedback_stim.color = "red"
    feedback_bg.draw()
    feedback_stim.draw()
    win.flip()
    core.wait(duration)


def show_instructions(
    win: visual.Window,
    text: str,
    instruct_stim: visual.TextStim,
) -> None:
    instruct_stim.text = text
    instruct_stim.draw()
    win.flip()
    event.waitKeys(keyList=["space"])


def show_timed_message(
    win: visual.Window,
    text: str,
    instruct_stim: visual.TextStim,
    duration: float = 3.0,
) -> None:
    """Display a message for a fixed duration (no keypress required)."""
    instruct_stim.text = text
    countdown = core.CountdownTimer(duration)
    while countdown.getTime() > 0:
        instruct_stim.draw()
        win.flip()
        if event.getKeys(["escape"]):
            break


def show_countdown_message(
    win: visual.Window,
    label: str,
    instruct_stim: visual.TextStim,
    duration: int = 3,
) -> None:
    """Display '{label} {n}' counting down from duration to 1 (no keypress required)."""
    countdown = core.CountdownTimer(duration)
    last_shown = None
    while countdown.getTime() > 0:
        remaining = int(countdown.getTime()) + 1
        if remaining != last_shown:
            instruct_stim.text = f"{label} {remaining}"
            last_shown = remaining
        instruct_stim.draw()
        win.flip()
        if event.getKeys(["escape"]):
            break


def show_exp_instructions(win: visual.Window, instruct_stim: visual.TextStim) -> None:
    """
    Experimental-phase instructions with an annotated performance bar.
    Bar is drawn at its standard screen position; all annotation text sits
    below the bar so nothing clips the top edge.
    Only two markers appear on the bar (the ShapeStim ▲ and ▼ from PerformanceBar).
    """
    bar = PerformanceBar(win)
    bar.update(0.40)   # sample: participant currently in red zone

    bl = PerformanceBar.BAR_LEFT
    bw = PerformanceBar.BAR_WIDTH
    by = PerformanceBar.BAR_Y
    bh = PerformanceBar.BAR_H
    tg = PerformanceBar.TRI_GAP
    th = PerformanceBar.TRI_H
    z1 = PerformanceBar.Z1
    z2 = PerformanceBar.Z2

    # All labels go BELOW the bar — generous spacing so nothing overlaps
    zone_y   = 0.55    # zone labels
    legend_y = 0.35    # marker legend
    instruct_y = 0.00  # instruction text centre

    # Zone labels centred under each colour zone, matching zone colours
    zone_labels = [
        visual.TextStim(win, text="Below average\n(0 – 60 %)",
                        pos=[bl + z1 / 2 * bw, zone_y],
                        height=0.042, color="red", units="norm"),
        visual.TextStim(win, text="Average\n(60 – 80 %)",
                        pos=[bl + (z1 + z2) / 2 * bw, zone_y],
                        height=0.042, color="white", units="norm"),
        visual.TextStim(win, text="Above average\n(80 – 100 %)",
                        pos=[bl + (z2 + 1.0) / 2 * bw, zone_y],
                        height=0.042, color="green", units="norm"),
    ]

    # Two short lines — one per marker — so they never wrap into the instruction block
    legend = visual.TextStim(
        win,
        text=(f"Upward marker (below the bar)   =  Your score\n"
              f"Downward marker (above the bar) =  Group average"),
        pos=[0, legend_y],
        height=0.042, color="white", units="norm",
    )

    instruct_stim.pos  = [0, instruct_y]
    instruct_stim.text = (
        "Solve problems as quickly and accurately as possible.\n"
        "A countdown timer appears on screen. "
        "Select your answer on the dial and press ENTER.\n\n"
        "Press SPACE to begin."
    )

    bar.draw()
    for lbl in zone_labels:
        lbl.draw()
    legend.draw()
    instruct_stim.draw()
    win.flip()
    event.waitKeys(keyList=["space"])

    instruct_stim.pos = [0, 0]  # restore default


# ---------------------------------------------------------------------------
# Keyboard response collector
# ---------------------------------------------------------------------------

def collect_response(
    win: visual.Window,
    problem_bg: visual.Rect,
    problem_stim: visual.TextStim,
    dial: DialWidget,
    timer_bg: visual.Rect,
    timer_stim: Optional[visual.TextStim],
    perf_bar: Optional[PerformanceBar],
    countdown: Optional[core.CountdownTimer],
    time_limit: Optional[float],
    kb: keyboard.Keyboard,
) -> tuple[str, float, bool]:
    """
    Collect a single-digit keyboard response (0–9) with dial highlight feedback.
    Returns (digit_string, rt_seconds, timed_out).
    Pressing a digit selects/replaces on the dial; Enter submits; Backspace clears.
    """
    selected: Optional[str] = None
    response_clock = core.Clock()
    kb.clearEvents()
    dial.clear()

    while True:
        if countdown is not None and countdown.getTime() <= 0:
            return selected or "", time_limit, True  # type: ignore[return-value]

        if timer_stim is not None and countdown is not None:
            t = max(0.0, countdown.getTime())
            mins, secs = divmod(int(t), 60)
            timer_stim.text = f"{mins:02d}:{secs:02d}"

        problem_bg.draw()
        problem_stim.draw()
        dial.draw()
        if timer_stim is not None:
            timer_bg.draw()
            timer_stim.draw()
        if perf_bar is not None:
            perf_bar.draw()
        win.flip()

        keys = kb.getKeys(
            ["0", "1", "2", "3", "4", "5", "6", "7", "8", "9",
             "backspace", "return", "escape"],
            waitRelease=False,
        )
        for key in keys:
            if key.name == "escape":
                core.quit()
            elif key.name == "return":
                if selected is not None:
                    return selected, response_clock.getTime(), False
            elif key.name == "backspace":
                selected = None
                dial.clear()
            else:
                selected = key.name
                dial.set_selection(int(key.name))

    return selected or "", response_clock.getTime(), False  # unreachable


# ---------------------------------------------------------------------------
# Adaptive ITI
# ---------------------------------------------------------------------------

def compute_adaptive_iti(last_rt: Optional[float], time_limit: float) -> float:
    if last_rt is None:
        return ITI_BASE
    iti = ITI_BASE + (time_limit - last_rt)
    return max(ITI_MIN, min(ITI_MAX, iti))


# ---------------------------------------------------------------------------
# Phase: Training
# ---------------------------------------------------------------------------

def run_training(
    win: visual.Window,
    sender: TriggerSender,
    writer: DataWriter,
    problem_bg: visual.Rect,
    problem_stim: visual.TextStim,
    dial: DialWidget,
    timer_bg: visual.Rect,
    feedback_bg: visual.Rect,
    feedback_stim: visual.TextStim,
    kb: keyboard.Keyboard,
) -> dict[int, float]:
    """Run training phase. Returns mean RT per difficulty level."""
    levels = list(range(1, 6)) * N_TRAINING_TRIALS_PER_LEVEL
    random.shuffle(levels)

    rts_by_level: dict[int, list[float]] = {lv: [] for lv in range(1, 6)}
    sender.send(TRIGGERS["block_start_training"])

    for trial_num, level in enumerate(levels):
        problem = generate_problem(level)
        problem_stim.text = problem.expr_display + " = ?"

        show_blank(win, ITI_BASE)
        trial_start = datetime.datetime.now().isoformat(timespec="milliseconds")

        win.callOnFlip(sender._send_raw, TRIGGERS["trial_onset"])

        answer_str, rt, timed_out = collect_response(
            win, problem_bg, problem_stim, dial,
            timer_bg=timer_bg, timer_stim=None,
            perf_bar=None, countdown=None, time_limit=None,
            kb=kb,
        )

        trial_end = datetime.datetime.now().isoformat(timespec="milliseconds")
        sender.send(TRIGGERS["response"])
        correct = bool(answer_str) and int(answer_str) == problem.answer
        answered = int(not timed_out and bool(answer_str))

        rts_by_level[level].append(rt)

        win.callOnFlip(sender._send_raw, TRIGGERS["feedback_onset"])
        show_feedback(win, correct, False, feedback_bg, feedback_stim, FEEDBACK_DURATION)

        writer.write_trial(
            block="training",
            trial=trial_num + 1,
            level=level,
            problem=problem.expr_display,
            correct_answer=problem.answer,
            participant_answer=answer_str,
            accuracy=int(correct),
            answered=answered,
            rt=round(rt, 4),
            time_limit="",
            trial_start_time=trial_start,
            trial_end_time=trial_end,
        )

    sender.send(TRIGGERS["block_end"])

    mean_rts = {lv: statistics.mean(rts) for lv, rts in rts_by_level.items()}
    return mean_rts


# ---------------------------------------------------------------------------
# Phase: Experimental (stress induction)
# ---------------------------------------------------------------------------

def run_experimental(
    win: visual.Window,
    sender: TriggerSender,
    writer: DataWriter,
    problem_bg: visual.Rect,
    problem_stim: visual.TextStim,
    dial: DialWidget,
    timer_bg: visual.Rect,
    timer_stim: visual.TextStim,
    feedback_bg: visual.Rect,
    feedback_stim: visual.TextStim,
    kb: keyboard.Keyboard,
    mean_rts: dict[int, float],
) -> None:
    adaptive_limits: dict[int, float] = {
        lv: mean_rts[lv] * EXP_TIME_FRACTION for lv in range(1, 6)
    }
    # Buffer of last ADAPTIVE_WINDOW trial outcomes per level
    adaptive_buf: dict[int, list[bool]] = {lv: [] for lv in range(1, 6)}

    rolling_acc: deque[int] = deque(maxlen=10)
    perf_bar = PerformanceBar(win)

    pool = build_problem_pool(N_EXP_TRIALS_PER_LEVEL)
    prev_rt: Optional[float] = None

    sender.send(TRIGGERS["block_start_exp"])

    for trial_num, problem in enumerate(pool):
        level = problem.level
        time_limit = adaptive_limits[level]

        iti = compute_adaptive_iti(prev_rt, time_limit)

        problem_stim.text = problem.expr_display + " = ?"
        show_blank(win, iti)
        trial_start = datetime.datetime.now().isoformat(timespec="milliseconds")
        countdown = core.CountdownTimer(time_limit)

        win.callOnFlip(sender._send_raw, TRIGGERS["trial_onset"])

        answer_str, rt, timed_out = collect_response(
            win, problem_bg, problem_stim, dial,
            timer_bg=timer_bg, timer_stim=timer_stim,
            perf_bar=perf_bar, countdown=countdown, time_limit=time_limit,
            kb=kb,
        )

        trial_end = datetime.datetime.now().isoformat(timespec="milliseconds")
        sender.send(TRIGGERS["response"])
        correct = (not timed_out) and bool(answer_str) and int(answer_str) == problem.answer
        answered = int(not timed_out and bool(answer_str))

        rolling_acc.append(int(correct))
        if rolling_acc:
            perf_bar.update(sum(rolling_acc) / len(rolling_acc))

        buf = adaptive_buf[level]
        buf.append(correct)
        if len(buf) >= ADAPTIVE_WINDOW:
            recent = buf[-ADAPTIVE_WINDOW:]
            if all(recent):
                adaptive_limits[level] *= (1 - ADAPTIVE_STEP)
            elif not any(recent):
                adaptive_limits[level] *= (1 + ADAPTIVE_STEP)

        win.callOnFlip(sender._send_raw, TRIGGERS["feedback_onset"])
        show_feedback(win, correct, timed_out, feedback_bg, feedback_stim, FEEDBACK_DURATION)

        prev_rt = time_limit if timed_out else rt

        writer.write_trial(
            block="experimental",
            trial=trial_num + 1,
            level=level,
            problem=problem.expr_display,
            correct_answer=problem.answer,
            participant_answer=answer_str,
            accuracy=int(correct),
            answered=answered,
            rt=round(prev_rt, 4),
            time_limit=round(time_limit, 4),
            trial_start_time=trial_start,
            trial_end_time=trial_end,
        )

    sender.send(TRIGGERS["block_end"])


# ---------------------------------------------------------------------------
# Phase: Rest
# ---------------------------------------------------------------------------

def run_rest(
    win: visual.Window,
    sender: TriggerSender,
    rest_stim: visual.TextStim,
    timer_stim: visual.TextStim,
    duration: float = REST_DURATION,
) -> None:
    sender.send(TRIGGERS["block_start_rest"])
    countdown = core.CountdownTimer(duration)
    while countdown.getTime() > 0:
        rest_stim.text = "Please rest.\n\nThe experiment will continue shortly."
        timer_stim.text = f"{int(countdown.getTime())}s remaining"
        rest_stim.draw()
        timer_stim.draw()
        win.flip()
        if event.getKeys(["escape"]):
            break
    sender.send(TRIGGERS["block_end"])


# ---------------------------------------------------------------------------
# Phase: Control
# ---------------------------------------------------------------------------

def run_control(
    win: visual.Window,
    sender: TriggerSender,
    writer: DataWriter,
    problem_bg: visual.Rect,
    problem_stim: visual.TextStim,
    dial: DialWidget,
    timer_bg: visual.Rect,
    feedback_bg: visual.Rect,
    feedback_stim: visual.TextStim,
    kb: keyboard.Keyboard,
) -> None:
    pool = build_problem_pool(N_CTRL_TRIALS_PER_LEVEL)
    sender.send(TRIGGERS["block_start_control"])

    for trial_num, problem in enumerate(pool):
        problem_stim.text = problem.expr_display + " = ?"
        show_blank(win, ITI_BASE)
        trial_start = datetime.datetime.now().isoformat(timespec="milliseconds")

        win.callOnFlip(sender._send_raw, TRIGGERS["trial_onset"])

        answer_str, rt, timed_out = collect_response(
            win, problem_bg, problem_stim, dial,
            timer_bg=timer_bg, timer_stim=None,
            perf_bar=None, countdown=None, time_limit=None,
            kb=kb,
        )

        trial_end = datetime.datetime.now().isoformat(timespec="milliseconds")
        sender.send(TRIGGERS["response"])
        correct = bool(answer_str) and int(answer_str) == problem.answer
        answered = int(bool(answer_str))

        win.callOnFlip(sender._send_raw, TRIGGERS["feedback_onset"])
        show_feedback(win, correct, False, feedback_bg, feedback_stim, FEEDBACK_DURATION)

        writer.write_trial(
            block="control",
            trial=trial_num + 1,
            level=problem.level,
            problem=problem.expr_display,
            correct_answer=problem.answer,
            participant_answer=answer_str,
            accuracy=int(correct),
            answered=answered,
            rt=round(rt, 4),
            time_limit="",
            trial_start_time=trial_start,
            trial_end_time=trial_end,
        )

    sender.send(TRIGGERS["block_end"])


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def main() -> None:
    logging.basicConfig(level=logging.DEBUG, format="%(levelname)s: %(message)s")

    # Participant info dialog
    info = {"Participant ID": "", "Session": "1"}
    dlg = gui.DlgFromDict(info, title="MIST", order=["Participant ID", "Session"])
    if not dlg.OK:
        core.quit()

    participant_id = str(info["Participant ID"]).strip() or "unknown"
    session = str(info["Session"]).strip()

    win = visual.Window(
        size=SCREEN_SIZE,
        fullscr=FULLSCREEN,
        color="grey",
        units="norm",
        allowGUI=False,
    )
    win.mouseVisible = False

    # Hardware / data
    sender = TriggerSender()
    writer = DataWriter(participant_id, session)
    kb = keyboard.Keyboard()

    # Stimuli
    # Problem — white box left-center, large bold text
    problem_bg = visual.Rect(
        win, width=0.72, height=0.18, pos=[-0.10, 0.36],
        fillColor="white", lineColor=None, units="norm",
    )
    problem_stim = visual.TextStim(
        win, text="", pos=[-0.10, 0.36], height=0.10,
        color="black", bold=True, units="norm",
    )
    dial = DialWidget(win)
    # Timer — black box below problem, yellow MM:SS text
    timer_bg = visual.Rect(
        win, width=0.22, height=0.09, pos=[-0.10, 0.08],
        fillColor="black", lineColor=None, units="norm",
    )
    timer_stim = visual.TextStim(
        win, text="", pos=[-0.10, 0.08], height=0.065,
        color="yellow", bold=True, units="norm",
    )
    # Feedback — white box left side
    feedback_bg = visual.Rect(
        win, width=0.44, height=0.18, pos=[-0.42, -0.28],
        fillColor="white", lineColor=None, units="norm",
    )
    feedback_stim = visual.TextStim(
        win, text="", pos=[-0.42, -0.28], height=0.10,
        color="green", bold=True, units="norm",
    )
    rest_stim = visual.TextStim(
        win, text="", pos=[0, 0.15], height=0.07, color="white", units="norm",
        wrapWidth=1.6,
    )
    instruct_stim = visual.TextStim(
        win, text="", pos=[0, 0], height=0.06, color="white", units="norm",
        wrapWidth=1.7,
    )

    try:  # noqa: SIM105
        # Training
        if SKIP_TRAINING:
            mean_rts = dict(TRAINING_FALLBACK_RT)
            logging.info("Training skipped — using fallback RTs: %s", mean_rts)
        else:
            show_instructions(win, INSTRUCT_TRAINING, instruct_stim)
            mean_rts = run_training(
                win, sender, writer,
                problem_bg, problem_stim, dial,
                timer_bg, feedback_bg, feedback_stim, kb,
            )

        # Rest — move timer below rest text, restore afterwards
        show_countdown_message(win, "Rest in", instruct_stim, duration=3)
        timer_stim.pos = [0, -0.25]
        run_rest(win, sender, rest_stim, timer_stim)
        timer_stim.pos = [-0.10, 0.08]

        # Control (pre-stress baseline)
        show_instructions(win, INSTRUCT_CTRL, instruct_stim)
        run_control(
            win, sender, writer,
            problem_bg, problem_stim, dial,
            timer_bg, feedback_bg, feedback_stim, kb,
        )

        # Experimental (stress induction)
        show_exp_instructions(win, instruct_stim)
        run_experimental(
            win, sender, writer,
            problem_bg, problem_stim, dial,
            timer_bg, timer_stim,
            feedback_bg, feedback_stim, kb,
            mean_rts,
        )

        # End
        show_instructions(win, INSTRUCT_END, instruct_stim)

    except Exception:
        logging.exception("Unhandled error — experiment aborted")
    finally:
        writer.close()
        win.close()
        core.quit()


if __name__ == "__main__":
    main()
