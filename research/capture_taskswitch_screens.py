"""
Screenshots of the task-switch "target" screen (cue + digit + response
reminder, the state shown while awaiting a response) for the parity and
magnitude cue conditions, built from the exact same PsychoPy stimuli/
constants used by task_switch.py, but run windowed/non-blocking (no GUI
dialog, no LSL, no keyboard wait) purely to render and capture one frame
per task.

Run with the project's psychopy venv:
    .venv/Scripts/python.exe research/capture_taskswitch_screens.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from psychopy import visual

from task_switch import CUE_COLOR, _REMINDER

OUTPUT_DIR = Path(__file__).resolve().parent / "output"

win = visual.Window(
    size=[1600, 1000],
    fullscr=False,
    color="grey",
    units="norm",
    allowGUI=False,
)
win.mouseVisible = False

cue_stim = visual.TextStim(win, text="", pos=[0, 0.28], height=0.09, bold=True, units="norm")
digit_stim = visual.TextStim(win, text="", pos=[0, 0], height=0.22, color="white", bold=True, units="norm")
reminder_stim = visual.TextStim(
    win, text=_REMINDER, pos=[0, -0.82],
    height=0.055, color=[0.55, 0.55, 0.55], units="norm",
)

SCREENS = [
    ("parity", "PARITY ?", "7", "mist_taskswitch_parity_screen.png"),
    ("magnitude", "MAGNITUDE ?", "8", "mist_taskswitch_magnitude_screen.png"),
]

for name, cue_text, digit_text, filename in SCREENS:
    cue_stim.text = cue_text
    cue_stim.color = CUE_COLOR
    digit_stim.text = digit_text

    cue_stim.draw()
    digit_stim.draw()
    reminder_stim.draw()
    win.flip()

    win.getMovieFrame()
    win.saveMovieFrames(str(OUTPUT_DIR / filename))
    print(f"Saved {OUTPUT_DIR / filename}")

win.close()
