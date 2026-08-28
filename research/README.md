# research/

Research-internal analysis of this project's own P1–P3 pilot dataset (HR/HRV,
EEG band power, task-switch performance). It is **not** part of the runnable
experiment protocol — `config.py`, `experiment.py`, and the task modules at
the repo root know nothing about this directory.

The scripts here hardcode the three collected participants (see
`loader.PARTICIPANT_CONFIGS` and the `PARTICIPANTS` lists in the `group_*.py`
scripts) and, in `eeg_bands.py`, one path specific to the original author's
machine. Adding a new participant's data means editing those in place, not
adding configuration.

Install the extra dependencies these scripts need (not required to run the
experiment itself) with:

```bash
uv sync --extra analysis
```

See `FINDINGS.md` for the write-up of what these scripts produced.
