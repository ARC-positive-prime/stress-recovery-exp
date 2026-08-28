"""
Shared data-loading layer for the MIST-stress analysis pipeline.

Parses the experiment logs (phase timing), task CSVs (TaskSwitch / MIST /
ImageViewing), and the Zephyr BioHarness export (SummaryEnhanced 1Hz stream +
RR.csv beat-to-beat intervals), and exposes everything on a common,
timezone-naive local-wall-clock `pandas.Timestamp` axis so all sources can be
joined by absolute time.

Multi-participant: call `set_participant("2")` before using any load_* /
compute_* function elsewhere in the pipeline (hrv.py / performance.py /
compare.py all read the module-level ACTIVE_PARTICIPANT so this is a single
switch for the whole pipeline). Defaults to "1" so existing single-participant
callers/behavior are unchanged.

Participant-specific quirks handled here:
  - P2's zephyr recording is a single continuous file
    (P2_2026_07_15-16_54_21/2026_07_15-16_54_21_*.csv); an earlier same-day
    P2_2026_07_15-16_20_17 recording is only 3m10s (Log Duration in its
    SessionInfo.txt) and predates the experiment sessions -- an aborted
    device test, not part of the real recording, so it's not referenced here.
  - P2's TaskSwitch_*.csv `trial_onset_time` is elapsed seconds
    (psychopy core.getTime(), from a task_switch.py change made between the
    two participants' recording dates) rather than P1's absolute ISO
    timestamp. This value is only actually needed as an absolute timestamp
    in load_baseline_phase() (the ses1 pre-experiment baseline has no
    Experiment log to anchor it otherwise); there it's reconstructed from
    the CSV file's own last-write mtime (see _baseline_absolute_times).
    Everywhere else (compute_task_switch_metrics etc.) trial_onset_time's
    absolute value is irrelevant -- only per-trial fields (rt, accuracy,
    is_switch, congruent) are used -- so it's left unparsed.
  - ses5 (P2 only) is excluded from analysis (per instruction) because its
    Image Viewing phase was aborted (empty data file, condition unknown --
    see data/metadata/participant_conditions.json). Its Experiment log is
    still read, best-effort, purely to supply a real phase-boundary bound
    for ses4's last phase (its own phases are dropped from the returned
    timeline) -- this is why P2 doesn't need the trial_onset_time-based
    last-phase fallback that P1 (which has no ses5 at all) still relies on.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

REPO_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = REPO_ROOT / "data"
CONDITIONS_JSON = DATA_DIR / "metadata" / "participant_conditions.json"


@dataclass
class ParticipantConfig:
    participant: str
    zephyr_dir: Path
    zephyr_prefix: str
    baseline_task_switch_file: str
    log_files: dict[int, Path]          # sessions actually analyzed -> Experiment_*.log
    bounding_log_file: Path | None       # next session's log, if present, used only to bound the last analyzed phase's end
    file_tag: str = None                # task-CSV filename tag (TaskSwitch_<file_tag>_*.csv etc), if it differs from `participant` (P3's files use "260723")

    def __post_init__(self):
        if self.file_tag is None:
            self.file_tag = self.participant


PARTICIPANT_CONFIGS: dict[str, ParticipantConfig] = {
    "1": ParticipantConfig(
        participant="1",
        zephyr_dir=DATA_DIR / "zephyr" / "P1_2026_07_01-12_11_37",
        zephyr_prefix="2026_07_01-12_11_37",
        baseline_task_switch_file="TaskSwitch_1_ses1_20260701_123708.csv",
        log_files={
            2: DATA_DIR / "Experiment_1_ses2_20260701_124314.log",
            3: DATA_DIR / "Experiment_1_ses3_20260701_130819.log",
            4: DATA_DIR / "Experiment_1_ses4_20260701_133311.log",
        },
        bounding_log_file=None,  # no ses5 was ever run for P1
    ),
    "2": ParticipantConfig(
        participant="2",
        zephyr_dir=DATA_DIR / "zephyr" / "P2_2026_07_15-16_54_21",
        zephyr_prefix="2026_07_15-16_54_21",
        baseline_task_switch_file="TaskSwitch_2_ses1_20260715_174653.csv",
        log_files={
            2: DATA_DIR / "Experiment_2_ses2_20260715_175517.log",
            3: DATA_DIR / "Experiment_2_ses3_20260715_182111.log",
            4: DATA_DIR / "Experiment_2_ses4_20260715_184409.log",
        },
        # ses5 is excluded from analysis (aborted Image Viewing phase, condition
        # unknown) but its log still exists and its Phase 1 start is a real
        # bound for ses4's last phase's end time.
        bounding_log_file=DATA_DIR / "Experiment_2_ses5_20260715_190918.log",
    ),
    "3": ParticipantConfig(
        participant="3",
        file_tag="260723",  # P3's task/log filenames use this date-based tag, not "3"
        zephyr_dir=DATA_DIR / "zephyr" / "P3_2026_07_23-16_36_17",
        zephyr_prefix="2026_07_23-16_36_17",
        baseline_task_switch_file="TaskSwitch_260723_ses1_20260723_170837.csv",
        log_files={
            3: DATA_DIR / "Experiment_260723_ses3_20260723_171915.log",
            4: DATA_DIR / "Experiment_260723_ses4_20260723_174144.log",
            5: DATA_DIR / "Experiment_260723_ses5_20260723_180302.log",
            6: DATA_DIR / "Experiment_260723_ses6_20260723_182357.log",
        },
        bounding_log_file=None,  # ses6 is P3's last session
    ),
}

ACTIVE_PARTICIPANT = "1"


def set_participant(participant: str) -> None:
    """Switch the active participant for every load_*/compute_* function in
    this pipeline that doesn't take an explicit participant argument."""
    global ACTIVE_PARTICIPANT
    if participant not in PARTICIPANT_CONFIGS:
        raise ValueError(f"No config for participant {participant!r}; add one to PARTICIPANT_CONFIGS.")
    ACTIVE_PARTICIPANT = participant


def _config(participant: str | None = None) -> ParticipantConfig:
    return PARTICIPANT_CONFIGS[participant or ACTIVE_PARTICIPANT]


def session_conditions(participant: str | None = None) -> dict[int, str]:
    """{session: condition} for this participant, from
    data/metadata/participant_conditions.json, excluding any session whose
    condition is null (e.g. P2 ses5's aborted run)."""
    pid = participant or ACTIVE_PARTICIPANT
    with open(CONDITIONS_JSON, encoding="utf-8") as f:
        records = json.load(f)
    return {
        int(r["session"]): r["condition"]
        for r in records
        if r["participant_id"] == pid and r["condition"] is not None
    }


def condition_sessions(participant: str | None = None) -> dict[str, int]:
    """Inverse of session_conditions: {condition: session}."""
    return {cond: session for session, cond in session_conditions(participant).items()}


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


def _parse_log(path: Path, session: int, session_conds: dict[int, str]) -> list[Phase]:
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
                condition=session_conds.get(session, "baseline"),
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


def load_phase_timeline(participant: str | None = None) -> pd.DataFrame:
    """Return a DataFrame of all analyzed-session phases, with end times
    filled in from the next phase's start (or the next session's Phase 1
    start for each session's last phase -- using a bounding_log_file that
    isn't itself part of the analyzed sessions, if the config has one)."""
    cfg = _config(participant)
    session_conds = session_conditions(cfg.participant)

    all_phases: list[Phase] = []
    for session in sorted(cfg.log_files):
        all_phases.extend(_parse_log(cfg.log_files[session], session, session_conds))

    bounding_phases: list[Phase] = []
    if cfg.bounding_log_file is not None and cfg.bounding_log_file.exists():
        bounding_session = max(cfg.log_files) + 1
        bounding_phases = _parse_log(cfg.bounding_log_file, bounding_session, session_conds)

    combined = all_phases + bounding_phases

    # Fill trailing NaT end times using the next session's first phase start
    # (a session in `all_phases` may be bounded by a phase in `bounding_phases`).
    for p in all_phases:
        if pd.isna(p.end):
            later = [q for q in combined if q.session > p.session]
            if later:
                p.end = min(q.start for q in later)

    # The very last analyzed phase overall has no later session to bound it
    # (true for P1, which has no ses5 at all) -- use its own data file's last
    # trial instead, reconstructing an absolute timestamp if needed.
    last = max(all_phases, key=lambda p: p.start)
    if pd.isna(last.end) and last.data_file:
        last.end = _last_trial_time(DATA_DIR / last.data_file) + pd.Timedelta(seconds=3)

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


def _looks_like_iso_datetime(series: pd.Series) -> bool:
    sample = str(series.iloc[0])
    return bool(re.match(r"^\d{4}-\d{2}-\d{2}", sample))


def _last_trial_time(path: Path) -> pd.Timestamp:
    """Absolute timestamp of the last trial in a TaskSwitch CSV, handling
    both the absolute-ISO trial_onset_time format (P1) and the elapsed-
    seconds format (P2) via the mtime-anchored reconstruction."""
    raw = pd.read_csv(path)
    if _looks_like_iso_datetime(raw["trial_onset_time"]):
        return pd.to_datetime(raw["trial_onset_time"]).max()
    return _baseline_absolute_times(path)[1]


def _baseline_absolute_times(path: Path) -> tuple[pd.Timestamp, pd.Timestamp]:
    """(start, end) absolute wall-clock times for a TaskSwitch CSV whose
    trial_onset_time is elapsed seconds (psychopy core.getTime()), not an
    absolute timestamp. There's no Experiment log for this file (ses1
    baseline is a standalone task_switch.py run), so the anchor instead
    comes from the file's own filesystem last-write time: mtime is a good
    proxy for "moment the last trial's row was flushed to disk", accurate to
    within the last trial's own response+feedback latency (~1-3s), which
    is small relative to the phase durations (minutes) this feeds into. All
    earlier rows' wall-clock times are then reconstructed by subtracting
    each row's elapsed-time delta from that anchor -- this is exact for the
    *relative* spacing between trials, with only the single absolute anchor
    carrying that small (~seconds) uncertainty.
    """
    df = pd.read_csv(path)
    elapsed = df["trial_onset_time"].astype(float)
    # fromtimestamp (not pd.Timestamp(..., unit="s")) to get LOCAL wall-clock
    # time -- st_mtime is a UTC epoch value, and everything else in this
    # pipeline (Experiment log timestamps etc.) is naive local wall-clock.
    import datetime
    mtime = pd.Timestamp(datetime.datetime.fromtimestamp(path.stat().st_mtime))
    wall = mtime - pd.to_timedelta(elapsed.max() - elapsed, unit="s")
    return wall.min(), wall.max()


def load_baseline_phase(participant: str | None = None) -> pd.DataFrame:
    """Synthetic single-row 'phase' for the ses1 pre-experiment TaskSwitch
    baseline, timed from its CSV (there is no Experiment log for ses1)."""
    cfg = _config(participant)
    path = DATA_DIR / cfg.baseline_task_switch_file
    raw = pd.read_csv(path)

    if _looks_like_iso_datetime(raw["trial_onset_time"]):
        ts = pd.to_datetime(raw["trial_onset_time"])
        start, end = ts.min(), ts.max()
    else:
        start, end = _baseline_absolute_times(path)
    end = end + pd.Timedelta(seconds=3)  # ~1 trial's worth of tail

    return pd.DataFrame(
        [dict(session=1, condition="baseline", phase_num=0,
              name="Pre-experiment baseline", start=start, end=end,
              data_file=path.name)]
    )


# ---------------------------------------------------------------------------
# Task CSVs
# ---------------------------------------------------------------------------

def _analyzed_sessions(cfg: ParticipantConfig) -> set[int]:
    """Sessions this pipeline actually analyzes for this participant: the
    ses1 baseline plus whichever sessions have an Experiment log configured
    (excludes e.g. P2 ses5, which isn't in cfg.log_files)."""
    return {1, *cfg.log_files.keys()}


def load_task_switch(participant: str | None = None) -> pd.DataFrame:
    """All TaskSwitch_<participant>_*.csv concatenated, tagged with session +
    block_type, restricted to analyzed sessions (drops e.g. P2 ses5's
    aborted-run file, which has no matching phase-timeline entry).
    trial_onset_time is left unparsed (its absolute meaning differs between
    participants -- see module docstring -- and nothing here needs it as a
    datetime; only per-trial fields like rt/accuracy are used)."""
    cfg = _config(participant)
    frames = []
    for path in sorted(DATA_DIR.glob(f"TaskSwitch_{cfg.file_tag}_*.csv")):
        df = pd.read_csv(path)
        if df.empty:
            continue  # e.g. aborted practice-run files with header only
        df["source_file"] = path.name
        frames.append(df)
    combined = pd.concat(frames, ignore_index=True)
    return combined[combined["session"].isin(_analyzed_sessions(cfg))].reset_index(drop=True)


def load_mist(participant: str | None = None) -> pd.DataFrame:
    cfg = _config(participant)
    frames = []
    for path in sorted(DATA_DIR.glob(f"MIST_{cfg.file_tag}_*.csv")):
        df = pd.read_csv(path, parse_dates=["trial_start_time", "trial_end_time"])
        if df.empty:
            continue
        df["source_file"] = path.name
        frames.append(df)
    combined = pd.concat(frames, ignore_index=True)
    return combined[combined["session"].isin(_analyzed_sessions(cfg))].reset_index(drop=True)


def load_image_viewing(participant: str | None = None) -> pd.DataFrame:
    cfg = _config(participant)
    frames = []
    for path in sorted(DATA_DIR.glob(f"ImageViewing_{cfg.file_tag}_*.csv")):
        df = pd.read_csv(path)
        if df.empty:
            continue  # e.g. P2 ses5's aborted run -- header only, no rows
        time_cols = [c for c in df.columns if "time" in c.lower()]
        for c in time_cols:
            df[c] = pd.to_datetime(df[c], errors="coerce")
        df["source_file"] = path.name
        frames.append(df)
    combined = pd.concat(frames, ignore_index=True)
    return combined[combined["session"].isin(_analyzed_sessions(cfg))].reset_index(drop=True)


# ---------------------------------------------------------------------------
# Zephyr BioHarness
# ---------------------------------------------------------------------------

def load_zephyr_summary(participant: str | None = None) -> pd.DataFrame:
    """1 Hz HR/BR/etc stream with absolute timestamps."""
    cfg = _config(participant)
    path = cfg.zephyr_dir / f"{cfg.zephyr_prefix}_SummaryEnhanced.csv"
    df = pd.read_csv(path)
    df["Time"] = pd.to_datetime(df["Time"], format="%d/%m/%Y %H:%M:%S.%f")
    return df


def load_zephyr_rr(participant: str | None = None, reject_artifacts: bool = True) -> pd.DataFrame:
    """Beat-to-beat RR intervals with *reconstructed* timestamps.

    RR.csv has no per-beat Time column, so beat timestamps are rebuilt by
    cumulatively summing RtoR (ms) starting from the recording's start time
    (the first SummaryEnhanced timestamp). Artifact rejection (implausible
    RR values from sensor dropout, e.g. the 32767 sentinel or the ~3000ms
    startup value) is applied before the cumulative sum so timestamp drift
    isn't compounded by garbage intervals.
    """
    cfg = _config(participant)
    summary_path = cfg.zephyr_dir / f"{cfg.zephyr_prefix}_SummaryEnhanced.csv"
    with open(summary_path, encoding="utf-8") as f:
        f.readline()
        first_line = f.readline()
    start_str = first_line.split(",")[0]
    session_start = pd.to_datetime(start_str, format="%d/%m/%Y %H:%M:%S.%f")

    rr_path = cfg.zephyr_dir / f"{cfg.zephyr_prefix}_RR.csv"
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


def zephyr_recording_bounds(participant: str | None = None) -> tuple[pd.Timestamp, pd.Timestamp]:
    summary = load_zephyr_summary(participant)
    return summary["Time"].min(), summary["Time"].max()


if __name__ == "__main__":
    import sys
    if len(sys.argv) > 1:
        set_participant(sys.argv[1])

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
