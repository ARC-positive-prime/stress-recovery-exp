"""
Filter OASIS_database_2016 images by valence/arousal into a neutral image folder.

OASIS.csv rates each image on a 1-7 scale for Valence_mean (unpleasant -> pleasant)
and Arousal_mean (calm -> excited). "Neutral" here means valence near the midpoint
and low arousal — everyday, non-emotionally-charged content.

Run:
    python filter_oasis_neutral.py --valence-min 3.5 --valence-max 4.5 --arousal-max 3.5
"""

from __future__ import annotations

import argparse
import csv
import logging
import shutil
from pathlib import Path

OASIS_DIR = Path(r"C:\Users\ARCLP\Documents\Image dataset\OASIS_database_2016")
CSV_PATH  = OASIS_DIR / "OASIS.csv"
IMAGES_DIR = OASIS_DIR / "images"
DEFAULT_OUT_DIR = OASIS_DIR / "images_neutral_filtered"

MANIFEST_FIELDS = ["theme", "filename", "valence_mean", "arousal_mean"]


def filter_neutral(
    valence_min: float,
    valence_max: float,
    arousal_max: float,
) -> list[dict]:
    with open(CSV_PATH, encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))

    matched = []
    for row in rows:
        valence = float(row["Valence_mean"])
        arousal = float(row["Arousal_mean"])
        if valence_min <= valence <= valence_max and arousal <= arousal_max:
            matched.append({
                "theme": row["Theme"].strip(),
                "valence_mean": valence,
                "arousal_mean": arousal,
            })
    return matched


def copy_neutral_set(matched: list[dict], out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)

    manifest_path = out_dir / "manifest.csv"
    n_copied = 0
    n_missing = 0

    with open(manifest_path, "w", newline="", encoding="utf-8") as mf:
        writer = csv.DictWriter(mf, fieldnames=MANIFEST_FIELDS)
        writer.writeheader()

        for entry in matched:
            candidates = list(IMAGES_DIR.glob(entry["theme"] + ".*"))
            if not candidates:
                logging.warning("No image file found for theme '%s'", entry["theme"])
                n_missing += 1
                continue

            src = candidates[0]
            dst = out_dir / src.name
            shutil.copy2(src, dst)
            writer.writerow({
                "theme": entry["theme"],
                "filename": src.name,
                "valence_mean": entry["valence_mean"],
                "arousal_mean": entry["arousal_mean"],
            })
            n_copied += 1

    logging.info("Copied %d images to %s (manifest: %s)", n_copied, out_dir, manifest_path)
    if n_missing:
        logging.warning("%d themes matched the filter but had no corresponding image file.", n_missing)


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--valence-min", type=float, default=3.5)
    parser.add_argument("--valence-max", type=float, default=4.5)
    parser.add_argument("--arousal-max", type=float, default=3.5)
    parser.add_argument("--out-dir", default=str(DEFAULT_OUT_DIR))
    args = parser.parse_args()

    matched = filter_neutral(args.valence_min, args.valence_max, args.arousal_max)
    logging.info(
        "Filter valence in [%.2f, %.2f], arousal <= %.2f: %d of 900 images matched.",
        args.valence_min, args.valence_max, args.arousal_max, len(matched),
    )

    copy_neutral_set(matched, Path(args.out_dir))


if __name__ == "__main__":
    main()
