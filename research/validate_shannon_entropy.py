"""
Validate hrv.py's _compute_shannon_entropy() against known-ground-truth
signals, mirroring c:\\Users\\ARCLP\\Downloads\\shannon.m's own validation
approach (a low-uncertainty sine wave vs. a high-uncertainty noise signal).

hrv.py's function is written for RR-interval data (ms), hardcoded to bin
over a fixed 300-2000ms range (ENTROPY_RANGE_MS) so entropy is comparable
across recording windows -- see that module's docstring for why. To run our
ACTUAL production function (not a reimplementation) on the MATLAB script's
generic test signals, each signal is linearly rescaled into 300-2000ms using
its own min/max, exactly mirroring what MATLAB's histcounts(signal, numBins)
auto-ranging does for each signal independently in shannon.m. This rescaling
does not change the entropy result: Shannon entropy of a binned histogram
depends only on the relative SHAPE of a signal's own value distribution
(how concentrated vs. spread the probability mass is across its own bins),
not on the absolute units/scale used to label the bins -- an affine
rescaling to a different range does not change how mass is distributed
across a fixed number of bins spanning that signal's own range.

Ground truth (from shannon.m and general signal theory):
  - signalLow = sin(2*pi*t/100) + small noise: a sine wave's amplitude
    distribution is U-shaped/arcsine (concentrated near +-1, the endpoints
    where dx/dt is smallest) -> most histogram mass piles into just 2-3 bins
    near the edges -> LOW entropy.
  - signalHigh = randn(N): Gaussian noise's distribution is unimodal but
    genuinely spread across many bins with non-trivial probability -> HIGHER
    entropy than the concentrated sine-wave case.
  Expect: entropy(signalLow) < entropy(signalHigh).
"""
from __future__ import annotations

import numpy as np

from hrv import _compute_shannon_entropy, ENTROPY_BINS, ENTROPY_RANGE_MS

np.random.seed(0)  # reproducible, matches shannon.m's deterministic intent

N = 1000
t = np.arange(1, N + 1)

signal_low = np.sin(2 * np.pi * t / 100) + 0.1 * np.random.randn(N)
signal_high = np.random.randn(N)


def rescale_to_entropy_range(signal: np.ndarray) -> np.ndarray:
    """Affine map signal's own [min, max] -> ENTROPY_RANGE_MS, mirroring
    MATLAB histcounts' per-signal auto-ranging in shannon.m."""
    lo, hi = ENTROPY_RANGE_MS
    s_min, s_max = signal.min(), signal.max()
    return lo + (signal - s_min) * (hi - lo) / (s_max - s_min)


rr_low = rescale_to_entropy_range(signal_low)
rr_high = rescale_to_entropy_range(signal_high)

result_low = _compute_shannon_entropy(rr_low)
result_high = _compute_shannon_entropy(rr_high)

print("=== Running hrv.py's ACTUAL _compute_shannon_entropy() on known-ground-truth signals ===")
print(f"(N={N}, ENTROPY_BINS={ENTROPY_BINS}, ENTROPY_RANGE_MS={ENTROPY_RANGE_MS})\n")
print(f"signalLow  (sine + small noise) -> shannon_entropy_bits={result_low['shannon_entropy_bits']:.4f}, "
      f"shannon_entropy_norm={result_low['shannon_entropy_norm']:.4f}")
print(f"signalHigh (pure Gaussian noise) -> shannon_entropy_bits={result_high['shannon_entropy_bits']:.4f}, "
      f"shannon_entropy_norm={result_high['shannon_entropy_norm']:.4f}")

print()
passed = result_low["shannon_entropy_bits"] < result_high["shannon_entropy_bits"]
print(f"Expected: entropy(signalLow) < entropy(signalHigh)")
print(f"Result:   {result_low['shannon_entropy_bits']:.4f} < {result_high['shannon_entropy_bits']:.4f}  "
      f"=> {'PASS' if passed else 'FAIL'}")

# ---------------------------------------------------------------------
# Cross-check: reproduce shannon.m's own algorithm directly (30 bins,
# each signal's own natural range, no ms-rescaling) to confirm hrv.py's
# formula and shannon.m's formula agree on the qualitative result
# independent of the rescaling step above.
# ---------------------------------------------------------------------
def matlab_style_entropy(signal: np.ndarray, num_bins: int = 30) -> float:
    counts, _ = np.histogram(signal, bins=num_bins)
    probs = counts[counts > 0] / counts.sum()
    return -np.sum(probs * np.log2(probs))


ml_low = matlab_style_entropy(signal_low)
ml_high = matlab_style_entropy(signal_high)
print()
print("=== Cross-check: shannon.m's own algorithm (30 bins, signal's own range, no rescaling) ===")
print(f"entropyLow  = {ml_low:.4f} bits")
print(f"entropyHigh = {ml_high:.4f} bits")
print(f"Result: {ml_low:.4f} < {ml_high:.4f} => {'PASS' if ml_low < ml_high else 'FAIL'}")
