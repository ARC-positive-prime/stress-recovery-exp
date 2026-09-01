"""
Render one representative frame per experiment phase into doc/screenshots/,
for the "Protocol walkthrough" section of the README.

Each frame is built from the *same* PsychoPy stimuli/constants the real
modules use (mist.py, task_switch.py, vas.py, image_viewing.py,
experiment.py), but drawn windowed and non-blocking — no GUI dialog, no
LSL, no keyboard/mouse wait — so this is safe to run on any machine with
the project venv and never touches participant data.

Run:
    uv run python doc/capture_phase_screens.py
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from psychopy import visual

OUT = Path(__file__).resolve().parent / "screenshots"
OUT.mkdir(exist_ok=True)

WIN_SIZE = [1600, 1000]


def _new_win() -> visual.Window:
    win = visual.Window(
        size=WIN_SIZE, fullscr=False, color="grey", units="norm", allowGUI=False,
    )
    win.mouseVisible = False
    return win


def _save(win: visual.Window, name: str) -> None:
    win.getMovieFrame()
    win.saveMovieFrames(str(OUT / name))
    print(f"Saved {OUT / name}")


def _text_frame(name: str, text: str) -> None:
    win = _new_win()
    visual.TextStim(
        win, text=text, height=0.07, color="white",
        wrapWidth=1.6, alignText="center", units="norm",
    ).draw()
    win.flip()
    _save(win, name)
    win.close()


# ── 1. Start / confirmation screen (experiment.py, blinded) ───────────────────
_text_frame(
    "01_start_confirmation.png",
    "Participant P001 — session 1 of 4\n\n"
    "Press SPACE to begin, or ESCAPE to abort.",
)

# ── 2. Fixation cross (shown between every phase) ─────────────────────────────
def _fixation() -> None:
    win = _new_win()
    visual.TextStim(win, text="+", height=0.12, color="white", bold=True, units="norm").draw()
    win.flip()
    _save(win, "02_fixation.png")
    win.close()


_fixation()

# ── 3. Blank baseline / recovery ────────────────────────────────────────────
def _blank() -> None:
    win = _new_win()
    win.flip()  # background colour only, exactly as _blank_screen() shows it
    _save(win, "03_blank.png")
    win.close()


_blank()

# ── 4. VAS stress rating (vas.py) ──────────────────────────────────────────
def _vas() -> None:
    from vas import _make_stimuli

    win = _new_win()
    s = _make_stimuli(
        win, "Right now, how stressed do you feel?",
        "Not at all stressed", "Extremely stressed",
    )
    s["slider"].markerPos = 62
    s["prompt_stim"].draw()
    s["slider"].draw()
    s["confirm_bg"].fillColor = "darkgrey"  # rating present -> Confirm enabled
    s["confirm_bg"].draw()
    s["confirm_text"].draw()
    win.flip()
    _save(win, "04_vas.png")
    win.close()


_vas()

# ── 5. MIST L5 stress-induction trial (mist.py / mist_l5.py) ────────────────
def _mist() -> None:
    from mist import generate_problem, PerformanceBar, DialWidget

    win = _new_win()
    problem_bg = visual.Rect(
        win, width=0.72, height=0.18, pos=[-0.10, 0.36],
        fillColor="white", lineColor=None, units="norm",
    )
    problem = generate_problem(5)
    problem_stim = visual.TextStim(
        win, text=problem.expr_display, pos=[-0.10, 0.36], height=0.10,
        color="black", bold=True, units="norm",
    )
    dial = DialWidget(win)
    dial.set_selection(4)
    timer_bg = visual.Rect(
        win, width=0.22, height=0.09, pos=[-0.10, 0.08],
        fillColor="black", lineColor=None, units="norm",
    )
    timer_stim = visual.TextStim(
        win, text="00:03", pos=[-0.10, 0.08], height=0.065,
        color="yellow", bold=True, units="norm",
    )
    perf_bar = PerformanceBar(win)
    perf_bar.update(0.62)
    instruct_stim = visual.TextStim(
        win, text="Stress block in progress -- answer as many problems as you can.",
        pos=[0, -0.42], height=0.045, color="white", units="norm", wrapWidth=1.6,
    )
    for st in (problem_bg, problem_stim, dial, timer_bg, timer_stim, perf_bar, instruct_stim):
        st.draw()
    win.flip()
    _save(win, "05_mist.png")
    win.close()


_mist()

# ── 6. Task-switch target screen (task_switch.py) ──────────────────────────
def _taskswitch() -> None:
    from task_switch import CUE_COLOR, _REMINDER

    win = _new_win()
    cue = visual.TextStim(win, text="PARITY ?", pos=[0, 0.28], height=0.09, bold=True, units="norm")
    cue.color = CUE_COLOR
    digit = visual.TextStim(win, text="7", pos=[0, 0], height=0.22, color="white", bold=True, units="norm")
    reminder = visual.TextStim(
        win, text=_REMINDER, pos=[0, -0.82], height=0.055,
        color=[0.55, 0.55, 0.55], units="norm",
    )
    for st in (cue, digit, reminder):
        st.draw()
    win.flip()
    _save(win, "06_taskswitch.png")
    win.close()


_taskswitch()

# ── 7. Image-viewing phase (image_viewing.py) ─────────────────────────────
def _image_viewing() -> None:
    # Instruction screen
    _text_frame(
        "07a_image_viewing_instructions.png",
        "You will now view a series of images.\n\n"
        "Simply look at each image as it appears.\n\n"
        "Press SPACE to begin.",
    )
    # A representative image frame. Uses a phase-scrambled ("sham") image so
    # this screenshot carries no licensed stimulus content.
    sham = sorted((Path(__file__).resolve().parent.parent / "sham_images" / "neutral").glob("*.png"))
    win = _new_win()
    if sham:
        visual.ImageStim(win, image=str(sham[0]), units="norm", size=(2.0, 2.0)).draw()
    else:
        visual.TextStim(win, text="[ full-screen image ]", color="white", units="norm").draw()
    win.flip()
    _save(win, "07b_image_viewing_stimulus.png")
    win.close()


_image_viewing()

# ── 8. Completion screen (experiment.py) ─────────────────────────────────────
_text_frame(
    "08_completion.png",
    "The experiment is complete.\n\nThank you!\n\n"
    "Please wait for the experimenter.",
)

print("\nAll phase screenshots written to", OUT)
