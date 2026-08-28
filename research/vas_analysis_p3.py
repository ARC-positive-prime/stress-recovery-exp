"""
VAS (subjective stress) analysis for P3.

Question: how does the task (pre-MIST / post-MIST / post-recovery) and the
progression of the experiment (session order, ses3->ses6) modulate P3's
self-reported stress?

P3 has one VAS rating at each of 3 timepoints in each of 4 sessions (12
observations total, single participant). With n=1 subject this cannot support
between-subject inferential stats; instead we treat the 4 sessions as
repeated blocks and ask:
  1. Timepoint effect: does rating change pre -> post-MIST -> post-recovery,
     consistently across sessions? (Friedman test, blocks=sessions)
  2. Pairwise timepoint contrasts (Wilcoxon signed-rank, blocks=sessions).
  3. Session-order (progression) effect: does baseline stress, MIST
     reactivity (post_mist - pre_mist), or recovery (post_recovery -
     post_mist) trend across sessions 3->6 (Spearman rank correlation with
     session order)?
  4. Condition effect: session's IAPS condition (positive/sham/negative/
     neutral) vs reactivity/recovery, reported descriptively only (n=1 per
     condition, no test).
"""
from __future__ import annotations

import glob
import os

import numpy as np
import pandas as pd
from scipy import stats

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(REPO_ROOT, "data")
OUT_DIR = os.path.join(REPO_ROOT, "analysis", "output")

PARTICIPANT_PREFIX = "260723"  # P3's file prefix
SESSION_CONDITIONS = {3: "positive", 4: "sham", 5: "negative", 6: "neutral"}
TIMEPOINT_ORDER = ["pre_mist", "post_mist", "post_recovery"]


def load_p3_vas() -> pd.DataFrame:
    files = sorted(glob.glob(os.path.join(DATA_DIR, f"VAS_{PARTICIPANT_PREFIX}_ses*.csv")))
    frames = [pd.read_csv(f) for f in files]
    df = pd.concat(frames, ignore_index=True)
    df["session"] = df["session"].astype(int)
    df["condition"] = df["session"].map(SESSION_CONDITIONS)
    df["timestamp"] = pd.to_datetime(df["timestamp"])
    df["timepoint"] = pd.Categorical(df["timepoint"], categories=TIMEPOINT_ORDER, ordered=True)
    return df.sort_values(["session", "timepoint"]).reset_index(drop=True)


def wide_by_timepoint(df: pd.DataFrame) -> pd.DataFrame:
    return df.pivot(index="session", columns="timepoint", values="rating").reindex(columns=TIMEPOINT_ORDER)


def timepoint_tests(wide: pd.DataFrame) -> dict:
    pre, post, rec = wide["pre_mist"].values, wide["post_mist"].values, wide["post_recovery"].values
    results = {}

    fr_stat, fr_p = stats.friedmanchisquare(pre, post, rec)
    results["friedman"] = {"statistic": fr_stat, "p": fr_p, "n_blocks": len(wide)}

    def wilcoxon_safe(a, b, label):
        diff = a - b
        if np.all(diff == 0):
            return {"label": label, "W": np.nan, "p": 1.0, "note": "no variance in differences"}
        try:
            w, p = stats.wilcoxon(a, b)
            return {"label": label, "W": w, "p": p}
        except ValueError as e:
            return {"label": label, "W": np.nan, "p": np.nan, "note": str(e)}

    results["pairwise"] = [
        wilcoxon_safe(post, pre, "post_mist - pre_mist"),
        wilcoxon_safe(post, rec, "post_mist - post_recovery"),
        wilcoxon_safe(rec, pre, "post_recovery - pre_mist"),
    ]
    return results


def progression_tests(wide: pd.DataFrame) -> dict:
    sessions = wide.index.values.astype(float)
    reactivity = wide["post_mist"] - wide["pre_mist"]
    recovery = wide["post_recovery"] - wide["post_mist"]
    net = wide["post_recovery"] - wide["pre_mist"]

    out = {}
    for label, series in [
        ("pre_mist (baseline stress)", wide["pre_mist"]),
        ("MIST reactivity (post-pre)", reactivity),
        ("recovery (post_recovery-post_mist)", recovery),
        ("net change (post_recovery-pre)", net),
    ]:
        rho, p = stats.spearmanr(sessions, series.values)
        out[label] = {"spearman_rho": rho, "p": p, "values": series.round(2).to_dict()}
    return out


def condition_summary(df: pd.DataFrame, wide: pd.DataFrame) -> pd.DataFrame:
    reactivity = wide["post_mist"] - wide["pre_mist"]
    recovery = wide["post_recovery"] - wide["post_mist"]
    summary = pd.DataFrame({
        "condition": [SESSION_CONDITIONS[s] for s in wide.index],
        "pre_mist": wide["pre_mist"].values,
        "post_mist": wide["post_mist"].values,
        "post_recovery": wide["post_recovery"].values,
        "mist_reactivity": reactivity.values,
        "recovery_drop": recovery.values,
    }, index=wide.index)
    return summary


def main():
    df = load_p3_vas()
    wide = wide_by_timepoint(df)

    print("=" * 70)
    print("P3 VAS stress ratings (0-100), by session x timepoint")
    print("=" * 70)
    print(wide.to_string())
    print()

    print("-- Timepoint (task) effect, blocked by session (Friedman + Wilcoxon) --")
    tp = timepoint_tests(wide)
    fr = tp["friedman"]
    print(f"Friedman chi2={fr['statistic']:.3f}, p={fr['p']:.4f}, n_blocks(sessions)={fr['n_blocks']}")
    for row in tp["pairwise"]:
        note = f" ({row['note']})" if "note" in row else ""
        print(f"  Wilcoxon {row['label']}: W={row['W']}, p={row['p']}{note}")
    print()

    print("-- Session-order (progression) effect: Spearman rho vs session number --")
    prog = progression_tests(wide)
    for label, res in prog.items():
        print(f"  {label}: rho={res['spearman_rho']:.3f}, p={res['p']:.4f}  values={res['values']}")
    print()

    print("-- Descriptive by IAPS condition (n=1 session each; no inferential test) --")
    cond_summary = condition_summary(df, wide)
    print(cond_summary.to_string())
    print()

    os.makedirs(OUT_DIR, exist_ok=True)
    long_path = os.path.join(OUT_DIR, "vas_p3_long.csv")
    wide_path = os.path.join(OUT_DIR, "vas_p3_by_session_timepoint.csv")
    cond_path = os.path.join(OUT_DIR, "vas_p3_condition_summary.csv")
    df.to_csv(long_path, index=False)
    wide.to_csv(wide_path)
    cond_summary.to_csv(cond_path)
    print(f"Saved: {long_path}\nSaved: {wide_path}\nSaved: {cond_path}")

    try:
        import matplotlib.pyplot as plt
        fig, ax = plt.subplots(figsize=(7, 5))
        x = np.arange(len(TIMEPOINT_ORDER))
        for s in wide.index:
            ax.plot(x, wide.loc[s].values, marker="o", label=f"ses{s} ({SESSION_CONDITIONS[s]})")
        ax.set_xticks(x)
        ax.set_xticklabels(["Pre-MIST", "Post-MIST", "Post-recovery"])
        ax.set_ylabel("VAS stress rating (0-100)")
        ax.set_title("P3: subjective stress across task phases, by session")
        ax.legend()
        fig.tight_layout()
        fig_path = os.path.join(OUT_DIR, "vas_p3_trajectory.png")
        fig.savefig(fig_path, dpi=150)
        print(f"Saved: {fig_path}")
    except ImportError:
        pass


if __name__ == "__main__":
    main()
