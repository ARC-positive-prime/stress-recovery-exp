"""
Image Viewing Task — PsychoPy implementation
Presents emotional images for a fixed viewing phase, followed by a blank rest screen.
Supports positive (EmoSet-118K), negative (EmoSet-118K), and neutral (GAPED) image sets.

Phases:
  1. Image viewing  — 5 min  (evenly sampled across categories, random order)
  2. Blank rest     — 8 min  (plain grey screen)

EEG markers sent via Lab Streaming Layer (pylsl) when available.
"""

from __future__ import annotations

import csv
import datetime
import hashlib
import logging
import os
import random
from pathlib import Path
from typing import Optional

from psychopy import core, event, gui, visual

# ---------------------------------------------------------------------------
# Configuration — adjust before running
# ---------------------------------------------------------------------------

# Set to "positive" or "negative" or "neutral" to select the image set
IMAGE_SET = "positive"

_IMAGE_SETS = {
    "positive": {
        "base_dir":   Path(r"C:\Users\ARCLP\Documents\Image dataset\EmoSet-118K\image\positive"),
        "categories": ["amusement", "awe", "contentment", "excitement"],
    },
    "negative": {
        "base_dir":   Path(r"C:\Users\ARCLP\Documents\Image dataset\EmoSet-118K\image\negative"),
        "categories": ["anger", "disgust", "fear", "sadness"],
    },
    "neutral": {
        # Combined pool: GAPED/N (89 usable images) + manually-curated OASIS
        # neutral subset (96 images) — see doc/neutral_image_supplementation.md.
        # Pooled evenly across the two sources by the existing category logic.
        "base_dir":   None,
        "categories": {
            "gaped": Path(r"C:\Users\ARCLP\Documents\Image dataset\GAPED\N"),
            "oasis": Path(r"C:\Users\ARCLP\Documents\Image dataset\OASIS_database_2016\images_neutral_filtered_manual_filtered"),
        },
    },
    "sham": {
        # Block/mosaic-scrambled images pooled evenly from positive/negative/neutral.
        # Generate with generate_sham_images.py before selecting this condition.
        "base_dir":   Path("sham_images"),
        "categories": ["positive", "negative", "neutral"],
    },
}

IMAGE_BASE_DIR = _IMAGE_SETS[IMAGE_SET]["base_dir"]
CATEGORIES     = _IMAGE_SETS[IMAGE_SET]["categories"]

IMAGE_DURATION  = 2.5   # seconds each image is shown
ISI_DURATION    = 0.0   # seconds blank screen between images

VIEWING_PHASE_DURATION = 5 * 60   # 5 minutes in seconds

# Fixed seed for selecting *which* images make up the sequence — every
# participant is shown the same set of images. Do not change once data
# collection has started, or the set will shift for later participants.
IMAGE_SELECTION_SEED = 20240101

# Accepted image extensions
IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".bmp", ".tif", ".tiff"}

LSL_STREAM_NAME = "ImageTask_Markers"
DATA_DIR        = "data"

FULLSCREEN  = True
SCREEN_SIZE = [3840, 2400]

# ---------------------------------------------------------------------------
# EEG trigger codes
# ---------------------------------------------------------------------------

TRIGGERS = {
    "phase_start_viewing": 50,
    "image_onset":         51,
    "image_offset":        52,
    "task_end":            99,
}

# ---------------------------------------------------------------------------
# LSL trigger sender (gracefully disabled when pylsl is absent)
# ---------------------------------------------------------------------------

class TriggerSender:
    def __init__(self) -> None:
        try:
            from pylsl import StreamInfo, StreamOutlet
            info = StreamInfo(LSL_STREAM_NAME, "Markers", 1, 0, "int32", LSL_STREAM_NAME)
            self._outlet = StreamOutlet(info)
            logging.info("LSL outlet created: %s", LSL_STREAM_NAME)
        except Exception as exc:
            self._outlet = None
            logging.warning("LSL unavailable (%s) — triggers will not be sent.", exc)

    def send(self, code: int) -> None:
        if self._outlet is not None:
            self._outlet.push_sample([code])


# ---------------------------------------------------------------------------
# CSV data writer
# ---------------------------------------------------------------------------

FIELDS = [
    "participant_id", "session", "image_set",
    "trial", "category", "image_file",
    "onset_time", "offset_time",
]


class DataWriter:
    def __init__(self, participant_id: str, session: str) -> None:
        self.participant_id = participant_id
        self.session = session
        os.makedirs(DATA_DIR, exist_ok=True)
        ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        path = os.path.join(DATA_DIR, f"ImageViewing_{participant_id}_ses{session}_{ts}.csv")
        self._fh = open(path, "w", newline="", encoding="utf-8")
        self._writer = csv.DictWriter(self._fh, fieldnames=FIELDS)
        self._writer.writeheader()
        self._fh.flush()
        logging.info("Data file: %s", path)

    def write(self, row: dict) -> None:
        self._writer.writerow(row)
        self._fh.flush()

    def close(self) -> None:
        self._fh.close()


# ---------------------------------------------------------------------------
# Image pool helpers
# ---------------------------------------------------------------------------

def _collect_images(
    base_dir: Path | None,
    categories: list[str] | dict[str, Path] | None,
) -> dict[str, list[Path]]:
    """Return a dict mapping category → sorted list of image paths.

    - categories is None: base_dir is treated as a flat folder (no subdirs).
    - categories is a list[str]: each is a subfolder name under base_dir.
    - categories is a dict[str, Path]: each value is an independent, already-
      absolute directory (used to pool sources that live outside a shared
      base_dir, e.g. combining GAPED and OASIS folders under one "neutral"
      condition).
    """
    pool: dict[str, list[Path]] = {}
    if categories is None:
        images = sorted(
            p for p in base_dir.iterdir()
            if p.is_file() and p.suffix.lower() in IMAGE_EXTENSIONS
        )
        if not images:
            raise ValueError(f"No images found in {base_dir}")
        pool["_flat"] = images
        logging.info("Flat folder '%s': %d images found.", base_dir, len(images))
    elif isinstance(categories, dict):
        for name, cat_dir in categories.items():
            if not cat_dir.is_dir():
                raise FileNotFoundError(f"Category directory not found: {cat_dir}")
            images = sorted(
                p for p in cat_dir.iterdir()
                if p.is_file() and p.suffix.lower() in IMAGE_EXTENSIONS
            )
            if not images:
                raise ValueError(f"No images found in {cat_dir}")
            pool[name] = images
            logging.info("Category '%s' (%s): %d images found.", name, cat_dir, len(images))
    else:
        for cat in categories:
            cat_dir = base_dir / cat
            if not cat_dir.is_dir():
                raise FileNotFoundError(f"Category directory not found: {cat_dir}")
            images = sorted(
                p for p in cat_dir.iterdir()
                if p.suffix.lower() in IMAGE_EXTENSIONS
            )
            if not images:
                raise ValueError(f"No images found in {cat_dir}")
            pool[cat] = images
            logging.info("Category '%s': %d images found.", cat, len(images))
    return pool


def _build_fixed_sequence(
    pool: dict[str, list[Path]],
    image_duration: float,
    isi_duration: float,
    total_duration: float,
) -> list[tuple[str, Path]]:
    """
    Build the deterministic *set* of (category, path) trials that every
    participant will see, drawing equally from each category.

    Uses a fixed seed (IMAGE_SELECTION_SEED) — independent of the global
    `random` module state and of participant identity — so the selection
    (including which images get reused if the pool is smaller than needed)
    is identical across participants and across runs. Order is intentionally
    NOT randomised here; see `_order_for_participant`.
    """
    rng = random.Random(IMAGE_SELECTION_SEED)
    trial_duration = image_duration + isi_duration
    n_trials_needed = int(total_duration / trial_duration) + 2  # slight over-estimate

    # How many per category per "round"?
    n_per_cat = max(1, n_trials_needed // len(pool))

    sequence: list[tuple[str, Path]] = []
    # Keep per-category shuffled iterators so we never repeat until exhausted
    remaining: dict[str, list[Path]] = {cat: [] for cat in pool}

    def _refill(cat: str) -> None:
        items = list(pool[cat])
        rng.shuffle(items)
        remaining[cat].extend(items)

    while len(sequence) < n_trials_needed:
        # Build one "round": n_per_cat images from each category
        for cat in pool:
            for _ in range(n_per_cat):
                if not remaining[cat]:
                    _refill(cat)
                sequence.append((cat, remaining[cat].pop()))

    return sequence


def _participant_seed(participant_id: str) -> int:
    """
    Deterministic seed derived from participant_id. Uses SHA-256 rather than
    Python's built-in hash() because str hashing is salted per-process by
    default — the same participant_id would otherwise yield a different seed
    (and thus a different image order) on every run.
    """
    digest = hashlib.sha256(participant_id.encode("utf-8")).hexdigest()
    return int(digest, 16) % (2**32)


def _order_for_participant(
    sequence: list[tuple[str, Path]],
    participant_id: str,
) -> list[tuple[str, Path]]:
    """Shuffle the fixed sequence into a participant-specific but reproducible order."""
    rng = random.Random(_participant_seed(participant_id))
    ordered = list(sequence)
    rng.shuffle(ordered)
    return ordered


# ---------------------------------------------------------------------------
# Screen helpers
# ---------------------------------------------------------------------------

def _show_text_and_wait(
    win: visual.Window,
    text: str,
    wait_key: str = "space",
) -> None:
    stim = visual.TextStim(
        win, text=text, height=0.07, color="white",
        wrapWidth=1.6, alignText="center", units="norm",
    )
    while True:
        stim.draw()
        win.flip()
        keys = event.getKeys(keyList=[wait_key, "escape"])
        if "escape" in keys:
            win.close()
            core.quit()
        if wait_key in keys:
            break


def _blank_flip(win: visual.Window) -> None:
    """Draw nothing and flip (shows background colour)."""
    win.flip()


# ---------------------------------------------------------------------------
# Main task phases
# ---------------------------------------------------------------------------

def run_viewing_phase(
    win: visual.Window,
    sender: TriggerSender,
    sequence: list[tuple[str, Path]],
    writer: DataWriter,
    image_set: str,
) -> None:
    """
    Show images one by one until VIEWING_PHASE_DURATION seconds have elapsed.
    Each image is displayed for IMAGE_DURATION seconds, then a blank ISI.
    """
    image_stim = visual.ImageStim(win, image=None, units="norm", size=(2.0, 2.0))

    sender.send(TRIGGERS["phase_start_viewing"])
    phase_clock = core.Clock()

    for trial_num, (cat, img_path) in enumerate(sequence, start=1):
        elapsed = phase_clock.getTime()
        if elapsed >= VIEWING_PHASE_DURATION:
            break

        # --- Load & scale image to fill screen while keeping aspect ratio ---
        image_stim.setImage(str(img_path))
        # Fit inside the normalised viewport (2×2 units = full window)
        # PsychoPy's ImageStim with size=(2,2) and units='norm' fills the screen;
        # we rely on the window's aspect ratio to avoid distortion via 'contain'.
        # Actually use the image's native ratio to letterbox/pillarbox correctly.
        try:
            from PIL import Image as PILImage
            with PILImage.open(img_path) as pil_img:
                iw, ih = pil_img.size
        except Exception:
            iw, ih = 1, 1  # fallback: let PsychoPy decide

        win_w, win_h = SCREEN_SIZE
        img_aspect = iw / ih
        win_aspect = win_w / win_h

        if img_aspect > win_aspect:
            # image wider than window → fit width
            draw_w = 2.0
            draw_h = 2.0 / img_aspect * win_aspect
        else:
            # image taller than window → fit height
            draw_h = 2.0
            draw_w = 2.0 * img_aspect / win_aspect

        image_stim.size = (draw_w, draw_h)

        # --- Image onset ---
        sender.send(TRIGGERS["image_onset"])
        onset_time = datetime.datetime.now().isoformat(timespec="milliseconds")
        img_clock = core.Clock()
        while img_clock.getTime() < IMAGE_DURATION:
            image_stim.draw()
            win.flip()
            if event.getKeys(["escape"]):
                win.close()
                core.quit()

        # --- Image offset / ISI ---
        sender.send(TRIGGERS["image_offset"])
        offset_time = datetime.datetime.now().isoformat(timespec="milliseconds")
        writer.write({
            "participant_id": writer.participant_id,
            "session":        writer.session,
            "image_set":      image_set,
            "trial":          trial_num,
            "category":       cat,
            "image_file":     img_path.name,
            "onset_time":     onset_time,
            "offset_time":    offset_time,
        })
        isi_clock = core.Clock()
        while isi_clock.getTime() < ISI_DURATION:
            _blank_flip(win)
            if event.getKeys(["escape"]):
                win.close()
                core.quit()

    # Drain any remaining time in the phase (shouldn't normally be needed)
    while phase_clock.getTime() < VIEWING_PHASE_DURATION:
        _blank_flip(win)
        if event.getKeys(["escape"]):
            win.close()
            core.quit()



# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def run_task(
    win: visual.Window,
    participant_id: str,
    session: str,
    image_set: str = IMAGE_SET,
    sender: Optional["TriggerSender"] = None,
) -> None:
    """Run the image viewing + rest phases on an existing window. Does not close the window.

    If `sender` is not given, creates its own outlet (standalone-run behavior);
    pass an existing TriggerSender to reuse an already-open LSL outlet so it
    exists for the whole experiment session, not just this phase.
    """
    cfg            = _IMAGE_SETS[image_set]
    pool           = _collect_images(cfg["base_dir"], cfg["categories"])
    fixed_sequence = _build_fixed_sequence(pool, IMAGE_DURATION, ISI_DURATION, VIEWING_PHASE_DURATION)
    sequence       = _order_for_participant(fixed_sequence, participant_id)
    logging.info(
        "Image sequence: %d images, set=%s (%.1f s budget), participant-ordered.",
        len(sequence), image_set, VIEWING_PHASE_DURATION,
    )
    if sender is None:
        sender = TriggerSender()
    writer = DataWriter(participant_id, session)
    try:
        _show_text_and_wait(
            win,
            "You will now view a series of images.\n\n"
            "Simply look at each image as it appears.\n\n"
            "Press SPACE to begin.",
        )
        run_viewing_phase(win, sender, sequence, writer, image_set)
    finally:
        writer.close()


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")

    # --- Participant dialog ---
    info = {"Participant ID": "", "Session": "1"}
    dlg = gui.DlgFromDict(info, title="Positive Image Task", order=["Participant ID", "Session"])
    if not dlg.OK:
        core.quit()

    participant_id = str(info["Participant ID"]).strip() or "unknown"
    session = str(info["Session"]).strip()
    logging.info("Participant: %s  Session: %s", participant_id, session)

    # --- Load image pool ---
    pool = _collect_images(IMAGE_BASE_DIR, CATEGORIES)
    fixed_sequence = _build_fixed_sequence(pool, IMAGE_DURATION, ISI_DURATION, VIEWING_PHASE_DURATION)
    sequence = _order_for_participant(fixed_sequence, participant_id)
    logging.info(
        "Sequence built: %d images total (%.1f s budget, %.1f s per trial).",
        len(sequence),
        VIEWING_PHASE_DURATION,
        IMAGE_DURATION + ISI_DURATION,
    )

    # --- Window ---
    win = visual.Window(
        size=SCREEN_SIZE,
        fullscr=FULLSCREEN,
        color="grey",
        units="norm",
        allowGUI=False,
    )
    win.mouseVisible = False

    sender = TriggerSender()
    writer = DataWriter(participant_id, session)

    try:
        # --- Instructions ---
        _show_text_and_wait(
            win,
            "You will now view a series of images.\n\n"
            "Simply look at each image as it appears.\n\n"
            "Press SPACE to begin.",
        )

        # --- Image viewing ---
        run_viewing_phase(win, sender, sequence, writer, IMAGE_SET)

        # --- End ---
        _show_text_and_wait(
            win,
            "This part is complete.\n\nPlease wait for the experimenter.",
            wait_key="space",
        )
    finally:
        writer.close()

    win.close()
    core.quit()


if __name__ == "__main__":
    main()
