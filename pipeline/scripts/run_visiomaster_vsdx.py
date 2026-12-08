#!/usr/bin/env python3
"""
Headless Runner for the `Visiomaster` Skill
Converts a SciFig 1:1 ReconstructedScene into Visiomaster's semantic pixel-space
`scene.json`, runs `scene_validate.py` + `scene_audit.py`, and renders native
editable `.vsdx` + `.svg` + `.png` via `skills/Visiomaster/scripts/scene_to_visio.py`
(Microsoft Visio COM automation).
"""

from __future__ import annotations

import base64
import json
import math
import re
import subprocess
import sys
import tempfile
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[2]
VISIOMASTER_SCRIPTS = REPO_ROOT / "skills" / "Visiomaster" / "scripts"
SCENE_VALIDATE_PY = VISIOMASTER_SCRIPTS / "scene_validate.py"
SCENE_AUDIT_PY = VISIOMASTER_SCRIPTS / "scene_audit.py"
SCENE_TO_VISIO_PY = VISIOMASTER_SCRIPTS / "scene_to_visio.py"

FONT_FAMILY_MAP = {
    "serif": ("Times New Roman", "paper_serif", ["Times New Roman", "Cambria", "Georgia"]),
    "math": ("Cambria Math", "math", ["Cambria Math", "Times New Roman", "Cambria"]),
    "mono": ("Consolas", "mono", ["Consolas", "Courier New"]),
    "cjk": ("Microsoft YaHei", "cjk_sans", ["Microsoft YaHei", "SimHei", "Arial"]),
    "sans": ("Arial", "ui_sans", ["Arial", "Calibri", "Segoe UI"]),
}

DASH_MAP = {
    "solid": "solid",
    "dash": "dash",
    "lgDash": "dash",
    "dot": "dot",
    "none": "solid",
}

OPERATOR_CHARS = {"+", "-", "×", "x", "X", "÷", "⊕", "⊗", "⊙", "∑", "Σ", "∏", "C", "σ", "∗", "*"}


def norm_hex(value: str | None, fallback: str = "#1E293B") -> str:
    raw = str(value or "").strip().lstrip("#")
    if re.fullmatch(r"[0-9A-Fa-f]{6}", raw):
        return f"#{raw.upper()}"
    return fallback


def decode_data_url_to_file(data_url: str, target_dir: Path, stem: str) -> Path | None:
    if not data_url or "," not in data_url:
        return None
    header, b64 = data_url.split(",", 1)
    ext = ".png"
    if "image/jpeg" in header or "image/jpg" in header:
        ext = ".jpg"
    elif "image/webp" in header:
        ext = ".webp"
    try:
        raw = base64.b64decode(b64)
    except Exception:
        return None
    out = target_dir / f"{stem}{ext}"
    out.write_bytes(raw)
    return out


def is_vertical_rotation(rot: object) -> bool:
    if rot is None:
        return False
    try:
        return 60.0 <= abs(float(rot)) <= 120.0
    except Exception:
        return False


def to_visio_angle_deg(rot: object) -> float | None:
    """Convert CSS/PPT clockwise-positive rotationDeg to Visio CCW-positive Angle.
    -90 (CCW, bottom-to-top reading) -> +90 deg in Visio;
    +90 (CW, top-to-bottom reading)  -> -90 deg in Visio.
    """
    if rot is None:
        return None
    try:
        rt = float(rot)
    except Exception:
        return None
    if abs(rt) < 1.0:
        return None
    if 60.0 <= abs(rt) <= 120.0:
        return 90.0 if rt < 0 else -90.0
    return -rt


def should_force_single_line(text: str, vertical: bool = False) -> bool:
    s = str(text or "").strip()
    if not s or "\n" in s or "\r" in s:
        return False
    if vertical:
        return True
    # Single continuous token (e.g. RMSNorm, DWConv1, Linear, SS2D) must NEVER wrap mid-word
    if " " not in s and len(s) <= 20:
        return True
    return False


def normalize_rotated_text_record(t: dict, canvas_w: float, canvas_h: float) -> dict:
    """Guard: if a ~±90° rotated text still has a horizontal bbox (w_px > h_px), transpose around center."""
    if not is_vertical_rotation(t.get("rotationDeg")):
        return t
    x = float(t.get("x", 0))
    y = float(t.get("y", 0))
    w = float(t.get("w", 40))
    h = float(t.get("h", 20))
    tw_px = (w / 1000.0) * canvas_w
    th_px = (h / 1000.0) * canvas_h
    if tw_px > th_px * 1.15:
        cx = x + w / 2.0
        cy = y + h / 2.0
        new_w = max(8.0, min(400.0, (th_px / max(1.0, canvas_w)) * 1000.0))
        new_h = max(18.0, min(960.0, (tw_px / max(1.0, canvas_h)) * 1000.0))
        out = dict(t)
        out["x"] = round(max(0.0, min(1000.0 - new_w, cx - new_w / 2.0)), 2)
        out["y"] = round(max(0.0, min(1000.0 - new_h, cy - new_h / 2.0)), 2)
        out["w"] = round(new_w, 2)
        out["h"] = round(new_h, 2)
        return out
    return t


def is_text_inside_box(t: dict, c: dict) -> bool:
    cx = float(t["x"]) + float(t["w"]) / 2.0
    cy = float(t["y"]) + float(t["h"]) / 2.0
    margin_x = max(6.0, float(c["w"]) * 0.08)
    margin_y = max(6.0, float(c["h"]) * 0.08)
    return (
        float(c["x"]) - margin_x <= cx <= float(c["x"]) + float(c["w"]) + margin_x
        and float(c["y"]) - margin_y <= cy <= float(c["y"]) + float(c["h"]) + margin_y
        and float(t["w"]) <= float(c["w"]) * 1.25
        and float(t["h"]) <= float(c["h"]) * 1.20
    )


def block_arrow_polygon(direction: str) -> list[list[float]]:
    if direction == "left":
        return [[1.0, 0.28], [0.38, 0.28], [0.38, 0.0], [0.0, 0.5], [0.38, 1.0], [0.38, 0.72], [1.0, 0.72]]
    if direction == "down":
        return [[0.28, 0.0], [0.72, 0.0], [0.72, 0.62], [1.0, 0.62], [0.5, 1.0], [0.0, 0.62], [0.28, 0.62]]
    if direction == "up":
        return [[0.28, 1.0], [0.72, 1.0], [0.72, 0.38], [1.0, 0.38], [0.5, 0.0], [0.0, 0.38], [0.28, 0.38]]
    return [[0.0, 0.28], [0.62, 0.28], [0.62, 0.0], [1.0, 0.5], [0.62, 1.0], [0.62, 0.72], [0.0, 0.72]]


def snap_endpoint_to_node(
    px: float,
    py: float,
    inner_nodes: list[dict],
    max_dist_px: float = 20.0,
) -> str | None:
    """Bind point (px, py) to nearest non-group node boundary as `node_id:side@ratio`."""
    best_ref = None
    best_dist = max_dist_px
    for nd in inner_nodes:
        x, y, w, h = nd["x"], nd["y"], nd["w"], nd["h"]
        # Check left edge
        if y - 8.0 <= py <= y + h + 8.0:
            d_left = abs(px - x)
            if d_left < best_dist:
                ratio = max(0.08, min(0.92, (py - y) / max(1.0, h)))
                best_dist = d_left
                best_ref = f"{nd['id']}:left@{ratio:.2f}"
            d_right = abs(px - (x + w))
            if d_right < best_dist:
                ratio = max(0.08, min(0.92, (py - y) / max(1.0, h)))
                best_dist = d_right
                best_ref = f"{nd['id']}:right@{ratio:.2f}"
        # Check top/bottom edge
        if x - 8.0 <= px <= x + w + 8.0:
            d_top = abs(py - y)
            if d_top < best_dist:
                ratio = max(0.08, min(0.92, (px - x) / max(1.0, w)))
                best_dist = d_top
                best_ref = f"{nd['id']}:top@{ratio:.2f}"
            d_bottom = abs(py - (y + h))
            if d_bottom < best_dist:
                ratio = max(0.08, min(0.92, (px - x) / max(1.0, w)))
                best_dist = d_bottom
                best_ref = f"{nd['id']}:bottom@{ratio:.2f}"
    return best_ref


LATEX_SYMBOL_MAP = {
    r"\mathcal{L}": "ℒ",
    r"\mathcal{G}": "𝒢",
    r"\mathcal{D}": "𝒟",
    r"\mathcal{X}": "𝒳",
    r"\mathcal{F}": "ℱ",
    r"\times": "×",
    r"\cdot": "·",
    r"\alpha": "α",
    r"\beta": "β",
    r"\gamma": "γ",
    r"\sigma": "σ",
    r"\theta": "θ",
    r"\lambda": "λ",
    r"\oplus": "⊕",
    r"\otimes": "⊗",
    r"\odot": "⊙",
    r"\sum": "∑",
}

MATH_SUB_RE = re.compile(
    r"(?<![A-Za-z]{2})([A-Za-z\u0370-\u03FF\u2100-\u214F\U0001D400-\U0001D7FF])_(?:\{([^}]+)\}|([A-Za-z0-9,]{1,6}))"
)


def normalize_latex_symbols(text: str) -> str:
    out = str(text or "")
    for k, v in LATEX_SYMBOL_MAP.items():
        if k in out:
            out = out.replace(k, v)
    return out


def has_cjk(text: str) -> bool:
    return bool(re.search(r"[\u4e00-\u9fff]", text))


def is_math_formula(text: str, font_family: str) -> bool:
    s = normalize_latex_symbols(text).strip()
    if "\n" in s or len(s) > 40 or has_cjk(s):
        return False
    if MATH_SUB_RE.search(s):
        return True
    if font_family == "math" and ("_" in s or "^" in s):
        return True
    return False


def _segment_intersects_box(
    p1: tuple[float, float],
    p2: tuple[float, float],
    bx0: float,
    by0: float,
    bx1: float,
    by1: float,
) -> bool:
    """Quick Liang-Barsky segment vs interior-rect intersection test for line-through-text guard."""
    x0, y0 = p1
    x1, y1 = p2
    dx, dy = x1 - x0, y1 - y0
    t0, t1 = 0.0, 1.0
    for p, q in (
        (-dx, x0 - bx0),
        (dx, bx1 - x0),
        (-dy, y0 - by0),
        (dy, by1 - y0),
    ):
        if abs(p) < 1e-9:
            if q < 0:
                return False
        else:
            r = q / p
            if p < 0:
                if r > t1:
                    return False
                if r > t0:
                    t0 = r
            else:
                if r < t0:
                    return False
                if r < t1:
                    t1 = r
    return t0 <= t1


def build_visiomaster_scene(payload: dict, asset_dir: Path) -> tuple[dict, dict]:
    scene = payload.get("scene") or {}
    title = str(payload.get("title") or "SciFig 1:1 Replica")
    slide_w_in = float(payload.get("slideW") or 13.333)
    slide_h_in = float(payload.get("slideH") or 7.5)
    canvas_w = int(payload.get("canvasW") or round(slide_w_in * 120))
    canvas_h = int(payload.get("canvasH") or round(slide_h_in * 120))
    canvas_w = max(600, canvas_w)
    canvas_h = max(360, canvas_h)

    patch_urls = payload.get("patchDataUrls") or []
    bg_hex = norm_hex(scene.get("backgroundHex"), "#FFFFFF")

    # Exact 1:1 full-bleed pixel mapping when `fullBleed=True` (matches original.png 1:1 for visual diffing!)
    full_bleed = bool(payload.get("fullBleed", False))
    pad_x = 0.0 if full_bleed else (0.28 / max(1.0, slide_w_in)) * canvas_w
    pad_y = 0.0 if full_bleed else (0.24 / max(1.0, slide_h_in)) * canvas_h
    draw_w = max(100.0, canvas_w - 2.0 * pad_x)
    draw_h = max(100.0, canvas_h - 2.0 * pad_y)

    def to_x(nx: float) -> float:
        return round(pad_x + (float(nx) / 1000.0) * draw_w, 2)

    def to_y(ny: float) -> float:
        return round(pad_y + (float(ny) / 1000.0) * draw_h, 2)

    def to_w(nw: float) -> float:
        return round(max(8.0, (float(nw) / 1000.0) * draw_w), 2)

    def to_h(nh: float) -> float:
        return round(max(8.0, (float(nh) / 1000.0) * draw_h), 2)

    nodes: list[dict] = [
        {
            "id": "page_background",
            "type": "page_background",
            "x": 0,
            "y": 0,
            "w": canvas_w,
            "h": canvas_h,
            "z": -100,
            "style": {"fill": bg_hex, "line": "none", "line_weight_pt": 0},
        }
    ]
    edges: list[dict] = []
    assets: list[dict] = []

    containers_raw = list(scene.get("containers") or [])
    texts_raw = [
        normalize_rotated_text_record(t, float(canvas_w), float(canvas_h))
        for t in (scene.get("texts") or [])
    ]
    connectors_raw = list(scene.get("connectors") or [])
    patches_raw = list(scene.get("imagePatches") or [])

    containers_sorted = sorted(
        enumerate(containers_raw),
        key=lambda kv: float(kv[1].get("w", 0)) * float(kv[1].get("h", 0)),
        reverse=True,
    )

    # Classify outer panels vs leaf content nodes
    container_roles: dict[int, str] = {}
    for orig_idx, c in containers_sorted:
        area_frac = (float(c.get("w", 0)) * float(c.get("h", 0))) / 1_000_000.0
        is_dashed = c.get("strokeStyle") in ("dash", "lgDash", "dot")
        contains_other = False
        for o_idx, other in containers_sorted:
            if o_idx == orig_idx:
                continue
            if (
                float(other.get("w", 0)) * float(other.get("h", 0))
                < float(c.get("w", 0)) * float(c.get("h", 0)) * 0.8
            ):
                ox = float(other.get("x", 0)) + float(other.get("w", 0)) / 2.0
                oy = float(other.get("y", 0)) + float(other.get("h", 0)) / 2.0
                if (
                    float(c.get("x", 0)) <= ox <= float(c.get("x", 0)) + float(c.get("w", 0))
                    and float(c.get("y", 0)) <= oy <= float(c.get("y", 0)) + float(c.get("h", 0))
                ):
                    contains_other = True
                    break
        if area_frac >= 0.14 or contains_other or (is_dashed and area_frac >= 0.06):
            container_roles[orig_idx] = "group"
        else:
            container_roles[orig_idx] = "node"

    # Merge single centered text into leaf node so moving shapes in Visio carries text automatically
    merged_text_for_container: dict[int, int] = {}
    consumed_text_indices: set[int] = set()
    for orig_idx, c in containers_sorted:
        if container_roles.get(orig_idx) != "node":
            continue
        candidates = [
            t_idx
            for t_idx, t in enumerate(texts_raw)
            if t_idx not in consumed_text_indices and is_text_inside_box(t, c)
        ]
        if len(candidates) == 1:
            t_idx = candidates[0]
            t = texts_raw[t_idx]
            tcx = float(t["x"]) + float(t["w"]) / 2.0
            tcy = float(t["y"]) + float(t["h"]) / 2.0
            ccx = float(c["x"]) + float(c["w"]) / 2.0
            ccy = float(c["y"]) + float(c["h"]) / 2.0
            if (
                abs(tcx - ccx) <= max(14.0, float(c["w"]) * 0.22)
                and abs(tcy - ccy) <= max(14.0, float(c["h"]) * 0.24)
            ):
                merged_text_for_container[orig_idx] = t_idx
                consumed_text_indices.add(t_idx)

    inner_nodes_meta: list[dict] = []
    group_counter = 0
    node_counter = 0

    for rank, (orig_idx, c) in enumerate(containers_sorted):
        role = container_roles.get(orig_idx, "node")
        x = to_x(c.get("x", 0))
        y = to_y(c.get("y", 0))
        w = to_w(c.get("w", 40))
        h = to_h(c.get("h", 30))

        fill_op = float(c.get("fillOpacity", 1.0))
        stroke_style = str(c.get("strokeStyle") or "solid")
        stroke_w = float(c.get("strokeWidthPt", 1.2))
        c_shape = str(c.get("shape") or "roundRect")
        corner_r = c.get("cornerRadius")

        fill_val = "none" if fill_op <= 0.02 else norm_hex(c.get("fillHex"), "#F8FAFC")
        line_val = (
            "none"
            if stroke_style == "none" or stroke_w <= 0.01
            else norm_hex(c.get("strokeHex"), "#1E293B")
        )

        style: dict = {
            "fill": fill_val,
            "line": line_val,
            "line_weight_pt": 0 if line_val == "none" else stroke_w,
            "line_dash": DASH_MAP.get(stroke_style, "solid"),
        }
        if fill_val != "none" and fill_op < 0.96:
            style["fill_transparency_pct"] = round((1.0 - fill_op) * 100.0, 1)

        if role == "group":
            group_counter += 1
            nid = f"group_{group_counter}"
            if c_shape == "roundRect":
                r_frac = min(0.12, max(0.0, float(corner_r if corner_r is not None else 0.05)))
                style["rounding_in"] = round(min(18.0, min(w, h) * r_frac), 2)
            nodes.append(
                {
                    "id": nid,
                    "type": "group_container",
                    "x": x,
                    "y": y,
                    "w": w,
                    "h": h,
                    "text": "",
                    "z": rank,
                    "style": style,
                }
            )
            continue

        node_counter += 1
        nid = f"node_{node_counter}"
        text_val = ""
        if orig_idx in merged_text_for_container:
            t = texts_raw[merged_text_for_container[orig_idx]]
            text_val = str(t.get("text") or "").strip()
            fk = str(t.get("fontFamily") or "sans")
            if has_cjk(text_val):
                fk = "cjk"
            ff, frole, fcands = FONT_FAMILY_MAP.get(fk, FONT_FAMILY_MAP["sans"])
            visio_angle = to_visio_angle_deg(t.get("rotationDeg"))
            is_vert = visio_angle is not None and abs((visio_angle % 180) - 90) <= 1e-3
            force_sl = should_force_single_line(text_val, vertical=is_vert)
            style.update(
                {
                    "text_color": norm_hex(t.get("colorHex"), "#0F172A"),
                    "font_family": ff,
                    "font_family_candidates": fcands,
                    "font_role": frole,
                    "font_weight": "bold" if t.get("bold") else "regular",
                    "font_italic": bool(t.get("italic", False)),
                    "font_size_pt": max(6.5, float(t.get("fontSizePt") or 11.0)),
                    "text_fit": "single_line" if force_sl else "shrink_to_fit",
                    "min_font_size_pt": 5.5,
                    "constrain_text_box": True,
                    "expand_text_box_for_single_line": False,
                    "single_line_width_safety_factor": 1.24,
                    "text_margin_left_in": 0.01,
                    "text_margin_right_in": 0.01,
                    "text_margin_top_in": 0.008,
                    "text_margin_bottom_in": 0.008,
                }
            )
            if visio_angle is not None:
                style["text_angle_deg"] = visio_angle
                style["rotated_text_inset_in"] = 0.02
                style["rotated_text_box_safety_factor"] = 1.24

        if c_shape == "ellipse":
            if text_val and len(text_val) <= 2 and text_val in OPERATOR_CHARS and max(w, h) <= canvas_w * 0.07:
                node_obj = {
                    "id": nid,
                    "type": "operator_node",
                    "x": x,
                    "y": y,
                    "w": w,
                    "h": h,
                    "symbol": text_val,
                    "z": 20 + rank,
                    "style": style,
                }
            else:
                node_obj = {
                    "id": nid,
                    "type": "ellipse_node",
                    "x": x,
                    "y": y,
                    "w": w,
                    "h": h,
                    "text": text_val,
                    "z": 20 + rank,
                    "style": style,
                }
        elif c_shape == "diamond":
            node_obj = {
                "id": nid,
                "type": "decision_diamond",
                "x": x,
                "y": y,
                "w": w,
                "h": h,
                "text": text_val,
                "z": 18 + rank,
                "style": style,
            }
        elif c_shape == "trapezoid":
            node_obj = {
                "id": nid,
                "type": "trapezoid_node",
                "x": x,
                "y": y,
                "w": w,
                "h": h,
                "text": text_val,
                "orientation": "right" if h > w * 1.15 else "up",
                "taper_ratio": 0.2,
                "z": 18 + rank,
                "style": style,
            }
        elif c_shape == "cuboid":
            node_obj = {
                "id": nid,
                "type": "cuboid_node",
                "x": x,
                "y": y,
                "w": w,
                "h": h,
                "text": text_val,
                "depth_x_in": round(max(10.0, min(28.0, w * 0.22)), 2),
                "depth_y_in": round(-max(8.0, min(22.0, h * 0.14)), 2),
                "z": 18 + rank,
                "style": style,
            }
        elif c_shape == "parallelogram":
            node_obj = {
                "id": nid,
                "type": "polygon_node",
                "x": x,
                "y": y,
                "w": w,
                "h": h,
                "points": [[0.18, 0.0], [1.0, 0.0], [0.82, 1.0], [0.0, 1.0]],
                "text": text_val,
                "z": 18 + rank,
                "style": style,
            }
        elif c_shape == "hexagon":
            node_obj = {
                "id": nid,
                "type": "polygon_node",
                "x": x,
                "y": y,
                "w": w,
                "h": h,
                "points": [[0.18, 0.0], [0.82, 0.0], [1.0, 0.5], [0.82, 1.0], [0.18, 1.0], [0.0, 0.5]],
                "text": text_val,
                "z": 18 + rank,
                "style": style,
            }
        elif c_shape == "rect" or (corner_r is not None and float(corner_r) <= 0.01):
            node_z = (
                (130 + rank)
                if (fill_val != "none" and (w * h) < (canvas_w * canvas_h * 0.0045))
                else (15 + rank)
            )
            node_obj = {
                "id": nid,
                "type": "process_box",
                "x": x,
                "y": y,
                "w": w,
                "h": h,
                "text": text_val,
                "z": node_z,
                "style": style,
            }
        else:
            node_z = (
                (130 + rank)
                if (fill_val != "none" and (w * h) < (canvas_w * canvas_h * 0.0045))
                else (15 + rank)
            )
            r_frac = min(0.16, max(0.02, float(corner_r if corner_r is not None else 0.07)))
            style["rounding_in"] = round(min(14.0, min(w, h) * r_frac), 2)
            node_obj = {
                "id": nid,
                "type": "rounded_process",
                "x": x,
                "y": y,
                "w": w,
                "h": h,
                "text": text_val,
                "z": node_z,
                "style": style,
            }

        nodes.append(node_obj)
        inner_nodes_meta.append({"id": nid, "x": x, "y": y, "w": w, "h": h})

    # Image Patches -> Visiomaster `image_tile` + `assets`
    for idx, p in enumerate(patches_raw):
        data_url = patch_urls[idx] if idx < len(patch_urls) else None
        if not data_url:
            continue
        img_file = decode_data_url_to_file(data_url, asset_dir, f"patch_{idx + 1}")
        if not img_file:
            continue
        aid = f"asset_patch_{idx + 1}"
        assets.append({"id": aid, "kind": "image", "path": str(img_file)})
        nodes.append(
            {
                "id": f"img_tile_{idx + 1}",
                "type": "image_tile",
                "asset_ref": aid,
                "x": to_x(p.get("x", 0)),
                "y": to_y(p.get("y", 0)),
                "w": to_w(p.get("w", 80)),
                "h": to_h(p.get("h", 80)),
                "z": 35 + idx,
                "style": {"line": "none", "line_weight_pt": 0},
            }
        )

    # Connectors: Block Arrows -> `polygon_node`, Brackets -> `bracket`, Lines/Arrows -> semantic Visiomaster edges
    aux_counter = 0
    edge_counter = 0
    bound_edges = 0
    for ln in connectors_raw:
        ctype = str(ln.get("connectorType") or "straight")
        color_hex = norm_hex(ln.get("colorHex"), "#1E293B")
        width_pt = max(0.6, float(ln.get("widthPt") or 1.2))
        dash_key = DASH_MAP.get(str(ln.get("style") or "solid"), "solid")

        if ctype == "blockArrow":
            aux_counter += 1
            direction = str(ln.get("direction") or "right")
            fill_hex = norm_hex(ln.get("fillHex") or color_hex, "#CBD5E1")
            nodes.append(
                {
                    "id": f"block_arrow_{aux_counter}",
                    "type": "polygon_node",
                    "x": to_x(ln.get("x", 0)),
                    "y": to_y(ln.get("y", 0)),
                    "w": to_w(ln.get("w", 40)),
                    "h": to_h(ln.get("h", 32)),
                    "points": block_arrow_polygon(direction),
                    "text": "",
                    "z": 45 + aux_counter,
                    "style": {
                        "fill": fill_hex,
                        "line": color_hex if float(ln.get("widthPt") or 0) > 0.05 else "none",
                        "line_weight_pt": width_pt if float(ln.get("widthPt") or 0) > 0.05 else 0,
                    },
                }
            )
            continue

        if ctype == "bracket":
            aux_counter += 1
            direction = str(ln.get("direction") or "leftBrace")
            orient_map = {
                "leftBrace": "left",
                "rightBrace": "right",
                "topBrace": "up",
                "bottomBrace": "down",
                "leftBracket": "left",
                "rightBracket": "right",
                "topBracket": "up",
                "bottomBracket": "down",
            }
            bw_raw = to_w(ln.get("w", 14))
            bh_raw = to_h(ln.get("h", 60))
            orient = orient_map.get(direction)
            if orient is None:
                orient = "down" if bw_raw > bh_raw * 1.6 else "left"
            shape_kind = "curly" if "Brace" in direction else "square"
            is_horiz = orient in ("up", "down")
            nodes.append(
                {
                    "id": f"bracket_{aux_counter}",
                    "type": "bracket",
                    "x": to_x(ln.get("x", 0)),
                    "y": to_y(ln.get("y", 0)),
                    "w": max(24.0, bw_raw) if is_horiz else max(8.0, min(22.0, bw_raw)),
                    "h": max(8.0, min(22.0, bh_raw)) if is_horiz else max(22.0, bh_raw),
                    "orientation": orient,
                    "shape": shape_kind,
                    "z": 45 + aux_counter,
                    "style": {
                        "line": color_hex,
                        "line_weight_pt": width_pt,
                        "line_dash": dash_key,
                    },
                }
            )
            continue

        pts = ln.get("points") or []
        if len(pts) < 2:
            continue
        px_pts = [[to_x(p[0]), to_y(p[1])] for p in pts]
        p_start = px_pts[0]
        p_end = px_pts[-1]
        if math.hypot(p_end[0] - p_start[0], p_end[1] - p_start[1]) < 4.0 and len(px_pts) == 2:
            continue

        edge_counter += 1
        start_arrow = str(ln.get("startArrow") or "none")
        end_arrow = str(ln.get("endArrow") or "none")

        # NEVER warp smooth curves (e.g. Q/K/V trifurcation arcs) by force-snapping endpoints onto boxes!
        if ctype == "curve":
            from_ref = None
            to_ref = None
        else:
            from_ref = snap_endpoint_to_node(p_start[0], p_start[1], inner_nodes_meta, max_dist_px=14.0)
            to_ref = snap_endpoint_to_node(p_end[0], p_end[1], inner_nodes_meta, max_dist_px=14.0)
            if from_ref and to_ref and from_ref.split(":")[0] == to_ref.split(":")[0]:
                from_ref = None
                to_ref = None
            if from_ref or to_ref:
                bound_edges += 1

        is_dashed = dash_key in ("dash", "dot")
        is_multi = len(px_pts) > 2 or ctype == "elbow"
        dx = abs(p_end[0] - p_start[0])
        dy = abs(p_end[1] - p_start[1])

        edge_style = {
            "line": color_hex,
            "line_weight_pt": width_pt,
            "line_dash": dash_key,
            "end_arrow": end_arrow,
            "begin_arrow": start_arrow,
            "arrow_size": "small",
        }

        if ctype == "curve":
            edge_type = "loop_arrow"
            route = "straight"
            edge_style["curve_mode"] = "smooth"
            edge_style["smooth_samples"] = 28
            edge_style["curve_tolerance"] = 0.004
        elif is_dashed and end_arrow != "none":
            edge_type = "dashed_feedback_path"
            route = "orthogonal" if is_multi else "straight"
        elif end_arrow == "none" and start_arrow == "none" and not is_multi:
            edge_type = "line_segment"
            route = "straight"
        elif is_multi:
            edge_type = "rounded_orthogonal_connector"
            route = "rounded_orthogonal"
            edge_style["corner_radius_in"] = 0.07
            edge_style["corner_samples"] = 10
        elif dy <= 8.0:
            edge_type = "lane_arrow"
            route = "horizontal"
        elif dx <= 8.0:
            edge_type = "lane_arrow"
            route = "vertical"
        else:
            edge_type = "arrow_connector"
            route = "straight"

        edge_obj: dict = {
            "id": f"edge_{edge_counter}",
            "type": edge_type,
            "route": route,
            "z": 100 + edge_counter,
            "style": edge_style,
        }
        if ctype == "curve":
            edge_obj["curve_mode"] = "smooth"
            if len(px_pts) > 2:
                edge_obj["points"] = px_pts[1:-1]
        if from_ref:
            edge_obj["from"] = from_ref
        else:
            edge_obj["from_point"] = p_start

        if to_ref:
            edge_obj["to"] = to_ref
        else:
            edge_obj["to_point"] = p_end

        if ctype != "curve":
            if is_multi and len(px_pts) > 2:
                edge_obj["points"] = px_pts[1:-1]
                edge_obj["orthogonalize_points"] = True
            elif route == "straight" and dx > 8.0 and dy > 8.0:
                edge_obj["allow_diagonal"] = True

        edges.append(edge_obj)

    # Pre-collect connector segments (in px) for Zero-Line-Through-Text halo detection
    conn_segments_px: list[tuple[tuple[float, float], tuple[float, float]]] = []
    for ln in connectors_raw:
        pts = ln.get("points") or []
        if len(pts) >= 2:
            for si in range(len(pts) - 1):
                conn_segments_px.append(
                    ((to_x(pts[si][0]), to_y(pts[si][1])), (to_x(pts[si + 1][0]), to_y(pts[si + 1][1])))
                )

    solid_containers_px = sorted(
        [
            (
                to_x(c.get("x", 0)),
                to_y(c.get("y", 0)),
                to_x(c.get("x", 0)) + to_w(c.get("w", 0)),
                to_y(c.get("y", 0)) + to_h(c.get("h", 0)),
                norm_hex(c.get("fillHex"), bg_hex),
            )
            for c in containers_raw
            if float(c.get("fillOpacity", 1.0)) > 0.2
        ],
        key=lambda b: (b[2] - b[0]) * (b[3] - b[1]),
    )

    # Remaining Independent Texts -> `math_text` or `text_block`
    txt_counter = 0
    for t_idx, t in enumerate(texts_raw):
        if t_idx in consumed_text_indices:
            continue
        text_val = normalize_latex_symbols(str(t.get("text") or "").strip())
        if not text_val:
            continue
        txt_counter += 1
        fk = str(t.get("fontFamily") or "sans")
        if has_cjk(text_val):
            fk = "cjk"
        ff, frole, fcands = FONT_FAMILY_MAP.get(fk, FONT_FAMILY_MAP["sans"])
        use_math = is_math_formula(text_val, fk)

        visio_angle = to_visio_angle_deg(t.get("rotationDeg"))
        is_vert = visio_angle is not None and abs((visio_angle % 180) - 90) <= 1e-3
        force_sl = should_force_single_line(text_val, vertical=is_vert)

        x = to_x(t.get("x", 0))
        y = to_y(t.get("y", 0))
        if is_vert:
            # Keep narrow vertical width tight, pad long vertical height generously
            w = round(max(18.0, to_w(t.get("w", 24)) * 1.10), 2)
            h = round(max(36.0, to_h(t.get("h", 90)) * 1.12), 2)
        else:
            # Free-standing horizontal captions/titles get generous horizontal room centered around original center
            raw_w = max(24.0, to_w(t.get("w", 60)))
            w = round(raw_w * 1.18, 2)
            x = round(max(2.0, x - (w - raw_w) / 2.0), 2)
            h = round(max(18.0, to_h(t.get("h", 24)) * 1.10), 2)

        # Zero-Line-Through-Text guard: if a connector crosses this free label, add a clean local halo fill
        crossed_by_line = any(
            _segment_intersects_box(p1, p2, x + 2.0, y + 2.0, x + w - 2.0, y + h - 2.0)
            for p1, p2 in conn_segments_px
        )
        halo_fill = "none"
        if crossed_by_line and not use_math and not is_vert:
            tcx, tcy = x + w / 2.0, y + h / 2.0
            halo_fill = bg_hex
            for bx0, by0, bx1, by1, bfill in solid_containers_px:
                if bx0 <= tcx <= bx1 and by0 <= tcy <= by1:
                    halo_fill = bfill
                    break

        txt_style: dict = {
            "fill": halo_fill,
            "line": "none",
            "text_color": norm_hex(t.get("colorHex"), "#0F172A"),
            "font_family": ff,
            "font_family_candidates": fcands,
            "font_role": "math" if use_math else frole,
            "font_weight": "bold" if t.get("bold") else "regular",
            "font_italic": bool(t.get("italic", False)),
            "font_size_pt": max(6.5, float(t.get("fontSizePt") or 10.5)),
            "text_fit": "math_label" if use_math else ("single_line" if force_sl else "shrink_to_fit"),
            "min_font_size_pt": 7.5 if not is_vert and len(text_val) >= 12 else 5.5,
            "constrain_text_box": is_vert,
            "expand_text_box_for_single_line": not is_vert,
            "single_line_width_safety_factor": 1.22,
            "text_margin_in": 0.01,
        }
        if visio_angle is not None:
            txt_style["text_angle_deg"] = visio_angle
            txt_style["rotated_text_inset_in"] = 0.01
            txt_style["rotated_text_box_safety_factor"] = 1.24

        nodes.append(
            {
                "id": f"txt_{txt_counter}",
                "type": "math_text" if use_math else "text_block",
                "x": x,
                "y": y,
                "w": w,
                "h": h,
                "text": text_val,
                "z": 200 + txt_counter,
                "style": txt_style,
            }
        )

    visio_scene = {
        "version": "0.1",
        "metadata": {
            "title": title,
            "created_by": "scifig.visiomaster_bridge",
            "style_profile": "paper_white",
            "fidelity": "replica",
            "source_aspect_ratio": round(canvas_w / max(1.0, canvas_h), 4),
        },
        "page": {
            "width": canvas_w,
            "height": canvas_h,
            "units": "px",
            "origin": "top-left",
            "target_width_in": round(slide_w_in, 4),
            "background": bg_hex,
        },
        "nodes": nodes,
        "edges": edges,
        "assets": assets,
    }

    stats = {
        "nodeCount": len(nodes) - 1,  # exclude page_background
        "edgeCount": len(edges),
        "mergedLabeledNodes": len(merged_text_for_container),
        "boundPortEdges": bound_edges,
    }
    return visio_scene, stats


def run_visiomaster_pipeline(
    payload: dict,
    out_dir: Path,
    basename: str,
    visible: bool = False,
    keep_open: bool = False,
    skip_svg: bool = False,
) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="scifig-visiomaster-") as tmp_str:
        tmp_dir = Path(tmp_str)
        visio_scene, stats = build_visiomaster_scene(payload, tmp_dir)
        scene_path = tmp_dir / f"{basename}.scene.json"
        scene_path.write_text(
            json.dumps(visio_scene, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

        # Run scene_validate.py, scene_audit.py, and Visio COM rendering concurrently
        # so validation/audit never delay Visio startup (zero quality loss).
        import concurrent.futures

        cmd = [
            sys.executable,
            str(SCENE_TO_VISIO_PY),
            str(scene_path),
            "--output-dir",
            str(out_dir),
            "--basename",
            basename,
            "--no-autofix",
            "--skip-rebuild-gate",
        ]
        if visible:
            cmd.append("--visible")
        if keep_open:
            cmd.append("--keep-open")
        if skip_svg:
            cmd.append("--skip-svg")

        def _run_validate():
            return subprocess.run(
                [sys.executable, str(SCENE_VALIDATE_PY), str(scene_path)],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=60,
            )

        def _run_audit():
            return subprocess.run(
                [sys.executable, str(SCENE_AUDIT_PY), str(scene_path)],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=60,
            )

        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            val_future = pool.submit(_run_validate)
            audit_future = pool.submit(_run_audit)
            try:
                render_proc = subprocess.run(
                    cmd,
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    timeout=300,
                )
            except subprocess.TimeoutExpired as exc:
                raise RuntimeError(
                    f"Visio COM 渲染超时（超过 300s，当前图元数 {stats['nodeCount']} 节点 / {stats['edgeCount']} 连线），"
                    f"请检查桌面是否弹出 Visio 对话框或存在卡死的 VISIO.EXE 进程。"
                ) from exc
            val_proc = val_future.result()
            audit_proc = audit_future.result()

        val_out = (val_proc.stdout or "") + "\n" + (val_proc.stderr or "")
        val_errors = sum(1 for ln in val_out.splitlines() if ln.strip().startswith("- ") or "ERROR" in ln)
        val_warnings = sum(1 for ln in val_out.splitlines() if "WARNING" in ln or "WARN" in ln)

        audit_out = (audit_proc.stdout or "") + "\n" + (audit_proc.stderr or "")
        audit_issues = sum(
            1
            for ln in audit_out.splitlines()
            if any(tag in ln for tag in ("[REBUILD]", "[WARNING]", "[WARN]", "[ERROR]"))
        )
        if render_proc.returncode != 0:
            raise RuntimeError(
                f"Visiomaster scene_to_visio.py failed (exit {render_proc.returncode}): "
                f"{(render_proc.stderr or render_proc.stdout).strip()[:500]}"
            )

        vsdx_path = out_dir / f"{basename}.vsdx"
        svg_path = out_dir / f"{basename}.svg"
        png_path = out_dir / f"{basename}.png"
        if not vsdx_path.exists():
            raise RuntimeError("Visiomaster completed without writing .vsdx file.")

        return {
            "ok": True,
            "skill": "Visiomaster",
            "backend": "visio-com",
            "vsdxPath": str(vsdx_path),
            "svgPath": str(svg_path) if svg_path.exists() else None,
            "pngPath": str(png_path) if png_path.exists() else None,
            "openedOnDesktop": bool(keep_open),
            "nodeCount": stats["nodeCount"],
            "edgeCount": stats["edgeCount"],
            "mergedLabeledNodes": stats["mergedLabeledNodes"],
            "boundPortEdges": stats["boundPortEdges"],
            "validateExitCode": val_proc.returncode,
            "validationErrors": val_errors if val_proc.returncode != 0 else 0,
            "validationWarnings": val_warnings,
            "auditIssues": audit_issues,
        }


def main() -> int:
    if len(sys.argv) < 4:
        sys.stderr.write(
            "Usage: run_visiomaster_vsdx.py <input.json> <output_dir> <basename> [--visible] [--keep-open]\n"
        )
        return 2
    input_json = Path(sys.argv[1]).resolve()
    out_dir = Path(sys.argv[2]).resolve()
    basename = sys.argv[3].strip() or "scifig_replica"
    extra = set(sys.argv[4:])
    visible = "--visible" in extra or "--keep-open" in extra
    keep_open = "--keep-open" in extra
    skip_svg = "--skip-svg" in extra
    payload = json.loads(input_json.read_text(encoding="utf-8"))
    report = run_visiomaster_pipeline(
        payload,
        out_dir,
        basename,
        visible=visible,
        keep_open=keep_open,
        skip_svg=skip_svg,
    )
    sys.stdout.write(json.dumps(report, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
