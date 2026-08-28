"""
Generate the "sham" image condition: Fourier phase-scrambled versions of the
exact images shown in the positive, negative, and neutral conditions.

For each real condition, this reuses image_viewing._build_fixed_sequence()
with the same IMAGE_DURATION/VIEWING_PHASE_DURATION the real task uses, so
the source images scrambled here are exactly the ones a participant would
actually see in that condition (deduplicated) — not an arbitrary subsample.

Each source image's amplitude spectrum is preserved per RGB channel (so
overall luminance/contrast/spatial-frequency content is retained) while the
phase spectrum is randomized with a single shared random field across
channels (avoids chromatic-noise artifacts) and the DC bin is left untouched
(exact mean-luminance preservation). Selection of *which* real images to
scramble is deterministic (governed by the same fixed-seed pipeline as the
real conditions); the phase randomization is seeded per-image so re-running
this script reproduces the same output.

Output layout (consumed by image_viewing._IMAGE_SETS["sham"]):
    sham_images/positive/<subcat>__<stem>_scrambled.png
    sham_images/negative/<subcat>__<stem>_scrambled.png
    sham_images/neutral/<subcat>__<stem>_scrambled.png

Run:
    python generate_sham_images.py --out-dir sham_images
"""

from __future__ import annotations

import argparse
import hashlib
import logging
from pathlib import Path

import numpy as np
from PIL import Image

from config import image_set as _resolve_image_set
from image_viewing import (
    _collect_images,
    _build_fixed_sequence,
    IMAGE_DURATION,
    ISI_DURATION,
    VIEWING_PHASE_DURATION,
)


def _seed_for_path(path: Path) -> int:
    """Deterministic per-image seed derived from its path, for reproducible scrambling."""
    digest = hashlib.sha256(str(path).encode("utf-8")).hexdigest()
    return int(digest, 16) % (2**32)


def fourier_phase_scramble(image_path: Path) -> Image.Image:
    """
    Randomize an image's phase spectrum while preserving its per-channel
    amplitude spectrum (and thus luminance/contrast/spatial-frequency
    content), destroying recognizable structure.
    """
    img = Image.open(image_path).convert("RGB")
    arr = np.array(img).astype(np.float64)
    h, w, c = arr.shape

    rng = np.random.default_rng(_seed_for_path(image_path))

    # One shared random phase field (rfft2 layout) reused across R/G/B so
    # color structure stays coherent rather than introducing chromatic noise.
    phase = rng.uniform(0, 2 * np.pi, size=(h, w // 2 + 1))
    phase[0, 0] = 0.0  # preserve DC (mean luminance) exactly

    out = np.zeros_like(arr)
    for ch in range(c):
        channel = arr[..., ch]
        amp = np.abs(np.fft.rfft2(channel))
        recon = np.fft.irfft2(amp * np.exp(1j * phase), s=channel.shape)
        out[..., ch] = recon

    out = np.clip(out, 0, 255).astype(np.uint8)
    return Image.fromarray(out)


def _unique_real_images(condition: str) -> list[tuple[Path, str]]:
    """
    The deduplicated set of (path, subcategory) images that would actually be
    shown in `condition`'s real viewing block, using the same deterministic
    sequence builder and duration budget as the live task.
    """
    cfg = _resolve_image_set(condition)
    pool = _collect_images(cfg["base_dir"], cfg["categories"])
    sequence = _build_fixed_sequence(pool, IMAGE_DURATION, ISI_DURATION, VIEWING_PHASE_DURATION)

    seen: dict[Path, str] = {}
    for subcat, path in sequence:
        seen.setdefault(path, subcat)
    return list(seen.items())


def generate_sham_set(out_dir: Path) -> None:
    for condition in ("positive", "negative", "neutral"):
        selected = _unique_real_images(condition)

        cond_out = out_dir / condition
        cond_out.mkdir(parents=True, exist_ok=True)

        for src_path, subcat in selected:
            scrambled = fourier_phase_scramble(src_path)
            out_name = f"{subcat}__{src_path.stem}_scrambled.png"
            scrambled.save(cond_out / out_name)

        logging.info(
            "Condition '%s': scrambled %d unique real-shown images to %s",
            condition, len(selected), cond_out,
        )


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir", default="stimuli/sham_images",
                         help="Output directory for the sham image set "
                              "(default matches config.example.json's sham.base_dir).")
    args = parser.parse_args()

    generate_sham_set(Path(args.out_dir))


if __name__ == "__main__":
    main()
