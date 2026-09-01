"""
Central, machine-specific configuration.

All paths and display/hardware settings that differ between machines live in
`config.json` at the repo root (gitignored — each researcher creates their
own from `config.example.json`). Everything else in this repo imports from
here instead of hardcoding paths or editing source constants.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Optional

REPO_ROOT = Path(__file__).resolve().parent

_CONFIG_PATH = REPO_ROOT / "config.json"
_EXAMPLE_PATH = REPO_ROOT / "config.example.json"


def _resolve(path_str: Optional[str]) -> Optional[Path]:
    """Relative paths resolve against REPO_ROOT; absolute paths pass through."""
    if path_str is None:
        return None
    p = Path(path_str)
    return p if p.is_absolute() else (REPO_ROOT / p)


def _load_raw() -> dict:
    if not _CONFIG_PATH.exists():
        raise FileNotFoundError(
            f"Missing {_CONFIG_PATH}.\n"
            f"Copy config.example.json to config.json and fill in your "
            f"image-dataset paths before running the experiment."
        )
    with open(_CONFIG_PATH, encoding="utf-8") as f:
        return json.load(f)


_raw = _load_raw()

DATA_DIR: Path = _resolve(_raw.get("data_dir", "data"))

_display = _raw.get("display", {})
FULLSCREEN: bool = _display.get("fullscreen", True)
SCREEN_SIZE: list[int] = _display.get("screen_size", [1920, 1080])
SCREEN_NUMBER: int = _display.get("screen", 0)

_hardware = _raw.get("hardware", {})
REQUIRE_LSL: bool = _hardware.get("require_lsl", True)

# Single folder holding one subfolder per condition (positive / negative /
# neutral / sham), e.g. the pre-sorted image bundle downloaded from the link
# in the README. Individual conditions can still be pointed elsewhere via an
# `image_sets` entry (see below), which overrides this.
IMAGE_ROOT: Optional[Path] = _resolve(_raw.get("image_root"))

# Optional per-condition overrides. Each entry may set:
#   "base_dir"   — a flat folder of images for that condition, or
#   "categories" — either a list of subfolder names under base_dir, or a
#                  {source: dir} map to pool several folders (legacy form).
# Anything not listed here falls back to IMAGE_ROOT/<name>.
_IMAGE_SETS_RAW: dict = _raw.get("image_sets", {})


def image_set(name: str) -> dict:
    """Resolve one image-set entry to absolute/repo-relative Paths. Raises
    with a clear, actionable message if the entry or its directories are
    missing."""
    entry = _IMAGE_SETS_RAW.get(name, {})
    base_dir = _resolve(entry.get("base_dir"))
    categories = entry.get("categories")

    if isinstance(categories, dict):
        # legacy pooled form: {source_name: dir}
        resolved_categories = {k: _resolve(v) for k, v in categories.items()}
        for source, d in resolved_categories.items():
            if not d.exists():
                raise FileNotFoundError(
                    f"config.json image_sets.{name}.categories.{source} "
                    f"points to a missing directory: {d}"
                )
        return {"base_dir": None, "categories": resolved_categories}

    if base_dir is None:
        if IMAGE_ROOT is None:
            raise FileNotFoundError(
                f"Can't locate the '{name}' image condition: set \"image_root\" "
                f"in config.json to the folder containing positive/ negative/ "
                f"neutral/ sham/, or add an image_sets.{name}.base_dir entry."
            )
        base_dir = IMAGE_ROOT / name

    if not base_dir.exists():
        raise FileNotFoundError(
            f"The '{name}' image folder is missing: {base_dir}. Fix "
            f"\"image_root\" or image_sets.{name}.base_dir in config.json."
        )

    if categories is None:
        # flat folder: every image file directly inside base_dir
        return {"base_dir": base_dir, "categories": None}
    return {"base_dir": base_dir, "categories": list(categories)}


def validate_image_set(name: str, min_images: int) -> None:
    """Raise a clear error if the named condition doesn't have enough images
    on disk. Called at experiment startup so failures happen before any
    window opens, not mid-session."""
    from image_viewing import IMAGE_EXTENSIONS  # local import avoids a cycle

    resolved = image_set(name)
    base_dir = resolved["base_dir"]
    categories = resolved["categories"]
    count = 0
    if base_dir is not None and categories is None:
        count = sum(
            1 for p in base_dir.iterdir()
            if p.is_file() and p.suffix.lower() in IMAGE_EXTENSIONS
        )
    elif base_dir is not None:
        for cat in categories:
            d = base_dir / cat
            if d.exists():
                count += sum(1 for p in d.iterdir() if p.suffix.lower() in IMAGE_EXTENSIONS)
    else:
        for d in categories.values():
            count += sum(1 for p in d.rglob("*") if p.suffix.lower() in IMAGE_EXTENSIONS)

    if count < min_images:
        raise FileNotFoundError(
            f"Image set '{name}' only has {count} usable images on disk; "
            f"the viewing phase needs at least {min_images}. Check the "
            f"'{name}' paths in config.json."
        )


logging.info("Loaded config from %s", _CONFIG_PATH)
