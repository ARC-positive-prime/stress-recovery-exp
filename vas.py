"""
Visual Analogue Scale (VAS) stress rating.

Three questions, each a click-anywhere-on-a-0-100-line + Confirm screen,
shown back to back: "Right now, how stressed do you feel?", "...tense...",
and "...calm..." (calm is reverse-scored -- a high calm rating means *low*
stress, so `reverse_scored` is recorded per row for downstream analysis to
invert rather than assuming higher-is-always-more-stressed). Used by
experiment.py at three timepoints: before MIST, immediately after MIST, and
after the recovery period.

Imports shared infrastructure (TriggerSender) from mist.py.
"""

from __future__ import annotations

import csv
import datetime
import logging
import os
from typing import Optional

from psychopy import core, event, visual

from mist import TriggerSender, DATA_DIR

# ── Config ────────────────────────────────────────────────────────────────────

TRIGGERS = {
    "vas_onset":    60,
    "vas_response": 61,
}
LSL_STREAM_NAME = "VAS_Markers"

# (measure, prompt_text, reverse_scored) -- shown in this order at every timepoint.
QUESTIONS = [
    ("stressed", "Right now, how stressed do you feel?", False),
    ("tense",    "Right now, how tense do you feel?", False),
    ("calm",     "Right now, how calm do you feel?", True),
]

# ── Data writer ───────────────────────────────────────────────────────────────

class VASDataWriter:
    FIELDS = ["participant_id", "session", "timepoint", "measure", "reverse_scored", "rating", "rt", "timestamp"]

    def __init__(self, participant_id: str, session: str):
        os.makedirs(DATA_DIR, exist_ok=True)
        ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        fname = os.path.join(DATA_DIR, f"VAS_{participant_id}_ses{session}_{ts}.csv")
        self._file = open(fname, "w", newline="", encoding="utf-8")
        self._writer = csv.DictWriter(self._file, fieldnames=self.FIELDS)
        self._writer.writeheader()
        self._pid = participant_id
        self._ses = session

    def write_rating(self, timepoint: str, measure: str, reverse_scored: bool, rating: float, rt: float) -> None:
        self._writer.writerow({
            "participant_id": self._pid,
            "session": self._ses,
            "timepoint": timepoint,
            "measure": measure,
            "reverse_scored": reverse_scored,
            "rating": rating,
            "rt": round(rt, 4),
            "timestamp": datetime.datetime.now().isoformat(timespec="milliseconds"),
        })
        self._file.flush()

    def close(self) -> None:
        self._file.close()


# ── Stimuli ───────────────────────────────────────────────────────────────────

def _make_stimuli(win: visual.Window, prompt_text: str, label_left: str, label_right: str) -> dict:
    prompt_stim = visual.TextStim(
        win, text=prompt_text, pos=[0, 0.35], height=0.07,
        color="white", bold=True, wrapWidth=1.6, units="norm",
    )
    slider = visual.Slider(
        win,
        ticks=(0, 100),
        granularity=1,
        style="rating",
        size=(1.4, 0.05),
        pos=(0, 0.05),
        labels=(label_left, label_right),
        color="white",
        fillColor="orange",
        markerColor="orange",
        lineColor="white",
        units="norm",
    )
    confirm_bg = visual.Rect(
        win, width=0.30, height=0.12, pos=[0, -0.35],
        fillColor="grey", lineColor="white", units="norm",
    )
    confirm_text = visual.TextStim(
        win, text="Confirm", pos=[0, -0.35], height=0.06,
        color="white", bold=True, units="norm",
    )
    return dict(
        prompt_stim=prompt_stim, slider=slider,
        confirm_bg=confirm_bg, confirm_text=confirm_text,
    )


# ── Response collection ───────────────────────────────────────────────────────

def _collect_rating(
    win: visual.Window,
    prompt_stim: visual.TextStim,
    slider: visual.Slider,
    confirm_bg: visual.Rect,
    confirm_text: visual.TextStim,
) -> tuple[float, float]:
    """Draw the VAS until a value is selected and Confirm is clicked.
    Returns (rating, rt_seconds)."""
    win.mouseVisible = True
    mouse = event.Mouse(win=win)
    mouse.clickReset()
    response_clock = core.Clock()
    confirm_was_down = False

    try:
        while True:
            prompt_stim.draw()
            slider.draw()

            has_rating = slider.getRating() is not None
            confirm_bg.fillColor = "darkgrey" if has_rating else "grey"
            confirm_bg.draw()
            confirm_text.draw()
            win.flip()

            buttons = mouse.getPressed()
            confirm_down = bool(buttons[0])
            if confirm_down and not confirm_was_down and has_rating:
                if confirm_bg.contains(mouse):
                    rating = slider.getRating()
                    rt = response_clock.getTime()
                    return float(rating), rt
            confirm_was_down = confirm_down

            if event.getKeys(["escape"]):
                core.quit()
    finally:
        win.mouseVisible = False


# ── Entry point ───────────────────────────────────────────────────────────────

def run_task(
    win: visual.Window,
    kb,
    participant_id: str,
    session: str,
    timepoint: str,
    writer: VASDataWriter,
    sender: Optional[TriggerSender] = None,
) -> dict[str, float]:
    """Show the stressed/tense/calm VAS screens back to back and log each
    result. Does not close the window.

    If `sender` is not given, creates its own outlet (standalone-run behavior);
    pass an existing TriggerSender to reuse an already-open LSL outlet.

    Returns {measure: rating} for all three questions.
    """
    if sender is None:
        sender = TriggerSender(LSL_STREAM_NAME)

    ratings = {}
    for measure, prompt_text, reverse_scored in QUESTIONS:
        kb.clearEvents()

        label_left = f"Not at all {measure}"
        label_right = f"Extremely {measure}"
        s = _make_stimuli(win, prompt_text, label_left, label_right)
        win.callOnFlip(sender._send_raw, TRIGGERS["vas_onset"])
        rating, rt = _collect_rating(
            win, s["prompt_stim"], s["slider"], s["confirm_bg"], s["confirm_text"],
        )
        sender.send(TRIGGERS["vas_response"])

        writer.write_rating(timepoint, measure, reverse_scored, rating, rt)
        logging.info("VAS [%s/%s]: rating=%.0f rt=%.2fs", timepoint, measure, rating, rt)
        ratings[measure] = rating

    kb.clearEvents()
    return ratings
