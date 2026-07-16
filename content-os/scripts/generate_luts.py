"""Generate the V0.5 starter LUTs (task 5.3).

These are authored transforms, not sourced/licensed assets, so they can
live in the repo directly. Run once; the .cube outputs in library/luts/
are the actual runtime assets — this script doesn't need to run again
unless the look itself changes.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np

LUT_SIZE = 17
OUT_DIR = Path(__file__).resolve().parent.parent / "library" / "luts"


def _clamp01(x: np.ndarray) -> np.ndarray:
    return np.clip(x, 0.0, 1.0)


def teal_orange_outdoor(r: np.ndarray, g: np.ndarray, b: np.ndarray):
    """Split-tone: push shadows teal, highlights orange — classic outdoor
    action-cam look."""
    luma = 0.299 * r + 0.587 * g + 0.114 * b
    shadow_w = 1.0 - luma
    highlight_w = luma

    r2 = r - 0.15 * shadow_w + 0.12 * highlight_w
    g2 = g + 0.04 * shadow_w + 0.02 * highlight_w
    b2 = b + 0.14 * shadow_w - 0.14 * highlight_w
    # Mild contrast boost around midpoint.
    contrast = 1.08
    r2 = (r2 - 0.5) * contrast + 0.5
    g2 = (g2 - 0.5) * contrast + 0.5
    b2 = (b2 - 0.5) * contrast + 0.5
    return _clamp01(r2), _clamp01(g2), _clamp01(b2)


def warm_sunset(r: np.ndarray, g: np.ndarray, b: np.ndarray):
    """Uniform warm shift with a small contrast lift."""
    r2 = r * 1.08 + 0.02
    g2 = g * 1.02
    b2 = b * 0.90
    contrast = 1.06
    r2 = (r2 - 0.5) * contrast + 0.5
    g2 = (g2 - 0.5) * contrast + 0.5
    b2 = (b2 - 0.5) * contrast + 0.5
    return _clamp01(r2), _clamp01(g2), _clamp01(b2)


def write_cube(name: str, title: str, transform, size: int = LUT_SIZE) -> Path:
    axis = np.linspace(0.0, 1.0, size)
    lines = [f'TITLE "{title}"', f"LUT_3D_SIZE {size}",
             "DOMAIN_MIN 0.0 0.0 0.0", "DOMAIN_MAX 1.0 1.0 1.0"]
    # .cube ordering: red fastest, then green, then blue.
    for b in axis:
        for g in axis:
            for r in axis:
                r2, g2, b2 = transform(np.array(r), np.array(g), np.array(b))
                lines.append(f"{float(r2):.6f} {float(g2):.6f} {float(b2):.6f}")

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    out_path = OUT_DIR / f"{name}.cube"
    out_path.write_text("\n".join(lines) + "\n")
    return out_path


if __name__ == "__main__":
    write_cube("teal_orange_outdoor", "Teal Orange Outdoor", teal_orange_outdoor)
    write_cube("warm_sunset", "Warm Sunset", warm_sunset)
    print(f"Wrote LUTs to {OUT_DIR}")
