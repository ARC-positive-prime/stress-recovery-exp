"""
Shared data-loading layer for the MIST-stress analysis pipeline.

Parses the experiment logs (phase timing), task CSVs (TaskSwitch / MIST /
ImageViewing), and the Zephyr BioHarness export (SummaryEnhanced 1Hz stream +
RR.csv beat-to-beat intervals), and exposes everything on a common,
timezone-naive local-wall-clock `pandas.Timestamp` axis so all sources can be
joined by absolute time.

Directory layout assumed:
    data/
        TaskSwitch_1_ses1_20260701_123708.csv        (pre-experiment baseline)
        Experiment_1_ses{2,3,4}_*.log
        MIST_1_ses{2,3,4}_*.csv
        TaskSwitch_1_ses{2,3,4}_*.csv                (post-stress + recovery, 2 files/session)
        ImageViewing_1_ses{2,3,4}_*.csv
        zephyr/2026_07_01-12_11_37/*.csv             (single continuous recording covering everything)
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

REPO_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = REPO_ROOT / "data"
ZEPHYR_DIR = DATA_DIR / "zephyr" / "2026_07_01-12_11_37"

# Valence condition run in each stress block, per the experiment log order.
SESSION_CONDITIONS = {2: "neutral", 3: "positive", 4: "negative"}


@dataclass
class Phase:
    session: int
    condition: str  # neutral / positive / negative / baseline
    phase_num: int
    name: str
    start: pd.Timestamp
    end: pd.Timestamp
    data_file: str | None = None


# ---------------------------------------------------------------------------
# Experiment logs -> phase timeline
# ---------------------------------------------------------------------------

_LOG_LINE_RE = re.compile(
    r"^(?P<ts>\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2},\d{3}) INFO: (?P<msg>.*)$"
)
_PHASE_RE = re.compile(r"^Phase (?P<num>\d+): (?P<name>.+)$")
_DATAFILE_RE = re.compile(r"^Data file: (?P<path>.+)$")


def _parse_log(path: Path, session: int) -> list[Phase]:
    """Turn one Experiment_*.log into a list of Phase entries with end times.

    A phase's end time is the timestamp of the next logged event (next phase
    announcement, or a same-phase "Data file:" line which doesn't shift the
    phase boundary). The final phase's end is left as NaT (caller should fill
    in a duration, e.g. from the task CSV's last trial) unless a subsequent
    session's Phase 1 line supplies it.
    """
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()

    events: list[tuple[pd.Timestamp, str]] = []
    for line in lines:
        m = _LOG_LINE_RE.match(line)
        if not m:
            continue
        ts = pd.Timestamp(m.group("ts").replace(",", "."))
        events.append((ts, m.group("msg")))

    phases: list[Phase] = []
    current: Phase | None = None
    for ts, msg in events:
        pm = _PHASE_RE.match(msg)
        if pm:
            if current is not None:
                current.end = ts
                phases.append(current)
            current = Phase(
                session=session,
                condition=SESSION_CONDITIONS.get(session, "baseline"),
                phase_num=int(pm.group("num")),
                name=pm.group("name"),
                start=ts,
                end=pd.NaT,
            )
            continue
        dm = _DATAFILE_RE.match(msg)
        if dm and current is not None:
            current.data_file = dm.group("path").replace("\\", "/").split("/")[-1]
    if current is not None:
        phases.append(current)
    return phases


def load_phase_timeline() -> pd.DataFrame:
    """Return a DataFrame of all phases across ses2/3/4, with end times filled
    in from the next phase's start (or the next session's Phase 1 start for
    each session's last phase)."""
    logs = {
        2: DATA_DIR / "Experiment_1_ses2_20260701_124314.log",
        3: DATA_DIR / "Experiment_1_ses3_20260701_130819.log",
        4: DATA_DIR / "Experiment_1_ses4_20260701_133311.log",
    }
    all_phases: list[Phase] = []
    for session in sorted(logs):
        all_phases.extend(_parse_log(logs[session], session))

    # Fill trailing NaT end times using the next session's first phase start.
    for p in all_phases:
        if pd.isna(p.end):
            later = [q for q in all_phases if q.session > p.session]
            if later:
                p.end = min(q.start for q in later)

    # The very last phase overall (ses4 recovery Task-Switch) has no later
    # session to bound it -- use its own data file's last trial instead.
    last = max(all_phases, key=lambda p: p.start)
    if pd.isna(last.end) and last.data_file:
        tail = pd.read_csv(DATA_DIR / last.data_file, parse_dates=["trial_onset_time"])
        last.end = tail["trial_onset_time"].max() + pd.Timedelta(seconds=3)

    df = pd.DataFrame(
        [
            dict(
                session=p.session,
                condition=p.condition,
                phase_num=p.phase_num,
                name=p.name,
                start=p.start,
                end=p.end,
                data_file=p.data_file,
            )
            for p in all_phases
        ]
    ).sort_values(["session", "phase_num"]).reset_index(drop=True)
    return df


def load_baseline_phase() -> pd.DataFrame:
    """Synthetic single-row 'phase' for the ses1 pre-experiment TaskSwitch
    baseline, timed from the min/max trial_onset_time in its CSV (there is no
    Experiment log for ses1)."""
    path = DATA_DIR / "TaskSwitch_1_ses1_20260701_123708.csv"
    df = pd.read_csv(path, parse_dates=["trial_onset_time"])
    start = df["trial_onset_time"].min()
    end = df["trial_onset_time"].max() + pd.Timedelta(seconds=3)  # ~1 trial's worth of tail
    return pd.DataFrame(
        [dict(session=1, condition="baseline", phase_num=0,
              name="Pre-experiment baseline", start=start, end=end,
              data_file=path.name)]
    )


# ---------------------------------------------------------------------------
# Task CSVs
# ---------------------------------------------------------------------------

def load_task_switch() -> pd.DataFrame:
    """All TaskSwitch_*.csv concatenated, tagged with session + block_type
    (mixed=baseline/post-stress/recovery all use 'mixed' block_type; we infer
    the experimental role of each block from the phase timeline instead)."""
    frames = []
    for path in sorted(DATA_DIR.glob("TaskSwitch_*.csv")):
        df = pd.read_csv(path, parse_dates=["trial_onset_time"])
        df["source_file"] = path.name
        frames.append(df)
    return pd.concat(frames, ignore_index=True)


def load_mist() -> pd.DataFrame:
    frames = []
    for path in sorted(DATA_DIR.glob("MIST_*.csv")):
        df = pd.read_csv(path, parse_dates=["trial_start_time", "trial_end_time"])
        df["source_file"] = path.name
        frames.append(df)
    return pd.concat(frames, ignore_index=True)


def load_image_viewing() -> pd.DataFrame:
    frames = []
    for path in sorted(DATA_DIR.glob("ImageViewing_*.csv")):
        df = pd.read_csv(path)
        time_cols = [c for c in df.columns if "time" in c.lower()]
        for c in time_cols:
            df[c] = pd.to_datetime(df[c], errors="coerce")
        df["source_file"] = path.name
        frames.append(df)
    return pd.concat(frames, ignore_index=True)


# ---------------------------------------------------------------------------
# Zephyr BioHarness
# ---------------------------------------------------------------------------

def load_zephyr_summary() -> pd.DataFrame:
    """1 Hz HR/BR/etc stream with absolute timestamps."""
    path = ZEPHYR_DIR / "2026_07_01-12_11_37_SummaryEnhanced.csv"
    df = pd.read_csv(path)
    df["Time"] = pd.to_datetime(df["Time"], format="%d/%m/%Y %H:%M:%S.%f")
    return df


def load_zephyr_rr(reject_artifacts: bool = True) -> pd.DataFrame:
    """Beat-to-beat RR intervals with *reconstructed* timestamps.

    RR.csv has no per-beat Time column, so beat timestamps are rebuilt by
    cumulatively summing RtoR (ms) starting from the recording's start time
    (the first SummaryEnhanced timestamp). Artifact rejection (implausible
    RR values from sensor dropout, e.g. the 32767 sentinel or the ~3000ms
    startup value) is applied before the cumulative sum so timestamp drift
    isn't compounded by garbage intervals.
    """
    summary_path = ZEPHYR_DIR / "2026_07_01-12_11_37_SummaryEnhanced.csv"
    with open(summary_path, encoding="utf-8") as f:
        f.readline()
        first_line = f.readline()
    start_str = first_line.split(",")[0]
    session_start = pd.to_datetime(start_str, format="%d/%m/%Y %H:%M:%S.%f")

    rr_path = ZEPHYR_DIR / "2026_07_01-12_11_37_RR.csv"
    df = pd.read_csv(rr_path)
    df = df.rename(columns={"RtoR": "rr_ms"})[["rr_ms"]]

    df["valid"] = True
    if reject_artifacts:
        # Physiologically plausible RR range: 300-2000 ms (30-200 bpm).
        df.loc[(df["rr_ms"] < 300) | (df["rr_ms"] > 2000), "valid"] = False
        # Reject beat-to-beat jumps > 20% vs. the previous *valid* interval.
        prev = df["rr_ms"].shift(1)
        pct_change = (df["rr_ms"] - prev).abs() / prev
        df.loc[pct_change > 0.2, "valid"] = False

    df["cum_ms"] = df["rr_ms"].cumsum()
    df["timestamp"] = session_start + pd.to_timedelta(df["cum_ms"], unit="ms")
    return df


def zephyr_recording_bounds() -> tuple[pd.Timestamp, pd.Timestamp]:
    summary = load_zephyr_summary()
    return summary["Time"].min(), summary["Time"].max()


if __name__ == "__main__":
    timeline = load_phase_timeline()
    baseline = load_baseline_phase()
    full_timeline = pd.concat([baseline, timeline], ignore_index=True)
    print(full_timeline.to_string(index=False))

    rr = load_zephyr_rr()
    print(f"\nRR beats: {len(rr)}, valid: {rr['valid'].sum()} "
          f"({rr['valid'].mean():.1%}), span {rr['timestamp'].min()} -> {rr['timestamp'].max()}")

    zstart, zend = zephyr_recording_bounds()
    print(f"Zephyr recording bounds: {zstart} -> {zend}")
    print(f"Covers full timeline: "
          f"{zstart <= full_timeline['start'].min() and zend >= full_timeline['end'].max()}")
