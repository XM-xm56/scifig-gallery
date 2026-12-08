from __future__ import annotations

import colorsys
import math
from pathlib import Path

import numpy as np
from PIL import Image

from figpipe.models import ColorFamily, ColorSwatch


def _rgb_to_lab(rgb: np.ndarray) -> np.ndarray:
    """Vectorized sRGB [0..255] -> CIE LAB conversion for perceptual color clustering."""
    srgb = rgb.astype(np.float64) / 255.0
    mask = srgb > 0.04045
    linear = np.where(mask, ((srgb + 0.055) / 1.055) ** 2.4, srgb / 12.92)

    # D65 illuminant matrix
    xyz_matrix = np.array(
        [
            [0.4124564, 0.3575761, 0.1804375],
            [0.2126729, 0.7151522, 0.0721750],
            [0.0193339, 0.1191920, 0.9503041],
        ]
    )
    xyz = linear @ xyz_matrix.T
    xyz /= np.array([0.95047, 1.00000, 1.08883])

    eps = 216.0 / 24389.0
    kappa = 24389.0 / 27.0
    f = np.where(xyz > eps, np.cbrt(xyz), (kappa * xyz + 16.0) / 116.0)

    l_val = 116.0 * f[:, 1] - 16.0
    a_val = 500.0 * (f[:, 0] - f[:, 1])
    b_val = 200.0 * (f[:, 1] - f[:, 2])
    return np.stack([l_val, a_val, b_val], axis=1)


def _kmeans_lab(points_lab: np.ndarray, points_rgb: np.ndarray, k: int = 6, max_iter: int = 24) -> list[tuple[np.ndarray, int]]:
    """Deterministic K-Means++ in CIE LAB space without requiring scikit-learn."""
    n = len(points_lab)
    if n == 0:
        return []
    k = min(k, n)
    rng = np.random.default_rng(42)

    # K-Means++ initialization
    centers = np.empty((k, 3), dtype=np.float64)
    first_idx = int(rng.integers(0, n))
    centers[0] = points_lab[first_idx]
    closest_dist_sq = np.sum((points_lab - centers[0]) ** 2, axis=1)

    for c_idx in range(1, k):
        total = float(np.sum(closest_dist_sq))
        if total <= 1e-9:
            centers[c_idx] = points_lab[int(rng.integers(0, n))]
            continue
        probs = closest_dist_sq / total
        chosen = int(rng.choice(n, p=probs))
        centers[c_idx] = points_lab[chosen]
        dist_sq = np.sum((points_lab - centers[c_idx]) ** 2, axis=1)
        closest_dist_sq = np.minimum(closest_dist_sq, dist_sq)

    labels = np.zeros(n, dtype=np.int32)
    for _ in range(max_iter):
        dists = np.sum((points_lab[:, None, :] - centers[None, :, :]) ** 2, axis=2)
        new_labels = np.argmin(dists, axis=1)
        if np.array_equal(new_labels, labels):
            break
        labels = new_labels
        for c_idx in range(k):
            mask = labels == c_idx
            if np.any(mask):
                centers[c_idx] = np.mean(points_lab[mask], axis=0)

    clusters: list[tuple[np.ndarray, np.ndarray, int]] = []
    for c_idx in range(k):
        mask = labels == c_idx
        count = int(np.sum(mask))
        if count > 0:
            med_rgb = np.median(points_rgb[mask], axis=0)
            clusters.append((centers[c_idx], med_rgb, count))

    clusters.sort(key=lambda item: item[2], reverse=True)

    # Merge visually indistinguishable clusters (DeltaE < 11)
    merged: list[tuple[np.ndarray, np.ndarray, int]] = []
    for lab_c, rgb_c, cnt in clusters:
        did_merge = False
        for idx, (m_lab, m_rgb, m_cnt) in enumerate(merged):
            delta_e = float(np.linalg.norm(lab_c - m_lab))
            if delta_e < 11.0:
                total_cnt = m_cnt + cnt
                blended_rgb = (m_rgb * m_cnt + rgb_c * cnt) / total_cnt
                blended_lab = (m_lab * m_cnt + lab_c * cnt) / total_cnt
                merged[idx] = (blended_lab, blended_rgb, total_cnt)
                did_merge = True
                break
        if not did_merge:
            merged.append((lab_c, rgb_c, cnt))

    merged.sort(key=lambda item: item[2], reverse=True)
    return [(rgb_c, cnt) for _, rgb_c, cnt in merged]


def extract_palette_and_family(image_path: Path, top_k: int = 5) -> tuple[list[ColorSwatch], ColorFamily]:
    """
    Extracts Top-5 non-background academic colors from a diagram image
    and classifies the overall color family for instant faceted filtering.
    """
    with Image.open(image_path) as img:
        rgba = img.convert("RGBA")
        rgba.thumbnail((260, 260), Image.Resampling.BILINEAR)
        arr = np.array(rgba)

    alpha = arr[:, :, 3]
    rgb = arr[:, :, :3][alpha > 128]
    if len(rgb) == 0:
        fallback = [ColorSwatch(hex="#334155", rgb=[51, 65, 85], ratio=1.0)]
        return fallback, "monochrome"

    lab = _rgb_to_lab(rgb)
    lightness = lab[:, 0]
    chroma = np.hypot(lab[:, 1], lab[:, 2])

    # Strip pure/near-white paper background and near-black text strokes
    fg_mask = ~((lightness > 93.0) & (chroma < 7.5)) & ~(lightness < 14.0)
    fg_rgb = rgb[fg_mask]
    fg_lab = lab[fg_mask]

    # Prefer chromatic accent pixels when diagram has color blocks/arrows
    chromatic_mask = np.hypot(fg_lab[:, 1], fg_lab[:, 2]) > 9.0 if len(fg_lab) > 0 else np.array([], dtype=bool)
    chromatic_ratio = float(np.sum(chromatic_mask)) / max(1, len(fg_lab))

    if chromatic_ratio >= 0.06 and int(np.sum(chromatic_mask)) >= 80:
        sample_rgb = fg_rgb[chromatic_mask]
        sample_lab = fg_lab[chromatic_mask]
    elif len(fg_rgb) >= 50:
        sample_rgb = fg_rgb
        sample_lab = fg_lab
    else:
        sample_rgb = rgb
        sample_lab = lab

    if len(sample_rgb) > 12000:
        rng = np.random.default_rng(42)
        idx = rng.choice(len(sample_rgb), size=12000, replace=False)
        sample_rgb = sample_rgb[idx]
        sample_lab = sample_lab[idx]

    raw_clusters = _kmeans_lab(sample_lab, sample_rgb, k=max(7, top_k + 2))
    selected = raw_clusters[:top_k]
    total_count = sum(cnt for _, cnt in selected) or 1

    swatches: list[ColorSwatch] = []
    for rgb_float, cnt in selected:
        r, g, b = [int(max(0, min(255, round(v)))) for v in rgb_float]
        hex_code = f"#{r:02X}{g:02X}{b:02X}"
        swatches.append(ColorSwatch(hex=hex_code, rgb=[r, g, b], ratio=cnt / total_count))

    family = classify_color_family(swatches, chromatic_ratio=chromatic_ratio)
    return swatches, family


def classify_color_family(swatches: list[ColorSwatch], chromatic_ratio: float = 0.2) -> ColorFamily:
    """Maps a 5-color palette into one of the 7 academic color family facets."""
    if not swatches or chromatic_ratio < 0.025:
        return "monochrome"

    hsv_items: list[tuple[float, float, float, float]] = []
    for sw in swatches:
        r, g, b = [c / 255.0 for c in sw.rgb]
        h, s, v = colorsys.rgb_to_hsv(r, g, b)
        hsv_items.append((h * 360.0, s, v, sw.ratio))

    avg_sat = sum(s * w for _, s, _, w in hsv_items)
    avg_val = sum(v * w for _, _, v, w in hsv_items)

    if avg_sat < 0.12:
        return "monochrome"

    has_blue = any(185 <= h <= 250 and s >= 0.20 and w >= 0.10 for h, s, _, w in hsv_items)
    has_warm = any((h <= 48 or h >= 340) and s >= 0.22 and w >= 0.08 for h, s, _, w in hsv_items)
    has_teal = any(150 <= h < 195 and s >= 0.18 and w >= 0.10 for h, s, _, w in hsv_items)
    has_purple = any(250 < h <= 325 and s >= 0.18 and w >= 0.08 for h, s, _, w in hsv_items)

    if has_blue and has_warm:
        return "blue_orange"
    if has_teal and has_purple:
        return "teal_purple"
    if avg_val >= 0.84 and 0.14 <= avg_sat <= 0.42:
        return "pastel"
    if 0.12 <= avg_sat <= 0.34 and avg_val < 0.84:
        return "morandi"
    if has_blue and not has_warm:
        return "academic_blue"
    if has_warm and not has_blue:
        return "warm_earth"
    return "academic_blue"
