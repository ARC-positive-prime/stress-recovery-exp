"""
Scalp-topography grid of P3's full ICA decomposition (all 64 components,
before removal), with ICLabel classifications and the 2 flagged/removed
components (Muscle) highlighted -- so you can see what was kept vs. removed
by scripts/eegprep_pipeline_p3.py.

Loads data/eeg/p3/cp06_ica.set (post-ICA, pre-ICLabel checkpoint) and
re-runs ICLabel/icflag on it fresh (~2 min) rather than reusing
cp07_iclabel_subcomp.set, because that file already has the 2 rejected
components physically removed (pop_subcomp shrinks icaweights from 64->62
rows) -- there's no way to recover their topographies from the final
cleaned dataset alone.
"""
from __future__ import annotations

import sys
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

from eegprep.functions.popfunc.pop_loadset import pop_loadset
from eegprep.functions.sigprocfunc.topoplot import topoplot
from eegprep.plugins.ICLabel.eeg_icflag import eeg_icflag
from eegprep.plugins.ICLabel.pop_iclabel import pop_iclabel

ROOT = Path(__file__).resolve().parent.parent
CKPT = ROOT / "data" / "eeg" / "p3" / "cp06_ica.set"
OUT_PNG = Path(__file__).resolve().parent / "output" / "p3_ica_components.png"

CLASSES = ["Brain", "Muscle", "Eye", "Heart", "Line", "Channel", "Other"]
THRESH = np.array([[0, 0], [0.7, 1], [0.7, 1], [0.7, 1], [0.7, 1], [0.7, 1], [0, 0]])


def main():
    print(f"Loading {CKPT} ...")
    eeg = pop_loadset(str(CKPT))

    print("Running ICLabel (fresh, on all 64 components)...")
    eeg = pop_iclabel(eeg, "default", gui=False)
    eeg = eeg_icflag(eeg, THRESH)

    classifications = np.asarray(eeg["etc"]["ic_classification"]["ICLabel"]["classifications"])
    rejected = set(np.where(eeg["reject"]["gcompreject"])[0].tolist())
    comp_class = np.argmax(classifications, axis=1)

    icawinv = np.asarray(eeg["icawinv"])  # [nbchan x ncomps]
    chanlocs = [dict(c) for c in eeg["chanlocs"]]
    n_comps = icawinv.shape[1]

    n_cols = 8
    n_rows = int(np.ceil(n_comps / n_cols))
    fig, axes = plt.subplots(n_rows, n_cols, figsize=(2.0 * n_cols, 2.3 * n_rows))

    for i in range(n_rows * n_cols):
        ax = axes.flat[i]
        if i >= n_comps:
            ax.axis("off")
            continue

        _, Zi, _plotrad, _xi, _yi = topoplot(icawinv[:, i], chanlocs, noplot="on", gridscale=32)
        vmax = np.nanmax(np.abs(Zi))
        ax.imshow(Zi, cmap="RdBu_r", vmin=-vmax, vmax=vmax, origin="lower")
        ax.set_xticks([])
        ax.set_yticks([])

        label = f"IC{i + 1}\n{CLASSES[comp_class[i]]} {classifications[i, comp_class[i]]:.2f}"
        is_rejected = i in rejected
        ax.set_title(label, fontsize=7, color="crimson" if is_rejected else "black",
                     fontweight="bold" if is_rejected else "normal")
        for spine in ax.spines.values():
            spine.set_visible(is_rejected)
            spine.set_edgecolor("crimson")
            spine.set_linewidth(2)

    fig.suptitle(
        f"P3: ICA decomposition ({n_comps} components) -- red = flagged & removed as artifacts "
        f"({len(rejected)}/{n_comps})",
        fontsize=13,
    )
    fig.tight_layout(rect=(0, 0, 1, 0.97))
    OUT_PNG.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUT_PNG, dpi=150)
    print(f"Saved: {OUT_PNG}")


if __name__ == "__main__":
    main()
