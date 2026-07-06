# Neutral image supplementation (GAPED + OASIS)

## Problem

The image-viewing task's "neutral" condition originally drew only from GAPED's `N` folder. That folder lists 90 files, but one entry is `Thumbs.db` (a Windows folder-view cache, not an image) — leaving **89 usable images**. A 5-minute viewing block at 2s/image needs ~150 unique images to avoid within-session repeats, so GAPED alone falls well short.

## Source: OASIS_database_2016

`OASIS_database_2016` (`C:\Users\ARCLP\Documents\Image dataset\OASIS_database_2016\`) ships 900 images plus `OASIS.csv`, which rates every image on a 1–7 scale for `Valence_mean` (unpleasant → pleasant) and `Arousal_mean` (calm → excited). This was used to select a "neutral" subset — valence near the scale's midpoint and low arousal — to supplement GAPED.

## Step 1 — automated valence/arousal filter

Script: `filter_oasis_neutral.py`

Filter: **valence ∈ [3.5, 4.5] AND arousal ≤ 3.5**, applied to all 900 rows of `OASIS.csv`.

Rationale for these cutoffs:
- The scale's true midpoint is 4 (1 = very unpleasant, 7 = very pleasant); a ±0.5 band around it selects images rated neither pleasant nor unpleasant. It's also close to the dataset's own center of mass (overall mean valence 4.33, median 4.52), so the band isn't an arbitrary cut that excludes most of the dataset.
- Cross-checked for consistency against GAPED's own neutral norms (`GAPED\N.txt`, 0–100 scale): GAPED's neutral valence ratings also cluster near its own scale midpoint (~50), so both neutral sources are picking out the same underlying concept ("centered on the scale's neutral point"), just on different rating scales.
- A tight ±0.5 band (rather than a looser ±1) avoids pulling in mildly-pleasant/unpleasant images that would blur the contrast between the neutral condition and the positive/negative conditions.
- Arousal ≤ 3.5 sits just below OASIS's overall arousal mean (3.67) and median (3.73) — valence alone doesn't guarantee "unremarkable": an image can have neutral valence but still be visually arousing/attention-grabbing, which would confound a passive-viewing neutral condition. Capping arousal selects the calmer half of the distribution.

This filter matched **140 of 900 images**, copied into `images_neutral_filtered/` (with a `manifest.csv` recording each image's theme, filename, and valence/arousal scores for provenance).

## Step 2 — manual curation

The automated filter selects on numeric ratings only, so it can still pass images with latent thematic content that a passive neutral-viewing condition shouldn't include — e.g. depictions of alcohol, prison/police/soldiers, physical distress (sad/depressed/miserable/frustrated poses and faces), destruction/cemetery/desert scenes, and similar categories whose valence/arousal ratings happen to average out to "neutral" across raters despite having identifiable content.

These were manually reviewed and removed from the 140 automated candidates. The final curated set — **96 images** — is stored at:

```
C:\Users\ARCLP\Documents\Image dataset\OASIS_database_2016\images_neutral_filtered_manual_filtered\
```

## Step 3 — integration into the experiment

`image_viewing.py`'s `"neutral"` entry in `_IMAGE_SETS` now pools evenly from **two** sources instead of one:

```python
"neutral": {
    "base_dir":   None,
    "categories": {
        "gaped": Path(r"...\GAPED\N"),                                          # 89 images
        "oasis": Path(r"...\OASIS_database_2016\images_neutral_filtered_manual_filtered"),  # 96 images
    },
},
```

`_collect_images()` was extended to accept a `dict[str, Path]` for `categories` — each value is an independent, already-absolute directory, rather than a subfolder name joined under a shared `base_dir`. This lets two sources living in unrelated parent directories be pooled as if they were subcategories of one condition, with no change to the rest of the pipeline (`_build_fixed_sequence`, `_order_for_participant`, `run_viewing_phase`): the existing even-pooling logic (`n_per_cat = n_trials_needed // len(pool)`) automatically splits neutral trials 50/50 between GAPED and OASIS.

Combined pool size: **185 unique images** (89 + 96) — comfortably covers the ~150 needed for a 5-minute block with no repeats, verified directly: for a 300s/2.5s-per-trial block, `_build_fixed_sequence` produces 122 trials, split 61 GAPED / 61 OASIS.
