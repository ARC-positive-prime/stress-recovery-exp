"""
Reconstruct approximate LSL marker streams into a NEW xdf file, from the
wall-clock timestamps recorded in the task CSVs.

Background
----------
The task scripts (mist_l5.py / task_switch.py / image_viewing.py) were
supposed to push int32 marker codes to LSL outlets ("MIST_Markers",
"TaskSwitch_Markers", "ImageTask_Markers"), but those outlets were never
selected in the recorder, so eeg.xdf contains only the EEG stream (plus two
always-empty TTL/Touch marker streams). The CSV files do, however, record
wall-clock (datetime.now()) timestamps for the same events, in the same
process, at the same code point as the (missing) LSL push_sample() calls.

This script converts those wall-clock timestamps into the EEG stream's LSL
clock domain using a single anchor point (recording start time vs. the EEG
stream's first sample LSL timestamp), and appends one new marker stream per
original CSV file (i.e. per actual outlet lifetime) to a copy of eeg.xdf.

IMPORTANT — precision caveat
-----------------------------
The anchor is accurate to roughly +/-1-5 seconds only (derived from the xdf
header's 1-second-resolution datetime, cross-checked against file mtime).
There is no true LSL clock_offset data for these streams since they were
never actually recorded. Every reconstructed marker stream is labeled
"reconstructed_approximate" in its <desc> metadata for this reason. This is
adequate for coarse phase/block segmentation, NOT for trial-level,
time-locked (ERP) analysis.
"""

from __future__ import annotations

import csv
import datetime
import struct
from pathlib import Path

import pyxdf

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
XDF_IN = DATA_DIR / "eeg" / "eeg.xdf"
XDF_OUT = DATA_DIR / "eeg" / "eeg_reconstructed.xdf"

# ---------------------------------------------------------------------------
# Clock anchor: xdf header wall-clock datetime  <->  EEG stream first LSL ts
# ---------------------------------------------------------------------------

ANCHOR_WALL = datetime.datetime(2026, 7, 1, 12, 35, 2)  # header <datetime>, tz stripped (local)
ANCHOR_LSL = 6948.164418754526  # Android_EEG stream first time_stamp


def wall_to_lsl(dt: datetime.datetime) -> float:
    return ANCHOR_LSL + (dt - ANCHOR_WALL).total_seconds()


def parse_iso(ts: str) -> datetime.datetime:
    return datetime.datetime.fromisoformat(ts)


# ---------------------------------------------------------------------------
# Per-task trigger tables (copied from mist.py / task_switch.py / image_viewing.py)
# ---------------------------------------------------------------------------

MIST_TRIGGERS = {
    "block_start_training": 10,
    "block_start_exp": 20,
    "block_start_rest": 30,
    "block_start_control": 40,
    "trial_onset": 1,
    "response": 2,
    "feedback_onset": 3,
    "block_end": 9,
}

TASKSWITCH_TRIGGERS = {
    "block_start_pure_parity": 10,
    "block_start_pure_magnitude": 11,
    "block_start_mixed": 12,
    "fixation": 1,
    "cue_parity": 21,
    "cue_magnitude": 22,
    "target_first": 30,
    "target_switch": 31,
    "target_repeat": 32,
    "response_correct": 41,
    "response_incorrect": 42,
    "response_timeout": 43,
    "block_end": 9,
}

IMAGE_TRIGGERS = {
    "phase_start_viewing": 50,
    "image_onset": 51,
    "image_offset": 52,
}

FEEDBACK_DURATION = 0.5  # mist.py / mist_l5.py FEEDBACK_DURATION
MIST_ITI_BASE = 1.0  # mist.py ITI_BASE

TS_ITI_DUR = 0.5  # task_switch.py ITI_DUR
TS_FIXATION_DUR = 0.5  # task_switch.py FIXATION_DUR
TS_CTI_DUR = 0.2  # task_switch.py CTI_DUR
TS_FEEDBACK_DUR = 0.5  # task_switch.py FEEDBACK_DUR (post-response fixation)


# ---------------------------------------------------------------------------
# Event builders: each returns list of (lsl_timestamp, code) tuples
# ---------------------------------------------------------------------------

def build_mist_events(csv_path: Path) -> list[tuple[float, int]]:
    events: list[tuple[float, int]] = []
    with open(csv_path, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))

    block_rows: dict[str, list[dict]] = {}
    for row in rows:
        block_rows.setdefault(row["block"], []).append(row)
        t_start = parse_iso(row["trial_start_time"])
        t_end = parse_iso(row["trial_end_time"])
        events.append((wall_to_lsl(t_start), MIST_TRIGGERS["trial_onset"]))
        events.append((wall_to_lsl(t_end), MIST_TRIGGERS["response"]))
        events.append((wall_to_lsl(t_end) + 0.001, MIST_TRIGGERS["feedback_onset"]))

    # block_start_* / block_end are only ever sent for "control" and "experimental"
    # blocks in mist_l5.py (practice has no block_start/block_end call at all).
    block_trigger_name = {
        "control": "block_start_control",
        "experimental": "block_start_exp",
        "training": "block_start_training",
    }
    for block, brows in block_rows.items():
        if block not in block_trigger_name:
            continue
        first_start = parse_iso(brows[0]["trial_start_time"])
        last_end = parse_iso(brows[-1]["trial_end_time"])
        events.append(
            (wall_to_lsl(first_start) - MIST_ITI_BASE, MIST_TRIGGERS[block_trigger_name[block]])
        )
        events.append(
            (wall_to_lsl(last_end) + FEEDBACK_DURATION + 0.002, MIST_TRIGGERS["block_end"])
        )

    events.sort(key=lambda e: e[0])
    return events


def build_taskswitch_events(csv_path: Path) -> list[tuple[float, int]]:
    events: list[tuple[float, int]] = []
    with open(csv_path, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    if not rows:
        return events

    cue_code = {"parity": "cue_parity", "magnitude": "cue_magnitude"}
    target_code = {"": "target_first", "1": "target_switch", "0": "target_repeat"}

    for row in rows:
        onset = parse_iso(row["trial_onset_time"])
        onset_lsl = wall_to_lsl(onset)

        fixation_lsl = onset_lsl - TS_CTI_DUR - TS_FIXATION_DUR
        cue_lsl = onset_lsl - TS_CTI_DUR
        events.append((fixation_lsl, TASKSWITCH_TRIGGERS["fixation"]))
        events.append((cue_lsl, TASKSWITCH_TRIGGERS[cue_code[row["task"]]]))
        events.append((onset_lsl, TASKSWITCH_TRIGGERS[target_code[row["is_switch"]]]))

        rt = float(row["rt"])
        response_lsl = onset_lsl + rt
        if int(row["timed_out"]):
            resp_code = "response_timeout"
        elif int(row["accuracy"]):
            resp_code = "response_correct"
        else:
            resp_code = "response_incorrect"
        events.append((response_lsl, TASKSWITCH_TRIGGERS[resp_code]))

    # Single mixed block per CSV (the only block type ever written to CSV).
    first_fix = wall_to_lsl(parse_iso(rows[0]["trial_onset_time"])) - TS_CTI_DUR - TS_FIXATION_DUR
    last_resp_row = rows[-1]
    last_resp = wall_to_lsl(parse_iso(last_resp_row["trial_onset_time"])) + float(last_resp_row["rt"])
    events.append((first_fix - TS_ITI_DUR, TASKSWITCH_TRIGGERS["block_start_mixed"]))
    events.append((last_resp + TS_FEEDBACK_DUR + 0.002, TASKSWITCH_TRIGGERS["block_end"]))

    events.sort(key=lambda e: e[0])
    return events


def build_image_events(csv_path: Path) -> list[tuple[float, int]]:
    events: list[tuple[float, int]] = []
    with open(csv_path, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    if not rows:
        return events

    for row in rows:
        onset_lsl = wall_to_lsl(parse_iso(row["onset_time"]))
        offset_lsl = wall_to_lsl(parse_iso(row["offset_time"]))
        events.append((onset_lsl, IMAGE_TRIGGERS["image_onset"]))
        events.append((offset_lsl, IMAGE_TRIGGERS["image_offset"]))

    first_onset = wall_to_lsl(parse_iso(rows[0]["onset_time"]))
    events.append((first_onset - 0.001, IMAGE_TRIGGERS["phase_start_viewing"]))

    events.sort(key=lambda e: e[0])
    return events


# ---------------------------------------------------------------------------
# XDF low-level chunk writer
# ---------------------------------------------------------------------------

def _write_varlen_len(f, length: int) -> None:
    # Always use the 4-byte length-of-length form (NumLengthBytes=4).
    f.write(struct.pack("<B", 4))
    f.write(struct.pack("<I", length))


def write_stream_header(f, stream_id: int, name: str, desc_xml: str) -> None:
    xml = (
        f'<?xml version="1.0"?><info><name>{name}</name><type>Markers</type>'
        f"<channel_count>1</channel_count><nominal_srate>0.000000000000000</nominal_srate>"
        f"<channel_format>int32</channel_format><created_at>0.0</created_at>"
        f"{desc_xml}</info>"
    ).encode("utf-8")
    content = struct.pack("<I", stream_id) + xml
    _write_varlen_len(f, 2 + len(content))
    f.write(struct.pack("<H", 2))
    f.write(content)


def write_samples(f, stream_id: int, events: list[tuple[float, int]]) -> None:
    if not events:
        return
    body = bytearray()
    body += struct.pack("<I", stream_id)
    # [NumSampleBytes][NumSamples] -- use 4-byte form
    body += struct.pack("<B", 4)
    body += struct.pack("<I", len(events))
    for ts, code in events:
        body += struct.pack("<B", 8)  # timestamp-present marker
        body += struct.pack("<d", ts)
        body += struct.pack("<i", code)  # int32 channel value
    _write_varlen_len(f, 2 + len(body))
    f.write(struct.pack("<H", 3))
    f.write(bytes(body))


def write_stream_footer(f, stream_id: int, events: list[tuple[float, int]]) -> None:
    first_ts = events[0][0] if events else 0.0
    last_ts = events[-1][0] if events else 0.0
    xml = (
        f"<?xml version=\"1.0\"?><info><first_timestamp>{first_ts}</first_timestamp>"
        f"<last_timestamp>{last_ts}</last_timestamp><sample_count>{len(events)}</sample_count>"
        f"</info>"
    ).encode("utf-8")
    content = struct.pack("<I", stream_id) + xml
    _write_varlen_len(f, 2 + len(content))
    f.write(struct.pack("<H", 6))
    f.write(content)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main() -> None:
    print(f"Reading original xdf: {XDF_IN} ({XDF_IN.stat().st_size / 1e6:.1f} MB)")
    original_bytes = XDF_IN.read_bytes()

    new_streams: list[tuple[int, str, str, list[tuple[float, int]]]] = []
    next_id = 4  # existing ids are 1 (TTL), 2 (EEG), 3 (Touch)

    desc_common = (
        "<desc><reconstructed>true</reconstructed>"
        "<reconstruction_method>wall-clock (datetime.now()) timestamps from the "
        "task CSV, mapped to the EEG stream's LSL clock via a single anchor "
        "(xdf header start datetime vs EEG stream first sample). Precision "
        "~1-5 seconds; NOT suitable for trial-level time-locked (ERP) "
        "analysis, only coarse phase/block segmentation.</reconstruction_method>"
        "<source_csv>{src}</source_csv></desc>"
    )

    mist_files = sorted(DATA_DIR.glob("MIST_*.csv"))
    ts_files = sorted(DATA_DIR.glob("TaskSwitch_*.csv"))
    img_files = sorted(DATA_DIR.glob("ImageViewing_*.csv"))

    for p in mist_files:
        events = build_mist_events(p)
        new_streams.append((next_id, "MIST_Markers", desc_common.format(src=p.name), events))
        print(f"  {p.name}: {len(events)} reconstructed events -> stream id {next_id}")
        next_id += 1

    for p in ts_files:
        events = build_taskswitch_events(p)
        new_streams.append((next_id, "TaskSwitch_Markers", desc_common.format(src=p.name), events))
        print(f"  {p.name}: {len(events)} reconstructed events -> stream id {next_id}")
        next_id += 1

    for p in img_files:
        events = build_image_events(p)
        new_streams.append((next_id, "ImageTask_Markers", desc_common.format(src=p.name), events))
        print(f"  {p.name}: {len(events)} reconstructed events -> stream id {next_id}")
        next_id += 1

    print(f"Writing new xdf: {XDF_OUT}")
    with open(XDF_OUT, "wb") as f:
        f.write(original_bytes)
        for stream_id, name, desc_xml, events in new_streams:
            write_stream_header(f, stream_id, name, desc_xml)
            write_samples(f, stream_id, events)
            write_stream_footer(f, stream_id, events)

    print(f"Done: {XDF_OUT} ({XDF_OUT.stat().st_size / 1e6:.1f} MB)")


if __name__ == "__main__":
    main()
