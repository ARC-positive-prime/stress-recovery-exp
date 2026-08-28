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

_IMAGE_SETS_RAW: dict = _raw.get("image_sets", {})


def image_set(name: str) -> dict:
    """Resolve one image-set entry from config.json to absolute/repo-relative
    Paths. Raises with a clear, actionable message if the entry or its
    directories are missing."""
    if name not in _IMAGE_SETS_RAW:
        raise KeyError(
            f"No image_sets.{name!r} entry in config.json. "
            f"Available: {sorted(_IMAGE_SETS_RAW)}"
        )
    entry = _IMAGE_SETS_RAW[name]
    base_dir = _resolve(entry.get("base_dir"))
    categories = entry.get("categories")

    if isinstance(categories, dict):
        # neutral-style: {source_name: dir}
        resolved_categories = {k: _resolve(v) for k, v in categories.items()}
        for source, d in resolved_categories.items():
            if not d.exists():
                raise FileNotFoundError(
                    f"config.json image_sets.{name}.categories.{source} "
                    f"points to a missing directory: {d}"
                )
        return {"base_dir": None, "categories": resolved_categories}

    if base_dir is None or not base_dir.exists():
        raise FileNotFoundError(
            f"config.json image_sets.{name}.base_dir points to a missing "
            f"directory: {base_dir}. Fix this path before running the "
            f"'{name}' condition."
        )
    return {"base_dir": base_dir, "categories": list(categories)}


def validate_image_set(name: str, min_images: int) -> None:
    """Raise a clear error if the named condition doesn't have enough images
    on disk. Called at experiment startup so failures happen before any
    window opens, not mid-session."""
    from image_viewing import IMAGE_EXTENSIONS  # local import avoids a cycle

    resolved = image_set(name)
    count = 0
    if resolved["base_dir"] is not None:
        for cat in resolved["categories"]:
            d = resolved["base_dir"] / cat
            if d.exists():
                count += sum(1 for p in d.iterdir() if p.suffix.lower() in IMAGE_EXTENSIONS)
    else:
        for d in resolved["categories"].values():
            count += sum(1 for p in d.rglob("*") if p.suffix.lower() in IMAGE_EXTENSIONS)

    if count < min_images:
        raise FileNotFoundError(
            f"Image set '{name}' only has {count} usable images on disk; "
            f"the viewing phase needs at least {min_images}. Check the "
            f"'{name}' paths in config.json."
        )


logging.info("Loaded config from %s", _CONFIG_PATH)
