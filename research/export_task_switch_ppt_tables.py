"""Export task-switch numeric summary (post-stress vs recovery), matching the
3 task-switch graphs (accuracy/RT, switch cost, congruency), to
output/task_switch_ppt_tables.xlsx -- one sheet per graph -- for copy-pasting
into slides. Percent change is reported for accuracy/RT (stable, non-zero
baseline); for switch-cost/congruency metrics only the delta is reported,
since their near-zero baselines make percent change explode to meaningless
values (see FINDINGS.md section 6.3)."""
from pathlib import Path

import pandas as pd

from compare import build_merged_table, task_switch_numeric_summary

OUTPUT_PATH = Path(__file__).resolve().parent / "output" / "task_switch_ppt_tables.xlsx"
CONDITIONS = ["neutral", "positive", "negative"]

merged = build_merged_table()
summary = task_switch_numeric_summary(merged)


def _pct_table(metric: str, metric_label: str, unit: str) -> pd.DataFrame:
    sub = summary[summary["metric"] == metric].set_index("condition").loc[CONDITIONS]
    return pd.DataFrame({
        "Condition": CONDITIONS,
        f"Post-stress ({unit})": sub["post_stress"].round(3).values,
        f"Recovery ({unit})": sub["recovery"].round(3).values,
        "Delta (recovery - post-stress)": sub["delta_recovery_minus_post_stress"].round(3).values,
        "% change vs. pre-experiment baseline": sub["pct_change_recovery_vs_baseline"].round(1).map(lambda v: f"{v:+.1f}%").values,
    })


def _delta_only_table(metric: str, unit: str) -> pd.DataFrame:
    sub = summary[summary["metric"] == metric].set_index("condition").loc[CONDITIONS]
    return pd.DataFrame({
        "Condition": CONDITIONS,
        f"Post-stress ({unit})": sub["post_stress"].round(3).values,
        f"Recovery ({unit})": sub["recovery"].round(3).values,
        "Delta (recovery - post-stress)": sub["delta_recovery_minus_post_stress"].round(3).values,
    })


SHEETS = {
    "Accuracy_RT": [
        ("Accuracy (%)", _pct_table("accuracy_pct", "Accuracy", "%")),
        ("Mean correct RT (s)", _pct_table("mean_rt_correct_s", "Mean correct RT", "s")),
    ],
    "Switch_cost": [
        ("RT switch cost (s)", _delta_only_table("switch_cost_rt_s", "s")),
        ("Accuracy switch cost (pp)", _delta_only_table("switch_cost_acc_pct", "pp")),
    ],
    "Congruency": [
        ("RT congruency effect (s)", _delta_only_table("congruency_effect_rt_s", "s")),
        ("Accuracy congruency effect (pp)", _delta_only_table("congruency_effect_acc_pct", "pp")),
    ],
}

with pd.ExcelWriter(OUTPUT_PATH, engine="openpyxl") as writer:
    for sheet_name, tables in SHEETS.items():
        row = 0
        worksheet = None
        for title, df in tables:
            pd.DataFrame({title: []}).to_excel(writer, sheet_name=sheet_name, startrow=row, index=False)
            df.to_excel(writer, sheet_name=sheet_name, startrow=row + 1, index=False)
            row += len(df) + 4

print(f"Saved {OUTPUT_PATH}")

for sheet_name, tables in SHEETS.items():
    print(f"\n=== {sheet_name} ===")
    for title, df in tables:
        print(f"\n-- {title} --")
        print(df.to_string(index=False))
