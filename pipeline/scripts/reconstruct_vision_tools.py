#!/usr/bin/env python3
"""
High-Precision Vision Grounding, Pixel Calibration, Patch Cropping, and
Visual Diff Scoring Tools for 1:1 Scientific Figure Reconstruction.

Subcommands:
  1. make-grid <orig_img> <out_grid_img>
     Draws an exact 0..1000 coordinate ruler border + subtle 100-unit guide grid
     onto a copy of the reference image so VLMs read coordinates to ~1% accuracy.

  2. calibrate-and-crop <orig_img> <scene_json> <out_json> <patch_dir>
     Samples exact RGB fills & text ink colors from the clean un-gridded original
     pixels, ensures readable contrast, calibrates backgroundHex, and crops all
     declared `imagePatches` into crisp PNG data URLs for both PPTX & Visio.

  3. compare-render <orig_img> <render_img> <out_compare_img>
     Computes global visual similarity (0..100%) and 4x2 regional mismatch scores
     between the original image and the PowerPoint/Visio COM rendered PNG, and
     creates a vertically-stacked ruled comparison sheet (Original top, Render
     bottom, identical 0..1000 X/Y ticks) for Round-2/Round-3 visual correction.
"""

from __future__ import annotations

import base64
import io
import json
import math
import sys
from collections import Counter
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

try:
    import numpy as np  # type: ignore
except ImportError:
    np = None


def _load_font(size: int = 13):
    for candidate in (
        "C:/Windows/Fonts/arialbd.ttf",
        "C:/Windows/Fonts/arial.ttf",
        "C:/Windows/Fonts/consola.ttf",
        "DejaVuSans-Bold.ttf",
    ):
        try:
            return ImageFont.truetype(candidate, size)
        except Exception:
            continue
    return ImageFont.load_default()


def _rgb_to_hex(r: float, g: float, b: float) -> str:
    ri = max(0, min(255, int(round(r))))
    gi = max(0, min(255, int(round(g))))
    bi = max(0, min(255, int(round(b))))
    return f"#{ri:02X}{gi:02X}{bi:02X}"


def _hex_to_rgb(h: str, fallback: tuple[int, int, int] = (30, 41, 59)) -> tuple[int, int, int]:
    s = str(h or "").strip().lstrip("#")
    if len(s) != 6:
        return fallback
    try:
        return int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16)
    except Exception:
        return fallback


def _color_dist(a: tuple[float, float, float], b: tuple[float, float, float]) -> float:
    return math.sqrt((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2 + (a[2] - b[2]) ** 2)


def _luminance(rgb: tuple[float, float, float]) -> float:
    return 0.299 * rgb[0] + 0.587 * rgb[1] + 0.114 * rgb[2]


def _relative_luminance(rgb: tuple[float, float, float]) -> float:
    """WCAG 2.1 relative luminance in [0, 1]."""
    def _lin(ch: float) -> float:
        c = max(0.0, min(1.0, ch / 255.0))
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4

    return 0.2126 * _lin(rgb[0]) + 0.7152 * _lin(rgb[1]) + 0.0722 * _lin(rgb[2])


def _wcag_contrast(a: tuple[float, float, float], b: tuple[float, float, float]) -> float:
    la = _relative_luminance(a)
    lb = _relative_luminance(b)
    hi, lo = (la, lb) if la >= lb else (lb, la)
    return (hi + 0.05) / (lo + 0.05)


def _enforce_readable_ink(
    candidate_rgb: tuple[float, float, float],
    bg_rgb: tuple[float, float, float],
    min_contrast: float = 4.5,
) -> str:
    """Ensure text color always meets readable contrast against its true local background."""
    bg_lum = _luminance(bg_rgb)
    cand_lum = _luminance(candidate_rgb)

    # Clean snapping for pure white / pure dark ink
    if cand_lum > 232 and bg_lum < 135 and _wcag_contrast((255.0, 255.0, 255.0), bg_rgb) >= min_contrast:
        return "#FFFFFF"
    if cand_lum < 48 and bg_lum > 120:
        return "#0F172A"

    if _wcag_contrast(candidate_rgb, bg_rgb) >= min_contrast:
        # On light backgrounds, avoid washed-out gray text that lost ink saturation via anti-aliasing
        if bg_lum >= 160 and cand_lum > 125:
            scale = 95.0 / max(1.0, cand_lum)
            darkened = (
                candidate_rgb[0] * scale,
                candidate_rgb[1] * scale,
                candidate_rgb[2] * scale,
            )
            if _wcag_contrast(darkened, bg_rgb) >= min_contrast:
                return _rgb_to_hex(*darkened)
            return "#0F172A"
        return _rgb_to_hex(*candidate_rgb)

    # Candidate failed contrast check -> preserve hue if chromatic, else snap to crisp dark/white
    c_spread = max(candidate_rgb) - min(candidate_rgb)
    if bg_lum >= 145:
        if c_spread >= 32:
            # Darken chromatic ink (e.g. crimson/navy annotation) until WCAG contrast passes
            for factor in (0.72, 0.58, 0.45, 0.32):
                dark = (
                    candidate_rgb[0] * factor,
                    candidate_rgb[1] * factor,
                    candidate_rgb[2] * factor,
                )
                if _wcag_contrast(dark, bg_rgb) >= max(min_contrast, 5.0):
                    return _rgb_to_hex(*dark)
        return "#0F172A"
    if bg_lum < 115:
        return "#FFFFFF"

    c_dark = _wcag_contrast((15.0, 23.0, 42.0), bg_rgb)
    c_white = _wcag_contrast((255.0, 255.0, 255.0), bg_rgb)
    return "#0F172A" if c_dark >= c_white else "#FFFFFF"


def draw_ruled_canvas(img: Image.Image, banner_text: str | None = None) -> Image.Image:
    """Wrap image in a crisp 0..1000 coordinate ruler frame with subtle 100-unit translucent grid."""
    src = img.convert("RGBA")
    W, H = src.size

    # Overlay subtle translucent 100-unit grid lines directly on the image
    overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    od = ImageDraw.Draw(overlay)
    for k in range(1, 10):
        gx = int(round(W * (k / 10.0)))
        gy = int(round(H * (k / 10.0)))
        line_alpha = 52 if k == 5 else 34
        od.line([(gx, 0), (gx, H)], fill=(37, 99, 235, line_alpha), width=1)
        od.line([(0, gy), (W, gy)], fill=(37, 99, 235, line_alpha), width=1)
    # 50-unit subtle edge ticks
    for k in range(1, 20, 2):
        gx = int(round(W * (k / 20.0)))
        gy = int(round(H * (k / 20.0)))
        od.line([(gx, 0), (gx, 10)], fill=(37, 99, 235, 90), width=1)
        od.line([(gx, H - 10), (gx, H)], fill=(37, 99, 235, 90), width=1)
        od.line([(0, gy), (10, gy)], fill=(37, 99, 235, 90), width=1)
        od.line([(W - 10, gy), (W, gy)], fill=(37, 99, 235, 90), width=1)

    gridded = Image.alpha_composite(src, overlay).convert("RGB")

    margin_left = 42
    margin_top = 34 if not banner_text else 56
    margin_right = 18
    margin_bottom = 18

    out_w = margin_left + W + margin_right
    out_h = margin_top + H + margin_bottom
    canvas = Image.new("RGB", (out_w, out_h), (248, 250, 252))
    canvas.paste(gridded, (margin_left, margin_top))

    d = ImageDraw.Draw(canvas)
    font = _load_font(12)
    banner_font = _load_font(15)

    if banner_text:
        d.rectangle([0, 0, out_w, 24], fill=(15, 23, 42))
        d.text((12, 4), banner_text, fill=(255, 255, 255), font=banner_font)

    # Frame around exact 0..1000 area
    d.rectangle(
        [margin_left - 1, margin_top - 1, margin_left + W, margin_top + H],
        outline=(51, 65, 85),
        width=1,
    )

    ruler_y = margin_top - 20
    for k in range(0, 11):
        val = k * 100
        tx = margin_left + int(round(W * (k / 10.0)))
        d.line([(tx, margin_top - 6), (tx, margin_top)], fill=(37, 99, 235), width=2)
        lbl = str(val)
        d.text((max(margin_left - 8, min(out_w - 34, tx - 11)), ruler_y), lbl, fill=(30, 58, 138), font=font)

    for k in range(0, 11):
        val = k * 100
        ty = margin_top + int(round(H * (k / 10.0)))
        d.line([(margin_left - 6, ty), (margin_left, ty)], fill=(37, 99, 235), width=2)
        lbl = str(val)
        d.text((4, max(margin_top - 6, min(out_h - 16, ty - 6))), lbl, fill=(30, 58, 138), font=font)

    return canvas


def cmd_make_grid(src_path: Path, out_path: Path) -> dict:
    img = Image.open(src_path).convert("RGB")
    # Cap width at 1400 for crisp ruler legibility & fast VLM token budget
    max_side = 1400
    scale = min(1.0, max_side / max(img.width, img.height))
    if scale < 0.99:
        img = img.resize(
            (max(1, int(round(img.width * scale))), max(1, int(round(img.height * scale)))),
            Image.Resampling.LANCZOS,
        )
    ruled = draw_ruled_canvas(img, "REFERENCE IMAGE — Exact Normalized Coordinate Grid [X: 0..1000, Y: 0..1000]")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    ruled.save(out_path, format="JPEG", quality=90)
    return {"ok": True, "width": ruled.width, "height": ruled.height, "path": str(out_path)}


def _dominant_color_mode(pixels: list[tuple[int, int, int]], step: int = 10) -> tuple[float, float, float] | None:
    if not pixels:
        return None
    bins: dict[tuple[int, int, int], list[float]] = {}
    for r, g, b in pixels:
        key = (r // step, g // step, b // step)
        acc = bins.get(key)
        if acc is None:
            bins[key] = [float(r), float(g), float(b), 1.0]
        else:
            acc[0] += r
            acc[1] += g
            acc[2] += b
            acc[3] += 1.0
    best = max(bins.values(), key=lambda x: x[3])
    if best[3] < max(3.0, len(pixels) * 0.25):
        return None
    return best[0] / best[3], best[1] / best[3], best[2] / best[3]


def _median(vals: list[float]) -> float:
    s = sorted(vals)
    n = len(s)
    if n == 0:
        return 0.0
    return s[n // 2] if n % 2 == 1 else (s[n // 2 - 1] + s[n // 2]) / 2.0


def _align_sibling_arrays(scene: dict) -> int:
    """
    Deterministic sibling-array alignment & equal-spacing pass:
    - Horizontal sibling rows (>=3 boxes with matching height & near-collinear Y, e.g. Encoder 1..4)
      get snapped to exact shared Y, median height, unified width (when similar), and equal gaps
      (only when original gaps are already near-uniform).
    - Vertical sibling stacks (>=3 boxes with matching width & near-collinear X, e.g. Linear/SiLU/LN)
      get snapped to exact shared X and median width.
    - Any text centered inside a moved container translates by the exact same (dx, dy).
    """
    containers = scene.get("containers") or []
    texts = scene.get("texts") or []
    if len(containers) < 3:
        return 0

    # Identify leaf containers (exclude large outer grouping panels > 14% area)
    leaf_indices = [
        i
        for i, c in enumerate(containers)
        if (float(c.get("w", 0)) * float(c.get("h", 0))) < 140_000
        and float(c.get("w", 0)) >= 12
        and float(c.get("h", 0)) >= 12
    ]

    # Map each text to its smallest enclosing leaf container (for co-translation)
    text_owner: dict[int, int] = {}
    for ti, t in enumerate(texts):
        tcx = float(t.get("x", 0)) + float(t.get("w", 0)) / 2.0
        tcy = float(t.get("y", 0)) + float(t.get("h", 0)) / 2.0
        best_ci = None
        best_area = 1e18
        for ci in leaf_indices:
            c = containers[ci]
            cx0, cy0 = float(c["x"]), float(c["y"])
            cw0, ch0 = float(c["w"]), float(c["h"])
            if cx0 - 3 <= tcx <= cx0 + cw0 + 3 and cy0 - 3 <= tcy <= cy0 + ch0 + 3:
                area = cw0 * ch0
                if area < best_area:
                    best_area = area
                    best_ci = ci
        if best_ci is not None:
            text_owner[ti] = best_ci

    def move_container(ci: int, new_x: float, new_y: float, new_w: float, new_h: float) -> None:
        c = containers[ci]
        old_cx = float(c["x"]) + float(c["w"]) / 2.0
        old_cy = float(c["y"]) + float(c["h"]) / 2.0
        new_cx = new_x + new_w / 2.0
        new_cy = new_y + new_h / 2.0
        dx = new_cx - old_cx
        dy = new_cy - old_cy
        c["x"] = round(new_x, 2)
        c["y"] = round(new_y, 2)
        c["w"] = round(new_w, 2)
        c["h"] = round(new_h, 2)
        if abs(dx) > 0.01 or abs(dy) > 0.01:
            for ti, owner in text_owner.items():
                if owner == ci:
                    texts[ti]["x"] = round(max(0.0, float(texts[ti]["x"]) + dx), 2)
                    texts[ti]["y"] = round(max(0.0, float(texts[ti]["y"]) + dy), 2)

    aligned_count = 0

    # --- Pass A: Horizontal sibling rows ---
    used_h: set[int] = set()
    for ci in leaf_indices:
        if ci in used_h:
            continue
        c0 = containers[ci]
        h0 = float(c0["h"])
        cy0 = float(c0["y"]) + h0 / 2.0
        sh0 = str(c0.get("shape") or "roundRect")

        row = [ci]
        for cj in leaf_indices:
            if cj == ci or cj in used_h:
                continue
            c1 = containers[cj]
            h1 = float(c1["h"])
            cy1 = float(c1["y"]) + h1 / 2.0
            sh1 = str(c1.get("shape") or "roundRect")
            if sh1 != sh0:
                continue
            if abs(cy1 - cy0) <= max(6.0, min(h0, h1) * 0.14) and abs(h1 - h0) <= max(5.0, max(h0, h1) * 0.12):
                row.append(cj)

        if len(row) < 3:
            continue
        row.sort(key=lambda idx: float(containers[idx]["x"]))
        # Verify strictly non-overlapping horizontally
        non_overlap = all(
            float(containers[row[k]]["x"]) + float(containers[row[k]]["w"]) <= float(containers[row[k + 1]]["x"]) + 4.0
            for k in range(len(row) - 1)
        )
        if not non_overlap:
            continue

        used_h.update(row)
        med_y = _median([float(containers[k]["y"]) for k in row])
        med_h = _median([float(containers[k]["h"]) for k in row])
        widths = [float(containers[k]["w"]) for k in row]
        med_w = _median(widths)
        unify_w = (max(widths) - min(widths)) <= max(5.0, med_w * 0.12)

        # Check if gaps are nearly uniform (excluding intentional ellipsis gaps!)
        gaps = [
            float(containers[row[k + 1]]["x"]) - (float(containers[row[k]]["x"]) + float(containers[row[k]]["w"]))
            for k in range(len(row) - 1)
        ]
        mean_gap = sum(gaps) / max(1, len(gaps))
        uniform_gaps = (
            unify_w
            and len(gaps) >= 2
            and mean_gap >= 2.0
            and max(gaps) - min(gaps) <= max(6.0, mean_gap * 0.25)
        )

        if uniform_gaps:
            x_first = float(containers[row[0]]["x"])
            x_last_right = float(containers[row[-1]]["x"]) + med_w
            total_span = max(med_w * len(row), x_last_right - x_first)
            even_gap = (total_span - med_w * len(row)) / max(1, len(row) - 1)
            for pos, k in enumerate(row):
                nx = x_first + pos * (med_w + even_gap)
                move_container(k, nx, med_y, med_w, med_h)
                aligned_count += 1
        else:
            for k in row:
                cur = containers[k]
                nw = med_w if unify_w else float(cur["w"])
                nx = float(cur["x"]) + (float(cur["w"]) - nw) / 2.0
                move_container(k, nx, med_y, nw, med_h)
                aligned_count += 1

    # --- Pass B: Vertical sibling columns ---
    used_v: set[int] = set()
    for ci in leaf_indices:
        if ci in used_v:
            continue
        c0 = containers[ci]
        w0 = float(c0["w"])
        cx0 = float(c0["x"]) + w0 / 2.0
        sh0 = str(c0.get("shape") or "roundRect")
        if sh0 == "ellipse":
            continue

        col = [ci]
        for cj in leaf_indices:
            if cj == ci or cj in used_v:
                continue
            c1 = containers[cj]
            w1 = float(c1["w"])
            cx1 = float(c1["x"]) + w1 / 2.0
            sh1 = str(c1.get("shape") or "roundRect")
            if sh1 != sh0:
                continue
            if abs(cx1 - cx0) <= max(6.0, min(w0, w1) * 0.14) and abs(w1 - w0) <= max(5.0, max(w0, w1) * 0.12):
                col.append(cj)

        if len(col) < 3:
            continue
        col.sort(key=lambda idx: float(containers[idx]["y"]))
        non_overlap = all(
            float(containers[col[k]]["y"]) + float(containers[col[k]]["h"]) <= float(containers[col[k + 1]]["y"]) + 4.0
            for k in range(len(col) - 1)
        )
        if not non_overlap:
            continue

        used_v.update(col)
        med_x = _median([float(containers[k]["x"]) for k in col])
        med_w = _median([float(containers[k]["w"]) for k in col])
        for k in col:
            cur = containers[k]
            move_container(k, med_x, float(cur["y"]), med_w, float(cur["h"]))
            aligned_count += 1

    return aligned_count


def _segment_rect_boundary_intersection(
    p_out: tuple[float, float],
    p_in: tuple[float, float],
    rx0: float,
    ry0: float,
    rx1: float,
    ry1: float,
) -> tuple[float, float] | None:
    """Find exact intersection of segment p_out -> p_in with rectangle boundary [rx0..rx1, ry0..ry1]."""
    x0, y0 = p_out
    x1, y1 = p_in
    dx = x1 - x0
    dy = y1 - y0
    best_t = None
    candidates: list[float] = []
    if abs(dx) > 1e-6:
        for bx in (rx0, rx1):
            t = (bx - x0) / dx
            if 0.0 <= t <= 1.0:
                yy = y0 + t * dy
                if ry0 - 1.5 <= yy <= ry1 + 1.5:
                    candidates.append(t)
    if abs(dy) > 1e-6:
        for by in (ry0, ry1):
            t = (by - y0) / dy
            if 0.0 <= t <= 1.0:
                xx = x0 + t * dx
                if rx0 - 1.5 <= xx <= rx1 + 1.5:
                    candidates.append(t)
    if not candidates:
        return None
    best_t = min(candidates)
    return (round(x0 + best_t * dx, 1), round(y0 + best_t * dy, 1))


def _trim_connector_endpoints_to_boxes(scene: dict) -> int:
    """
    Exact boundary-clearance pass for straight/elbow connectors:
    - If an endpoint intrudes inside a leaf container while the adjacent waypoint is outside,
      trim the endpoint cleanly onto the outer box boundary (0 px intrusion).
    - NEVER modifies smooth curves (Q/K/V trifurcations, skip arcs).
    """
    containers = scene.get("containers") or []
    connectors = scene.get("connectors") or []
    leaf_boxes = [
        (float(c["x"]), float(c["y"]), float(c["x"]) + float(c["w"]), float(c["y"]) + float(c["h"]))
        for c in containers
        if (float(c.get("w", 0)) * float(c.get("h", 0))) < 140_000
        and float(c.get("w", 0)) >= 12
        and float(c.get("h", 0)) >= 12
    ]
    if not leaf_boxes:
        return 0

    trimmed = 0
    for ln in connectors:
        ctype = str(ln.get("connectorType") or "straight")
        if ctype in ("curve", "blockArrow", "bracket"):
            continue
        pts = ln.get("points")
        if not isinstance(pts, list) or len(pts) < 2:
            continue

        # Check start (idx=0 vs idx=1) and end (idx=-1 vs idx=-2)
        for end_idx, adj_idx in ((0, 1), (-1, -2)):
            ex, ey = float(pts[end_idx][0]), float(pts[end_idx][1])
            ax, ay = float(pts[adj_idx][0]), float(pts[adj_idx][1])
            for rx0, ry0, rx1, ry1 in leaf_boxes:
                inside_end = (rx0 + 1.2 < ex < rx1 - 1.2) and (ry0 + 1.2 < ey < ry1 - 1.2)
                inside_adj = (rx0 <= ax <= rx1) and (ry0 <= ay <= ry1)
                if inside_end and not inside_adj:
                    # Compute intrusion depth; only trim shallow boundary intrusions (<= 22 units)
                    depth = min(ex - rx0, rx1 - ex, ey - ry0, ry1 - ey)
                    if depth <= 22.0:
                        hit = _segment_rect_boundary_intersection((ax, ay), (ex, ey), rx0, ry0, rx1, ry1)
                        if hit is not None:
                            pts[end_idx] = [hit[0], hit[1]]
                            trimmed += 1
                            break
    return trimmed


def _box_iou(a: dict, b: dict) -> float:
    ax0, ay0 = float(a.get("x", 0)), float(a.get("y", 0))
    ax1, ay1 = ax0 + float(a.get("w", 0)), ay0 + float(a.get("h", 0))
    bx0, by0 = float(b.get("x", 0)), float(b.get("y", 0))
    bx1, by1 = bx0 + float(b.get("w", 0)), by0 + float(b.get("h", 0))
    ix0, iy0 = max(ax0, bx0), max(ay0, by0)
    ix1, iy1 = min(ax1, bx1), min(ay1, by1)
    if ix1 <= ix0 or iy1 <= iy0:
        return 0.0
    inter = (ix1 - ix0) * (iy1 - iy0)
    union = max(1e-6, (ax1 - ax0) * (ay1 - ay0) + (bx1 - bx0) * (by1 - by0) - inter)
    return inter / union


def _point_in_patch(px: float, py: float, patch: dict, pad: float = 2.0) -> bool:
    x0 = float(patch.get("x", 0)) + pad
    y0 = float(patch.get("y", 0)) + pad
    x1 = float(patch.get("x", 0)) + float(patch.get("w", 0)) - pad
    y1 = float(patch.get("y", 0)) + float(patch.get("h", 0)) - pad
    return x0 <= px <= x1 and y0 <= py <= y1


def cmd_calibrate_and_crop(
    src_path: Path,
    scene_json_path: Path,
    out_json_path: Path,
    patch_dir: Path,
    manual_patches_path: Path | None = None,
) -> dict:
    img = Image.open(src_path).convert("RGB")
    W, H = img.size
    px = img.load()

    def get_px(x: float, y: float) -> tuple[int, int, int]:
        ix = max(0, min(W - 1, int(round(x))))
        iy = max(0, min(H - 1, int(round(y))))
        p = px[ix, iy]
        return int(p[0]), int(p[1]), int(p[2])

    scene = json.loads(scene_json_path.read_text(encoding="utf-8"))

    # 0. Apply user-locked manual screenshot patches (result plots / heatmaps / subfigures)
    manual_patches: list[dict] = []
    if manual_patches_path is not None and manual_patches_path.exists():
        try:
            loaded = json.loads(manual_patches_path.read_text(encoding="utf-8"))
            if isinstance(loaded, list):
                for idx, mp in enumerate(loaded):
                    if isinstance(mp, dict) and float(mp.get("w", 0)) >= 8 and float(mp.get("h", 0)) >= 8:
                        manual_patches.append(
                            {
                                "x": max(0.0, min(992.0, float(mp["x"]))),
                                "y": max(0.0, min(992.0, float(mp["y"]))),
                                "w": max(8.0, min(1000.0, float(mp["w"]))),
                                "h": max(8.0, min(1000.0, float(mp["h"]))),
                                "label": str(mp.get("label") or f"User Result Plot #{idx + 1}")[:60],
                            }
                        )
        except Exception:
            manual_patches = []

    if manual_patches:
        # Prune stray VLM elements drawn inside user-locked screenshot regions (keep outer enclosing frames!)
        kept_containers = []
        for c in scene.get("containers") or []:
            cx = float(c.get("x", 0)) + float(c.get("w", 0)) / 2.0
            cy = float(c.get("y", 0)) + float(c.get("h", 0)) / 2.0
            c_area = float(c.get("w", 0)) * float(c.get("h", 0))
            inside_locked = any(
                _point_in_patch(cx, cy, mp)
                and c_area < float(mp["w"]) * float(mp["h"]) * 1.65
                for mp in manual_patches
            )
            if not inside_locked:
                kept_containers.append(c)
        scene["containers"] = kept_containers

        kept_texts = []
        for t in scene.get("texts") or []:
            tx = float(t.get("x", 0)) + float(t.get("w", 0)) / 2.0
            ty = float(t.get("y", 0)) + float(t.get("h", 0)) / 2.0
            if not any(_point_in_patch(tx, ty, mp) for mp in manual_patches):
                kept_texts.append(t)
        scene["texts"] = kept_texts

        kept_conns = []
        for ln in scene.get("connectors") or []:
            pts = ln.get("points") or []
            if len(pts) >= 2:
                all_in = any(
                    all(_point_in_patch(float(pt[0]), float(pt[1]), mp) for pt in pts)
                    for mp in manual_patches
                )
                if all_in:
                    continue
            elif ln.get("x") is not None and ln.get("y") is not None:
                lx = float(ln["x"]) + float(ln.get("w", 20)) / 2.0
                ly = float(ln["y"]) + float(ln.get("h", 20)) / 2.0
                if any(_point_in_patch(lx, ly, mp) for mp in manual_patches):
                    continue
            kept_conns.append(ln)
        scene["connectors"] = kept_conns

        # Merge manual patches first + keep non-overlapping VLM patches
        vlm_patches = [
            vp
            for vp in (scene.get("imagePatches") or [])
            if all(_box_iou(vp, mp) < 0.35 for mp in manual_patches)
        ]
        scene["imagePatches"] = manual_patches + vlm_patches

    # 1. Calibrate backgroundHex from image corners & border perimeter
    border_samples = []
    for k in range(20):
        t = k / 19.0
        border_samples.append(get_px(t * (W - 1), 2))
        border_samples.append(get_px(t * (W - 1), H - 3))
        border_samples.append(get_px(2, t * (H - 1)))
        border_samples.append(get_px(W - 3, t * (H - 1)))
    bg_mode = _dominant_color_mode(border_samples, step=8)
    if bg_mode and _luminance(bg_mode) > 220:
        scene["backgroundHex"] = _rgb_to_hex(*bg_mode)

    # 2. Calibrate container fillHex from interior pixels
    calibrated_fills = 0
    for c in scene.get("containers") or []:
        fill_op = float(c.get("fillOpacity", 1.0))
        if fill_op <= 0.08:
            continue
        x0 = (float(c.get("x", 0)) / 1000.0) * W
        y0 = (float(c.get("y", 0)) / 1000.0) * H
        cw = (float(c.get("w", 0)) / 1000.0) * W
        ch = (float(c.get("h", 0)) / 1000.0) * H
        if cw < 10 or ch < 10:
            continue

        # Sample interior 9x9 grid avoiding 12% outer border
        samples = []
        for gy in range(1, 10):
            for gx in range(1, 10):
                sx = x0 + cw * (0.12 + 0.76 * (gx / 10.0))
                sy = y0 + ch * (0.12 + 0.76 * (gy / 10.0))
                samples.append(get_px(sx, sy))
        mode_rgb = _dominant_color_mode(samples, step=10)
        if mode_rgb is not None:
            vlm_rgb = _hex_to_rgb(c.get("fillHex", "#F8FAFC"))
            area_norm = float(c.get("w", 0)) * float(c.get("h", 0))
            if _color_dist(mode_rgb, vlm_rgb) < 120 or area_norm < 200_000:
                c["fillHex"] = _rgb_to_hex(*mode_rgb)
                calibrated_fills += 1

    # 2.1. Deterministic sibling-array alignment & equal-spacing pass
    aligned_siblings = _align_sibling_arrays(scene)

    # 2.2. Calibrate container stroke presence & true strokeHex from border pixel bands
    calibrated_strokes = 0
    for c in scene.get("containers") or []:
        st_style = str(c.get("strokeStyle") or "solid")
        st_w = float(c.get("strokeWidthPt", 1.2))
        if st_style == "none" or st_w <= 0.05:
            continue
        x0 = (float(c.get("x", 0)) / 1000.0) * W
        y0 = (float(c.get("y", 0)) / 1000.0) * H
        cw = (float(c.get("w", 0)) / 1000.0) * W
        ch = (float(c.get("h", 0)) / 1000.0) * H
        if cw < 16 or ch < 16:
            continue

        # Sample 4 straight border edges (avoiding rounded corners at 18%..82%)
        edge_contrasts: list[tuple[float, tuple[int, int, int]]] = []
        total_edge_pts = 0
        for k in range(7):
            frac = 0.20 + 0.60 * (k / 6.0)
            probes = [
                (x0 + cw * frac, y0, 0.0, 4.0, 0.0, -4.0),       # top edge
                (x0 + cw * frac, y0 + ch, 0.0, -4.0, 0.0, 4.0),  # bottom edge
                (x0, y0 + ch * frac, 4.0, 0.0, -4.0, 0.0),       # left edge
                (x0 + cw, y0 + ch * frac, -4.0, 0.0, 4.0, 0.0),  # right edge
            ]
            for px_e, py_e, idx_x, idx_y, odx_x, odx_y in probes:
                total_edge_pts += 1
                in_rgb = get_px(px_e + idx_x, py_e + idx_y)
                out_rgb = get_px(px_e + odx_x, py_e + odx_y)
                # Search +/-2 px normal to edge for exact 1-2px stroke peak
                best_d = 0.0
                best_p = get_px(px_e, py_e)
                nx_step = 1.0 if idx_x != 0 else 0.0
                ny_step = 1.0 if idx_y != 0 else 0.0
                for off in (-2.0, -1.0, 0.0, 1.0, 2.0):
                    cand = get_px(px_e + nx_step * off, py_e + ny_step * off)
                    d_local = min(_color_dist(cand, in_rgb), _color_dist(cand, out_rgb))
                    if d_local > best_d:
                        best_d = d_local
                        best_p = cand
                if best_d >= 24.0:
                    edge_contrasts.append((best_d, best_p))

        # For solid borders only: if almost no edge pixels differ from both inside & outside, it's borderless!
        if st_style == "solid" and total_edge_pts >= 20 and len(edge_contrasts) < total_edge_pts * 0.18:
            c["strokeStyle"] = "none"
            c["strokeWidthPt"] = 0
            calibrated_strokes += 1
        elif len(edge_contrasts) >= 4:
            edge_contrasts.sort(key=lambda it: it[0], reverse=True)
            top_e = [it[1] for it in edge_contrasts[: max(3, len(edge_contrasts) // 4)]]
            s_rgb = (
                sum(p[0] for p in top_e) / len(top_e),
                sum(p[1] for p in top_e) / len(top_e),
                sum(p[2] for p in top_e) / len(top_e),
            )
            if _luminance(s_rgb) < 42:
                c["strokeHex"] = "#1E293B"
            else:
                c["strokeHex"] = _rgb_to_hex(*s_rgb)
            calibrated_strokes += 1

    # 2.3. Calibrate connector line colors from original pixels along segment interiors
    calibrated_conns = 0
    for ln in scene.get("connectors") or []:
        ctype = str(ln.get("connectorType") or "straight")
        if ctype in ("blockArrow", "bracket"):
            continue
        pts = ln.get("points") or []
        if len(pts) < 2:
            continue
        line_samples: list[tuple[float, tuple[int, int, int]]] = []
        for si in range(len(pts) - 1):
            ax = (float(pts[si][0]) / 1000.0) * W
            ay = (float(pts[si][1]) / 1000.0) * H
            bx = (float(pts[si + 1][0]) / 1000.0) * W
            by = (float(pts[si + 1][1]) / 1000.0) * H
            seg_len = math.hypot(bx - ax, by - ay)
            if seg_len < 12.0:
                continue
            nx = -(by - ay) / seg_len
            ny = (bx - ax) / seg_len
            for k in range(5):
                frac = 0.20 + 0.60 * (k / 4.0)
                mx = ax + (bx - ax) * frac
                my = ay + (by - ay) * frac
                bg1 = get_px(mx + nx * 6.0, my + ny * 6.0)
                bg2 = get_px(mx - nx * 6.0, my - ny * 6.0)
                bg_avg = ((bg1[0] + bg2[0]) / 2.0, (bg1[1] + bg2[1]) / 2.0, (bg1[2] + bg2[2]) / 2.0)
                best_d = 0.0
                best_p = get_px(mx, my)
                for off in (-1.5, 0.0, 1.5):
                    cp = get_px(mx + nx * off, my + ny * off)
                    dd = _color_dist(cp, bg_avg)
                    if dd > best_d:
                        best_d = dd
                        best_p = cp
                if best_d >= 36.0:
                    line_samples.append((best_d, best_p))
        if len(line_samples) >= 3:
            line_samples.sort(key=lambda it: it[0], reverse=True)
            top_l = [it[1] for it in line_samples[: max(2, len(line_samples) // 3)]]
            l_rgb = (
                sum(p[0] for p in top_l) / len(top_l),
                sum(p[1] for p in top_l) / len(top_l),
                sum(p[2] for p in top_l) / len(top_l),
            )
            if _luminance(l_rgb) < 42:
                ln["colorHex"] = "#1E293B"
            elif _luminance(l_rgb) < 205:
                ln["colorHex"] = _rgb_to_hex(*l_rgb)
            calibrated_conns += 1

    # 2.4. Trim non-curve connector endpoints cleanly onto leaf box boundaries (0 px intrusion)
    trimmed_endpoints = _trim_connector_endpoints_to_boxes(scene)

    # 2.5. Normalize vertical rotated text bboxes (un-transposed horizontal boxes from VLM)
    #      If rotationDeg is ~±90° and pixel width > pixel height, transpose around center
    #      using true image aspect ratio so the bbox matches its visual vertical box!
    normalized_rotations = 0
    for t in scene.get("texts") or []:
        rot = t.get("rotationDeg")
        if rot is None:
            continue
        try:
            rot_val = float(rot)
        except Exception:
            continue
        # Snap near-vertical angles (e.g., 87° or -92°) to crisp ±90°
        if 60.0 <= abs(rot_val) <= 120.0:
            rot_val = 90.0 if rot_val > 0 else -90.0
            t["rotationDeg"] = rot_val
            x = float(t.get("x", 0))
            y = float(t.get("y", 0))
            w = float(t.get("w", 40))
            h = float(t.get("h", 20))
            tw_px = (w / 1000.0) * W
            th_px = (h / 1000.0) * H
            if tw_px > th_px * 1.15:
                cx = x + w / 2.0
                cy = y + h / 2.0
                # Exact pixel-space 90° transpose back into normalized 0..1000 coords
                new_w = max(8.0, min(400.0, (th_px / max(1.0, W)) * 1000.0))
                new_h = max(18.0, min(960.0, (tw_px / max(1.0, H)) * 1000.0))
                t["x"] = round(max(0.0, min(1000.0 - new_w, cx - new_w / 2.0)), 2)
                t["y"] = round(max(0.0, min(1000.0 - new_h, cy - new_h / 2.0)), 2)
                t["w"] = round(new_w, 2)
                t["h"] = round(new_h, 2)
                normalized_rotations += 1

    # 3. Calibrate text ink colors against TRUE local background with WCAG >= 4.5 contrast guard
    calibrated_texts = 0
    # Pre-sort solid containers smallest-first so inner leaf cards override outer panel backgrounds
    solid_containers = sorted(
        [
            c
            for c in (scene.get("containers") or [])
            if float(c.get("fillOpacity", 1.0)) > 0.15 and float(c.get("w", 0)) > 0 and float(c.get("h", 0)) > 0
        ],
        key=lambda c: float(c.get("w", 0)) * float(c.get("h", 0)),
    )

    for t in scene.get("texts") or []:
        tx_n = float(t.get("x", 0))
        ty_n = float(t.get("y", 0))
        tw_n = float(t.get("w", 0))
        th_n = float(t.get("h", 0))
        x0 = (tx_n / 1000.0) * W
        y0 = (ty_n / 1000.0) * H
        tw = (tw_n / 1000.0) * W
        th = (th_n / 1000.0) * H
        if tw < 6 or th < 6:
            continue

        tcx_n = tx_n + tw_n / 2.0
        tcy_n = ty_n + th_n / 2.0

        # Estimate true background: prefer enclosing leaf container's calibrated fillHex
        # so dark container borders on small boxes NEVER fool the background estimator!
        bg_rgb: tuple[float, float, float] | None = None
        for c in solid_containers:
            cx0, cy0 = float(c.get("x", 0)), float(c.get("y", 0))
            cw0, ch0 = float(c.get("w", 0)), float(c.get("h", 0))
            if cx0 - 2.0 <= tcx_n <= cx0 + cw0 + 2.0 and cy0 - 2.0 <= tcy_n <= cy0 + ch0 + 2.0:
                bg_rgb = tuple(float(v) for v in _hex_to_rgb(c.get("fillHex", "#FFFFFF"), (255, 255, 255)))
                break

        # Sample dense interior pixels (avoiding outermost 14% where box borders sit)
        interior_pixels: list[tuple[int, int, int]] = []
        cols, rows = 15, 11
        for gy in range(rows):
            fy = 0.14 + 0.72 * (gy / max(1, rows - 1))
            for gx in range(cols):
                fx = 0.14 + 0.72 * (gx / max(1, cols - 1))
                interior_pixels.append(get_px(x0 + tw * fx, y0 + th * fy))

        if bg_rgb is None:
            # Dominant color inside text box is always the background (ink strokes cover <20%)
            bg_rgb = _dominant_color_mode(interior_pixels, step=12)
        if bg_rgb is None:
            bg_rgb = tuple(
                float(v)
                for v in _hex_to_rgb(scene.get("backgroundHex", "#FFFFFF"), (255, 255, 255))
            )

        # Find true ink pixels (furthest contrast from bg_rgb; take top 10% extreme strokes
        # to avoid anti-aliased gray halo washing out dark text!)
        bg_lum = _luminance(bg_rgb)
        fg_candidates = []
        for p in interior_pixels:
            d = _color_dist(p, bg_rgb)
            # On light backgrounds, ignore highlights brighter than background; on dark, ignore darker shadows
            if bg_lum >= 150 and _luminance(p) > bg_lum - 20:
                continue
            if bg_lum < 105 and _luminance(p) < bg_lum + 20:
                continue
            if d > 48:
                fg_candidates.append((d, p))

        vlm_rgb = tuple(float(v) for v in _hex_to_rgb(t.get("colorHex", "#0F172A"), (15, 23, 42)))
        if len(fg_candidates) >= 3:
            fg_candidates.sort(key=lambda item: item[0], reverse=True)
            top_n = max(3, min(14, len(fg_candidates) // 8))
            top_k = [item[1] for item in fg_candidates[:top_n]]
            ink = (
                sum(p[0] for p in top_k) / len(top_k),
                sum(p[1] for p in top_k) / len(top_k),
                sum(p[2] for p in top_k) / len(top_k),
            )
            t["colorHex"] = _enforce_readable_ink(ink, bg_rgb, min_contrast=4.5)
            calibrated_texts += 1
        else:
            # Even when thin strokes were missed by sampling, enforce WCAG contrast on VLM color
            guarded = _enforce_readable_ink(vlm_rgb, bg_rgb, min_contrast=4.5)
            if guarded != str(t.get("colorHex") or "").upper():
                t["colorHex"] = guarded
                calibrated_texts += 1

    # 4. Crop every declared imagePatch cleanly from full-resolution original.png
    patch_dir.mkdir(parents=True, exist_ok=True)
    patch_data_urls: list[str | None] = []
    cropped_count = 0
    for idx, patch in enumerate(scene.get("imagePatches") or []):
        x0 = max(0, min(W - 2, int(round((float(patch.get("x", 0)) / 1000.0) * W))))
        y0 = max(0, min(H - 2, int(round((float(patch.get("y", 0)) / 1000.0) * H))))
        x1 = max(x0 + 2, min(W, int(round(((float(patch.get("x", 0)) + float(patch.get("w", 40))) / 1000.0) * W))))
        y1 = max(y0 + 2, min(H, int(round(((float(patch.get("y", 0)) + float(patch.get("h", 40))) / 1000.0) * H))))
        if x1 - x0 < 6 or y1 - y0 < 6:
            patch_data_urls.append(None)
            continue
        crop = img.crop((x0, y0, x1, y1))
        out_p = patch_dir / f"patch_{idx + 1}.png"
        crop.save(out_p, format="PNG")
        buf = io.BytesIO()
        crop.save(buf, format="PNG")
        b64 = base64.b64encode(buf.getvalue()).decode("ascii")
        patch_data_urls.append(f"data:image/png;base64,{b64}")
        cropped_count += 1

    out_payload = {
        "scene": scene,
        "patchDataUrls": patch_data_urls,
        "stats": {
            "calibratedFills": calibrated_fills,
            "calibratedStrokes": calibrated_strokes,
            "calibratedConnectors": calibrated_conns,
            "alignedSiblings": aligned_siblings,
            "trimmedEndpoints": trimmed_endpoints,
            "calibratedTexts": calibrated_texts,
            "normalizedRotations": normalized_rotations,
            "croppedPatches": cropped_count,
        },
    }
    out_json_path.parent.mkdir(parents=True, exist_ok=True)
    out_json_path.write_text(json.dumps(out_payload, ensure_ascii=False), encoding="utf-8")
    return {"ok": True, **out_payload["stats"]}


def cmd_compare_render(orig_path: Path, render_path: Path, out_compare_path: Path) -> dict:
    orig = Image.open(orig_path).convert("RGB")
    rend = Image.open(render_path).convert("RGB")

    # Normalize both to identical comparison dimensions (max width 1280)
    target_w = min(1280, max(640, orig.width))
    target_h = max(320, int(round(target_w * (orig.height / max(1, orig.width)))))
    orig_rs = orig.resize((target_w, target_h), Image.Resampling.LANCZOS)
    rend_rs = rend.resize((target_w, target_h), Image.Resampling.LANCZOS)

    # Compute global pixel MAE + foreground ink-pixel F1 & regional missing-ink scores
    # so missing text blocks on white backgrounds NEVER get masked by a fake 92% score!
    region_diffs = []
    global_mae = 0.0
    ink_f1_pct = 100.0
    if np is not None:
        a = np.asarray(orig_rs, dtype=np.float32)
        b = np.asarray(rend_rs, dtype=np.float32)
        diff_map = np.mean(np.abs(a - b), axis=2) / 255.0
        global_mae = float(np.mean(diff_map))

        # Foreground dark-ink mask (text, formulas, sharp strokes: luminance < 165)
        # so pale gray panels don't dilute missing black text!
        a_lum = 0.299 * a[:, :, 0] + 0.587 * a[:, :, 1] + 0.114 * a[:, :, 2]
        b_lum = 0.299 * b[:, :, 0] + 0.587 * b[:, :, 1] + 0.114 * b[:, :, 2]
        orig_ink = (a_lum < 175.0) | (np.max(255.0 - a, axis=2) > 48.0)
        rend_ink = (b_lum < 175.0) | (np.max(255.0 - b, axis=2) > 48.0)
        # Small 3x3 dilation tolerance (+/-1 px) so crisp 1-px stroke shifts aren't overly penalized
        def _dilate3(mask):
            pad = np.pad(mask, 1, mode="constant", constant_values=False)
            out = mask.copy()
            for dy in range(3):
                for dx in range(3):
                    out |= pad[dy : dy + mask.shape[0], dx : dx + mask.shape[1]]
            return out

        orig_d = _dilate3(orig_ink)
        rend_d = _dilate3(rend_ink)
        orig_cnt = int(np.sum(orig_ink))
        rend_cnt = int(np.sum(rend_ink))
        if orig_cnt > 20 and rend_cnt > 20:
            recall = float(np.sum(orig_ink & rend_d)) / float(orig_cnt)
            precision = float(np.sum(rend_ink & orig_d)) / float(rend_cnt)
            ink_f1_pct = (2.0 * recall * precision / max(1e-6, recall + precision)) * 100.0
        elif orig_cnt > 20:
            ink_f1_pct = 0.0

        cols, rows = 4, 2
        for r in range(rows):
            for c in range(cols):
                y0 = int(r * target_h / rows)
                y1 = int((r + 1) * target_h / rows)
                x0 = int(c * target_w / cols)
                x1 = int((c + 1) * target_w / cols)
                rmae = float(np.mean(diff_map[y0:y1, x0:x1]))
                r_orig = orig_ink[y0:y1, x0:x1]
                r_rend_d = rend_d[y0:y1, x0:x1]
                r_orig_cnt = int(np.sum(r_orig))
                missing_ink = (
                    (1.0 - float(np.sum(r_orig & r_rend_d)) / float(r_orig_cnt)) * 100.0
                    if r_orig_cnt > 30
                    else 0.0
                )
                region_diffs.append(
                    {
                        "bbox": [c * 250, r * 500, (c + 1) * 250, (r + 1) * 500],
                        "mismatchPct": round(rmae * 100.0, 1),
                        "missingInkPct": round(missing_ink, 1),
                    }
                )
    else:
        # Lightweight pure-Pillow fallback on downsampled 160x100 thumbnail
        oa = orig_rs.resize((160, 100))
        ra = rend_rs.resize((160, 100))
        opx, rpx = oa.load(), ra.load()
        total = 0.0
        for y in range(100):
            for x in range(160):
                p1, p2 = opx[x, y], rpx[x, y]
                total += (abs(p1[0] - p2[0]) + abs(p1[1] - p2[1]) + abs(p1[2] - p2[2])) / (3.0 * 255.0)
        global_mae = total / 16000.0

    # Prioritize regions with severe missing ink or high pixel MAE
    region_diffs.sort(
        key=lambda item: item["mismatchPct"] + item.get("missingInkPct", 0.0) * 0.35,
        reverse=True,
    )
    pixel_sim = max(0.0, min(100.0, (1.0 - global_mae * 2.2) * 100.0))
    max_missing_ink = max((r.get("missingInkPct", 0.0) for r in region_diffs), default=0.0)
    missing_penalty = max(0.0, (max_missing_ink - 12.0) * 0.35)
    similarity_pct = round(max(0.0, 0.50 * pixel_sim + 0.50 * ink_f1_pct - missing_penalty), 1)

    # Build vertically stacked ruled comparison image (Original top, Render bottom)
    top_ruled = draw_ruled_canvas(orig_rs, "IMAGE A — ORIGINAL REFERENCE (Ground Truth) [X:0..1000, Y:0..1000]")
    bot_ruled = draw_ruled_canvas(
        rend_rs,
        f"IMAGE B — CURRENT RENDERED OUTPUT (Similarity: {similarity_pct:.1f}%) — Fix EVERY difference vs IMAGE A!",
    )

    gap = 12
    sheet = Image.new(
        "RGB",
        (max(top_ruled.width, bot_ruled.width), top_ruled.height + gap + bot_ruled.height),
        (226, 232, 240),
    )
    sheet.paste(top_ruled, (0, 0))
    sheet.paste(bot_ruled, (0, top_ruled.height + gap))

    out_compare_path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out_compare_path, format="JPEG", quality=88)

    return {
        "ok": True,
        "similarityPct": similarity_pct,
        "globalMaePct": round(global_mae * 100.0, 2),
        "worstRegions": region_diffs[:3],
        "comparePath": str(out_compare_path),
    }


def main() -> int:
    if len(sys.argv) < 2:
        sys.stderr.write("Usage: reconstruct_vision_tools.py <make-grid|calibrate-and-crop|compare-render> ...\n")
        return 2
    cmd = sys.argv[1]
    if cmd == "make-grid" and len(sys.argv) >= 4:
        res = cmd_make_grid(Path(sys.argv[2]), Path(sys.argv[3]))
    elif cmd == "calibrate-and-crop" and len(sys.argv) >= 6:
        manual_p: Path | None = None
        if len(sys.argv) >= 8 and sys.argv[6] == "--manual-patches":
            manual_p = Path(sys.argv[7])
        res = cmd_calibrate_and_crop(
            Path(sys.argv[2]),
            Path(sys.argv[3]),
            Path(sys.argv[4]),
            Path(sys.argv[5]),
            manual_patches_path=manual_p,
        )
    elif cmd == "compare-render" and len(sys.argv) >= 5:
        res = cmd_compare_render(Path(sys.argv[2]), Path(sys.argv[3]), Path(sys.argv[4]))
    else:
        sys.stderr.write("Invalid arguments.\n")
        return 2
    sys.stdout.write(json.dumps(res, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
