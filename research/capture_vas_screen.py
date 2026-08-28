"""
Screenshots of the VAS screens (prompt + slider + Confirm button) for all
three questions (stressed/tense/calm), built from the exact same PsychoPy
stimuli/constants used by vas.py, but run windowed/non-blocking (no LSL, no
mouse-wait loop) purely to render and capture one frame per question with
the slider set at an example rating.

Run with the project's psychopy venv:
    .venv/Scripts/python.exe research/capture_vas_screen.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from psychopy import visual

from vas import QUESTIONS, _make_stimuli

OUTPUT_DIR = Path(__file__).resolve().parent / "output"

win = visual.Window(
    size=[1600, 1000],
    fullscr=False,
    color="grey",
    units="norm",
    allowGUI=False,
)
win.mouseVisible = False

for measure, prompt_text, _reverse_scored in QUESTIONS:
    s = _make_stimuli(win, prompt_text, f"Not at all {measure}", f"Extremely {measure}")
    s["slider"].markerPos = 62  # example rating, so the marker/Confirm-enabled state is visible

    s["prompt_stim"].draw()
    s["slider"].draw()
    s["confirm_bg"].fillColor = "darkgrey"  # rating present -> Confirm enabled, matches _collect_rating's logic
    s["confirm_bg"].draw()
    s["confirm_text"].draw()
    win.flip()

    win.getMovieFrame()
    filename = f"vas_screen_{measure}.png"
    win.saveMovieFrames(str(OUTPUT_DIR / filename))
    print(f"Saved {OUTPUT_DIR / filename}")

win.close()
