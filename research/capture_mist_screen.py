"""
One-off screenshot of the MIST L5 experimental (stress-induction) trial
screen, built from the exact same PsychoPy stimuli/constants used by
mist.py/mist_l5.py (problem box, countdown timer, tri-color performance bar,
0-9 dial), but run windowed/non-blocking (no GUI dialog, no LSL, no keyboard
wait) purely to render and capture one representative frame.

Run with the project's psychopy venv:
    .venv/Scripts/python.exe research/capture_mist_screen.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from psychopy import visual

from mist import generate_problem, PerformanceBar, DialWidget, TARGET_ACCURACY

OUT_PATH = Path(__file__).resolve().parent / "output" / "mist_experimental_screen.png"

win = visual.Window(
    size=[1600, 1000],
    fullscr=False,
    color="grey",
    units="norm",
    allowGUI=False,
)
win.mouseVisible = False

problem_bg = visual.Rect(
    win, width=0.72, height=0.18, pos=[-0.10, 0.36],
    fillColor="white", lineColor=None, units="norm",
)
problem = generate_problem(5)  # MIST L5 = max-difficulty problems
problem_stim = visual.TextStim(
    win, text=problem.expr_display, pos=[-0.10, 0.36], height=0.10,
    color="black", bold=True, units="norm",
)

dial = DialWidget(win)
dial.set_selection(4)  # show one digit mid-selection, as during a real trial

timer_bg = visual.Rect(
    win, width=0.22, height=0.09, pos=[-0.10, 0.08],
    fillColor="black", lineColor=None, units="norm",
)
timer_stim = visual.TextStim(
    win, text="00:03", pos=[-0.10, 0.08], height=0.065,
    color="yellow", bold=True, units="norm",
)

perf_bar = PerformanceBar(win)
perf_bar.update(0.62)  # participant currently just above the red/white zone boundary

instruct_stim = visual.TextStim(
    win, text="Stress block in progress -- answer as many problems as you can.",
    pos=[0, -0.42], height=0.045, color="white", units="norm", wrapWidth=1.6,
)

problem_bg.draw()
problem_stim.draw()
dial.draw()
timer_bg.draw()
timer_stim.draw()
perf_bar.draw()
instruct_stim.draw()
win.flip()

win.getMovieFrame()
win.saveMovieFrames(str(OUT_PATH))

win.close()
print(f"Saved {OUT_PATH}")
