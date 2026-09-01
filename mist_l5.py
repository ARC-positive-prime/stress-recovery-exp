"""
MIST — Level 5 Only
All problems use maximum difficulty (4 operands, integer division, ×).
Phases: Training → Rest → Control → Experimental

Imports shared infrastructure from mist.py; only the phase runners differ.
"""

from __future__ import annotations

import datetime
import logging
from collections import deque
from typing import Optional

import numpy as np
from psychopy import core, gui, sound, visual
from psychopy.hardware import keyboard

from mist import (
    # problem generation
    generate_problem,
    # infrastructure
    TriggerSender, DataWriter,
    PerformanceBar, DialWidget,
    # helpers
    collect_response, show_feedback, show_blank,
    show_instructions, show_exp_instructions,
    compute_adaptive_iti,
    # rest phase (unchanged)
    run_rest,
    # constants
    TRIGGERS,
    FEEDBACK_DURATION, ITI_BASE,
    ADAPTIVE_WINDOW, ADAPTIVE_STEP,
    LSL_STREAM_NAME, DATA_DIR, FULLSCREEN, SCREEN_SIZE,
    INSTRUCT_CTRL, INSTRUCT_END,
)

# ── Config ────────────────────────────────────────────────────────────────────

LEVEL = 4

N_CTRL_TRIALS  = 1   # control trials
N_EXP_TRIALS   = 35   # experimental trials

EXP_TIME_LIMIT = 5  # fixed countdown for every experimental trial (seconds)

REST_DURATION  = 10.0  # seconds

SKIP_REST     = True   # set True to jump straight to control
SKIP_CONTROL  = True   # set True to jump straight to experimental
SKIP_PRACTICE = False  # set True to skip practice before experimental

N_PRACTICE_TRIALS = 5  # practice trials (timed, with feedback, no perf bar)

ENABLE_WHITE_NOISE = True   # background white noise stressor for the whole MIST L5 sequence
WHITE_NOISE_VOLUME = 0.1    # 0-1
NOISE_SAMPLE_RATE  = 44100
# Generated as one continuous non-looped clip (PsychoPy's PTB backend does not
# reliably honor loops=-1 for array-based sounds), long enough to outlast even
# an adaptively-extended MIST L5 run; stopped explicitly when the phase ends.
NOISE_DURATION = 15 * 60  # seconds

# ── Background noise ─────────────────────────────────────────────────────────

def _output_sample_rate() -> int:
    """The rate PsychoPy's audio backend will actually output at.

    Generating the noise at any other rate makes PsychoPy resample the whole
    clip on load — an FFT over tens of millions of samples that allocates
    multi-GB complex buffers and crashes with ``std::bad_alloc``.
    """
    try:
        probe = sound.Sound(value=np.zeros(16, dtype=np.float32), stereo=True)
        rate = int(getattr(probe, "sampleRate", 0) or 0)
        if rate > 0:
            return rate
    except Exception:
        pass
    return NOISE_SAMPLE_RATE


def _start_white_noise() -> Optional[sound.Sound]:
    """Generate a long white-noise clip and play it once as a background stressor.

    Returns None (and logs) if audio can't be initialised, so a missing or
    broken sound device never aborts the experiment.
    """
    try:
        rate = _output_sample_rate()
        rng = np.random.default_rng()
        n_samples = int(NOISE_DURATION * rate)
        # Explicit (n, 2) stereo array at the output rate: no channel up-mix,
        # no resample, no giant FFT on load.
        samples = rng.uniform(-1.0, 1.0, size=(n_samples, 2)).astype(np.float32)
        noise = sound.Sound(value=samples, sampleRate=rate, stereo=True)
        noise.setVolume(WHITE_NOISE_VOLUME)
        noise.play()
        return noise
    except Exception:
        logging.exception("Could not start background white noise — continuing without it")
        return None

# ── Control ───────────────────────────────────────────────────────────────────

def run_control_l5(
    win:          visual.Window,
    sender:       TriggerSender,
    writer:       DataWriter,
    problem_bg:   visual.Rect,
    problem_stim: visual.TextStim,
    dial:         DialWidget,
    timer_bg:     visual.Rect,
    feedback_bg:  visual.Rect,
    feedback_stim: visual.TextStim,
    kb:           keyboard.Keyboard,
    level:        int,
) -> None:
    sender.send(TRIGGERS["block_start_control"])

    for trial_num in range(N_CTRL_TRIALS):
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
        correct  = bool(answer_str) and int(answer_str) == problem.answer
        answered = int(not timed_out and bool(answer_str))

        win.callOnFlip(sender._send_raw, TRIGGERS["feedback_onset"])
        show_feedback(win, correct, False, feedback_bg, feedback_stim, FEEDBACK_DURATION)

        writer.write_trial(
            block="control",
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


# ── Practice ─────────────────────────────────────────────────────────────────

INSTRUCT_PRACTICE = (
    "PRACTICE\n\n"
    "You will now solve a few problems with the countdown timer active.\n"
    "Select your answer on the dial and press ENTER before time runs out.\n\n"
    "Feedback will be shown after each trial.\n\n"
    "Press SPACE to begin."
)


def run_practice_l5(
    win:          visual.Window,
    sender:       TriggerSender,
    writer:       DataWriter,
    problem_bg:   visual.Rect,
    problem_stim: visual.TextStim,
    dial:         DialWidget,
    timer_bg:     visual.Rect,
    timer_stim:   visual.TextStim,
    feedback_bg:  visual.Rect,
    feedback_stim: visual.TextStim,
    kb:           keyboard.Keyboard,
    level:        int,
    time_limit:   float = EXP_TIME_LIMIT,
) -> None:
    """Timed practice trials with feedback. No performance bar, no data adaptation."""
    for trial_num in range(N_PRACTICE_TRIALS):
        problem = generate_problem(level)
        problem_stim.text = problem.expr_display + " = ?"

        show_blank(win, ITI_BASE)
        trial_start = datetime.datetime.now().isoformat(timespec="milliseconds")
        countdown = core.CountdownTimer(time_limit)

        win.callOnFlip(sender._send_raw, TRIGGERS["trial_onset"])
        answer_str, rt, timed_out = collect_response(
            win, problem_bg, problem_stim, dial,
            timer_bg=timer_bg, timer_stim=timer_stim,
            perf_bar=None, countdown=countdown, time_limit=time_limit,
            kb=kb,
        )

        trial_end = datetime.datetime.now().isoformat(timespec="milliseconds")
        sender.send(TRIGGERS["response"])
        correct  = (not timed_out) and bool(answer_str) and int(answer_str) == problem.answer
        answered = int(not timed_out and bool(answer_str))

        win.callOnFlip(sender._send_raw, TRIGGERS["feedback_onset"])
        show_feedback(win, correct, timed_out, feedback_bg, feedback_stim, FEEDBACK_DURATION)

        writer.write_trial(
            block="practice",
            trial=trial_num + 1,
            level=level,
            problem=problem.expr_display,
            correct_answer=problem.answer,
            participant_answer=answer_str,
            accuracy=int(correct),
            answered=answered,
            rt=round(rt if not timed_out else time_limit, 4),
            time_limit=time_limit,
            trial_start_time=trial_start,
            trial_end_time=trial_end,
        )


# ── Experimental ──────────────────────────────────────────────────────────────

def run_experimental_l5(
    win:          visual.Window,
    sender:       TriggerSender,
    writer:       DataWriter,
    problem_bg:   visual.Rect,
    problem_stim: visual.TextStim,
    dial:         DialWidget,
    timer_bg:     visual.Rect,
    timer_stim:   visual.TextStim,
    feedback_bg:  visual.Rect,
    feedback_stim: visual.TextStim,
    kb:           keyboard.Keyboard,
    level:        int,
    time_limit:   float = EXP_TIME_LIMIT,
) -> None:
    """Fixed time limit (adapts per-trial) for every L5 experimental trial.
    `time_limit` is the starting value — pass an individualized baseline-derived
    value here, or leave the EXP_TIME_LIMIT default for a fixed standalone run."""
    adaptive_buf: list[bool] = []
    rolling_acc:  deque[int] = deque(maxlen=10)
    perf_bar      = PerformanceBar(win)
    prev_rt: Optional[float] = None

    sender.send(TRIGGERS["block_start_exp"])

    for trial_num in range(N_EXP_TRIALS):
        problem = generate_problem(level)
        problem_stim.text = problem.expr_display + " = ?"

        iti = compute_adaptive_iti(prev_rt, time_limit)
        show_blank(win, iti)
        countdown = core.CountdownTimer(time_limit)
        trial_start = datetime.datetime.now().isoformat(timespec="milliseconds")

        win.callOnFlip(sender._send_raw, TRIGGERS["trial_onset"])
        answer_str, rt, timed_out = collect_response(
            win, problem_bg, problem_stim, dial,
            timer_bg=timer_bg, timer_stim=timer_stim,
            perf_bar=perf_bar, countdown=countdown, time_limit=time_limit,
            kb=kb,
        )

        trial_end = datetime.datetime.now().isoformat(timespec="milliseconds")
        sender.send(TRIGGERS["response"])
        correct  = (not timed_out) and bool(answer_str) and int(answer_str) == problem.answer
        answered = int(not timed_out and bool(answer_str))

        rolling_acc.append(int(correct))
        perf_bar.update(sum(rolling_acc) / len(rolling_acc))

        # Adaptive time limit — checked every ADAPTIVE_WINDOW trials
        adaptive_buf.append(correct)
        if len(adaptive_buf) >= ADAPTIVE_WINDOW:
            recent = adaptive_buf[-ADAPTIVE_WINDOW:]
            if all(recent):
                time_limit *= (1 - ADAPTIVE_STEP)
            elif not any(recent):
                time_limit *= (1 + ADAPTIVE_STEP)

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


# ── Entry point ───────────────────────────────────────────────────────────────

def _make_stimuli(win: visual.Window) -> dict:
    """Create all visual stimuli. Separated so both run_task and main() can share this."""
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
    rest_stim = visual.TextStim(
        win, text="", pos=[0, 0.15], height=0.07, color="white",
        wrapWidth=1.6, units="norm",
    )
    instruct_stim = visual.TextStim(
        win, text="", pos=[0, 0], height=0.06, color="white",
        wrapWidth=1.7, units="norm",
    )
    return dict(
        problem_bg=problem_bg, problem_stim=problem_stim, dial=dial,
        timer_bg=timer_bg, timer_stim=timer_stim,
        feedback_bg=feedback_bg, feedback_stim=feedback_stim,
        rest_stim=rest_stim, instruct_stim=instruct_stim,
    )


def _run_phases(
    win: visual.Window,
    kb: keyboard.Keyboard,
    sender,
    writer,
    s: dict,
    level: int,
    time_limit: float = EXP_TIME_LIMIT,
    skip_practice: bool = SKIP_PRACTICE,
) -> None:
    """Execute the MIST L5 phase sequence using pre-built stimuli."""
    if not SKIP_REST:
        s["timer_stim"].pos = [0, -0.25]
        run_rest(win, sender, s["rest_stim"], s["timer_stim"], duration=REST_DURATION)
        s["timer_stim"].pos = [-0.10, 0.08]

    if not SKIP_CONTROL:
        show_instructions(win, INSTRUCT_CTRL, s["instruct_stim"])
        run_control_l5(
            win, sender, writer,
            s["problem_bg"], s["problem_stim"], s["dial"],
            s["timer_bg"], s["feedback_bg"], s["feedback_stim"], kb,
            level,
        )

    if not skip_practice:
        show_instructions(win, INSTRUCT_PRACTICE, s["instruct_stim"])
        run_practice_l5(
            win, sender, writer,
            s["problem_bg"], s["problem_stim"], s["dial"],
            s["timer_bg"], s["timer_stim"],
            s["feedback_bg"], s["feedback_stim"], kb,
            level, time_limit,
        )

    show_exp_instructions(win, s["instruct_stim"])
    run_experimental_l5(
        win, sender, writer,
        s["problem_bg"], s["problem_stim"], s["dial"],
        s["timer_bg"], s["timer_stim"],
        s["feedback_bg"], s["feedback_stim"], kb,
        level, time_limit,
    )

    show_instructions(win, INSTRUCT_END, s["instruct_stim"])


def run_task(
    win: visual.Window,
    kb: keyboard.Keyboard,
    participant_id: str,
    session: str,
    level: int,
    time_limit: float = EXP_TIME_LIMIT,
    skip_practice: bool = SKIP_PRACTICE,
    sender: Optional[TriggerSender] = None,
) -> None:
    """Run the full MIST L5 sequence on an existing window. Does not close the window.

    If `sender` is not given, creates its own outlet (standalone-run behavior);
    pass an existing TriggerSender to reuse an already-open LSL outlet so it
    exists for the whole experiment session, not just this phase.

    `time_limit` is the individualized starting time limit (seconds) for the
    practice/experimental phases — pass a baseline-derived value, or leave the
    EXP_TIME_LIMIT default for a fixed standalone run.
    """
    if sender is None:
        sender = TriggerSender(LSL_STREAM_NAME)
    writer = DataWriter(participant_id, session)
    s = _make_stimuli(win)
    noise = _start_white_noise() if ENABLE_WHITE_NOISE else None
    try:
        _run_phases(win, kb, sender, writer, s, level, time_limit, skip_practice=skip_practice)
    except Exception:
        logging.exception("Unhandled error — MIST L5 aborted")
    finally:
        if noise is not None:
            noise.stop()
        writer.close()


def main() -> None:
    logging.basicConfig(level=logging.DEBUG, format="%(levelname)s: %(message)s")

    info = {"Participant ID": "", "Session": "1"}
    dlg  = gui.DlgFromDict(info, title="MIST — Level 5", order=["Participant ID", "Session"])
    if not dlg.OK:
        core.quit()

    participant_id = info["Participant ID"].strip() or "test"
    session        = info["Session"].strip()

    win = visual.Window(
        size=SCREEN_SIZE, fullscr=FULLSCREEN, color="grey",
        units="norm", monitor="testMonitor", screen=0,
    )
    win.mouseVisible = False
    kb = keyboard.Keyboard()

    try:
        run_task(win, kb, participant_id, session, level=LEVEL)
    finally:
        win.close()
        core.quit()


if __name__ == "__main__":
    main()
