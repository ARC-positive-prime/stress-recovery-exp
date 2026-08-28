"""Export the SDNN percent-change-vs-baseline table (one sheet per condition,
matching sdnn_trajectory.png's phase labels) to output/sdnn_pct_change.xlsx
for copy-pasting into slides."""
from pathlib import Path

import pandas as pd

from compare import build_merged_table, sdnn_pct_change_table

STAGE_LABELS = ["baseline", "stressor", "cognitive task", "image onset", "blank screen", "cognitive task"]
OUTPUT_PATH = Path(__file__).resolve().parent / "output" / "sdnn_pct_change.xlsx"

merged = build_merged_table()
table = sdnn_pct_change_table(merged)

with pd.ExcelWriter(OUTPUT_PATH, engine="openpyxl") as writer:
    for cond in ["neutral", "positive", "negative"]:
        sub = table[table["condition"] == cond].reset_index(drop=True).copy()
        sub["Phase"] = STAGE_LABELS
        sub["SDNN (ms)"] = sub["sdnn_ms"].round(1)
        sub["% change vs baseline"] = sub["pct_change_vs_baseline"].round(1).map(lambda v: f"{v:+.1f}%")
        sub[["Phase", "SDNN (ms)", "% change vs baseline"]].to_excel(
            writer, sheet_name=cond.capitalize(), index=False
        )

print(f"Saved {OUTPUT_PATH}")
