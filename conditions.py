"""
Randomised, per-participant image-condition assignment for the 4-session
protocol (one condition per session: positive / negative / neutral / sham).

The order is drawn once per participant, on their first session, and
persisted to data/metadata/condition_assignments.json — it is never
re-drawn. experiment.py uses next_pending() to pick the condition for each
new session without anyone having to hand-edit source or track order
off-line, and record_completion() on a successfully finished run to both
mark it done and append to the existing data/metadata/participant_conditions.json
(kept in its original flat-record shape for research/loader.py).
"""

from __future__ import annotations

import datetime
import json
import random
from pathlib import Path
from typing import Optional

from config import DATA_DIR

CONDITIONS = ("positive", "negative", "neutral", "sham")

_METADATA_DIR = DATA_DIR / "metadata"
_ASSIGNMENTS_PATH = _METADATA_DIR / "condition_assignments.json"
_CONDITIONS_JSON_PATH = _METADATA_DIR / "participant_conditions.json"


def _load_assignments() -> dict:
    if _ASSIGNMENTS_PATH.exists():
        with open(_ASSIGNMENTS_PATH, encoding="utf-8") as f:
            return json.load(f)
    return {}


def _save_assignments(data: dict) -> None:
    _METADATA_DIR.mkdir(parents=True, exist_ok=True)
    with open(_ASSIGNMENTS_PATH, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)


def assign_order(participant_id: str) -> list[str]:
    """Return this participant's condition order, drawing and persisting a
    fresh randomised order on first call. Reproducible: seeded from the
    participant ID, so re-derivation always matches what was saved."""
    data = _load_assignments()
    if participant_id in data:
        return data[participant_id]["order"]

    order = list(CONDITIONS)
    random.Random(participant_id).shuffle(order)
    data[participant_id] = {
        "order": order,
        "assigned_at": datetime.datetime.now().isoformat(timespec="seconds"),
        "completed": [],
    }
    _save_assignments(data)
    return order


def completed_conditions(participant_id: str) -> list[dict]:
    data = _load_assignments()
    return data.get(participant_id, {}).get("completed", [])


def next_pending(participant_id: str) -> Optional[str]:
    """The next condition this participant hasn't completed, or None if all
    4 are done."""
    order = assign_order(participant_id)
    done = {c["condition"] for c in completed_conditions(participant_id)}
    for condition in order:
        if condition not in done:
            return condition
    return None


def next_session_number(participant_id: str) -> int:
    return len(completed_conditions(participant_id)) + 1


def record_completion(participant_id: str, session: str, condition: str, source_file: str) -> None:
    """Mark `condition` complete for this participant, and append to the
    existing data/metadata/participant_conditions.json for research/loader.py."""
    data = _load_assignments()
    if participant_id not in data:
        assign_order(participant_id)
        data = _load_assignments()
    data[participant_id]["completed"].append({
        "condition": condition,
        "session": session,
        "timestamp": datetime.datetime.now().isoformat(timespec="seconds"),
    })
    _save_assignments(data)

    records = []
    if _CONDITIONS_JSON_PATH.exists():
        with open(_CONDITIONS_JSON_PATH, encoding="utf-8") as f:
            records = json.load(f)
    records.append({
        "participant_id": participant_id,
        "session": session,
        "condition": condition,
        "source_file": source_file,
    })
    _METADATA_DIR.mkdir(parents=True, exist_ok=True)
    with open(_CONDITIONS_JSON_PATH, "w", encoding="utf-8") as f:
        json.dump(records, f, indent=2)
