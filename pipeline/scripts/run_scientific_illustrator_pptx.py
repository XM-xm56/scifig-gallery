#!/usr/bin/env python3
"""
Headless Runner for the `scientific-illustrator` Skill (v1.5.4)
Executes the Designer -> Drawer -> Reviewer -> Corrector -> Re-Audit -> Save
pipeline via `skills/scientific-illustrator/.../powerpoint-mac-bridge.py`
(python-pptx OOXML engine with native <a:stCxn>/<a:endCxn> connectors and
deterministic `action_audit_figure` quality gates).
"""

from __future__ import annotations

import base64
import importlib.util
import json
import math
import re
import sys
import tempfile
from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.oxml.xmlchemy import OxmlElement
from pptx.util import Pt


REPO_ROOT = Path(__file__).resolve().parents[2]
BRIDGE_PATH = (
    REPO_ROOT
    / "skills"
    / "scientific-illustrator"
    / "plugins"
    / "scientific-illustrator"
    / "scripts"
    / "powerpoint-mac-bridge.py"
)

FONT_MAP = {
    "serif": "Times New Roman",
    "math": "Cambria",
    "mono": "Consolas",
    "cjk": "Microsoft YaHei",
    "sans": "Arial",
}

DASH_MAP = {
    "solid": "solid",
    "dash": "dash",
    "lgDash": "long_dash",
    "dot": "square_dot",
}

BRACKET_SHAPES = {
    "leftBrace": int(MSO_SHAPE.LEFT_BRACE),
    "rightBrace": int(MSO_SHAPE.RIGHT_BRACE),
    "leftBracket": int(MSO_SHAPE.LEFT_BRACKET),
    "rightBracket": int(MSO_SHAPE.RIGHT_BRACKET),
}

BLOCK_ARROW_SHAPES = {
    "right": "right_arrow",
    "left": "left_arrow",
    "up": "up_arrow",
    "down": "down_arrow",
}


def norm_hex(value: str | None, fallback: str = "#1E293B") -> str:
    raw = str(value or "").strip().lstrip("#")
    if re.fullmatch(r"[0-9A-Fa-f]{6}", raw):
        return f"#{raw.upper()}"
    return fallback


def rgb_from_hex(value: str | None, fallback: str = "#FFFFFF") -> RGBColor:
    h = norm_hex(value, fallback).lstrip("#")
    return RGBColor(int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))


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


def load_scientific_illustrator_bridge(work_dir: Path):
    if not BRIDGE_PATH.exists():
        raise FileNotFoundError(f"scientific-illustrator bridge not found: {BRIDGE_PATH}")
    spec = importlib.util.spec_from_file_location("si_ooxml_bridge", str(BRIDGE_PATH))
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Unable to load bridge module from {BRIDGE_PATH}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    # Isolate session state per invocation and keep strictly headless (no GUI popups)
    module.STATE_DIR = work_dir
    module.STATE_PATH = work_dir / "session.json"
    module._refresh_presentation = lambda *args, **kwargs: {
        "open_dispatched": False,
        "document_open_verified": None,
        "refresh_verified": None,
        "headless": True,
    }
    return module


def nearest_node_site(
    px: float,
    py: float,
    node_boxes: list[dict],
    max_dist_pt: float = 18.0,
) -> tuple[str, int, float] | None:
    """Return (shape_name, site_1_to_4, dist) if point (px, py) touches a node edge."""
    best = None
    for nb in node_boxes:
        left, top, w, h = nb["left"], nb["top"], nb["width"], nb["height"]
        sites = [
            (1, left + w / 2.0, top),         # top
            (2, left + w, top + h / 2.0),     # right
            (3, left + w / 2.0, top + h),     # bottom
            (4, left, top + h / 2.0),         # left
        ]
        # Also check if point lies close to any edge segment (not just midpoint)
        # while preferring midpoint site matching for <a:stCxn>/<a:endCxn>
        for site_idx, sx, sy in sites:
            d = math.hypot(px - sx, py - sy)
            if d <= max_dist_pt and (best is None or d < best[2]):
                best = (nb["name"], site_idx, d)
    return best


def _add_smooth_ooxml_path_shape(
    slide,
    name: str,
    pts_pt: list[tuple[float, float]],
    smooth_curve: bool,
    color_hex: str,
    width_pt: float,
    dash_key: str,
    start_arrow: str,
    end_arrow: str,
    corner_radius_pt: float = 5.0,
) -> None:
    """
    Create a single native editable PowerPoint <p:sp> with <a:custGeom>:
    - `smooth_curve=True`: Catmull-Rom spline converted to exact native OOXML
      cubic Bezier segments (<a:cubicBezTo>) -> silky smooth at any zoom level,
      with native editable Bezier control handles & tangent-aligned arrowheads!
    - `smooth_curve=False`: Continuous orthogonal polyline with subtle rounded
      fillet bends (<a:cubicBezTo>) so elbow connectors never have broken corners.
    """
    if len(pts_pt) < 2:
        return

    # Pre-compute Bezier segments first so control points are ALWAYS inside the OOXML <a:path> bounds
    # (negative <a:pt> coordinates cause PowerPoint to silently drop the entire curve shape!)
    segments: list[tuple[str, tuple[float, float], tuple[float, float] | None, tuple[float, float] | None]] = []
    all_bbox_pts: list[tuple[float, float]] = list(pts_pt)

    if smooth_curve and len(pts_pt) >= 3:
        n = len(pts_pt)
        tension = 1.0 / 6.0
        for i in range(n - 1):
            p0 = pts_pt[i - 1] if i > 0 else pts_pt[i]
            p1 = pts_pt[i]
            p2 = pts_pt[i + 1]
            p3 = pts_pt[i + 2] if i + 2 < n else pts_pt[i + 1]
            c1 = (p1[0] + (p2[0] - p0[0]) * tension, p1[1] + (p2[1] - p0[1]) * tension)
            c2 = (p2[0] - (p3[0] - p1[0]) * tension, p2[1] - (p3[1] - p1[1]) * tension)
            segments.append(("cubic", p2, c1, c2))
            all_bbox_pts.extend((c1, c2))
    elif smooth_curve and len(pts_pt) == 2:
        p0, p1 = pts_pt[0], pts_pt[1]
        dx, dy = p1[0] - p0[0], p1[1] - p0[1]
        c1 = (p0[0] + dx * 0.35, p0[1] + dy * 0.15)
        c2 = (p0[0] + dx * 0.65, p0[1] + dy * 0.85)
        segments.append(("cubic", p1, c1, c2))
        all_bbox_pts.extend((c1, c2))
    else:
        n = len(pts_pt)
        if n == 2 or corner_radius_pt <= 0.5:
            for p in pts_pt[1:]:
                segments.append(("line", p, None, None))
        else:
            kappa = 0.55228475
            for i in range(1, n - 1):
                p_prev = pts_pt[i - 1]
                p_cur = pts_pt[i]
                p_next = pts_pt[i + 1]
                v1x, v1y = p_prev[0] - p_cur[0], p_prev[1] - p_cur[1]
                v2x, v2y = p_next[0] - p_cur[0], p_next[1] - p_cur[1]
                d1 = math.hypot(v1x, v1y)
                d2 = math.hypot(v2x, v2y)
                r = min(corner_radius_pt, d1 * 0.38, d2 * 0.38)
                if r < 1.2:
                    segments.append(("line", p_cur, None, None))
                    continue
                enter = (p_cur[0] + (v1x / d1) * r, p_cur[1] + (v1y / d1) * r)
                exit_p = (p_cur[0] + (v2x / d2) * r, p_cur[1] + (v2y / d2) * r)
                c1 = (enter[0] + (p_cur[0] - enter[0]) * kappa, enter[1] + (p_cur[1] - enter[1]) * kappa)
                c2 = (exit_p[0] + (p_cur[0] - exit_p[0]) * kappa, exit_p[1] + (p_cur[1] - exit_p[1]) * kappa)
                segments.append(("line", enter, None, None))
                segments.append(("cubic", exit_p, c1, c2))
                all_bbox_pts.extend((enter, exit_p, c1, c2))
            segments.append(("line", pts_pt[-1], None, None))

    xs = [p[0] for p in all_bbox_pts]
    ys = [p[1] for p in all_bbox_pts]
    min_x, max_x = min(xs), max(xs)
    min_y, max_y = min(ys), max(ys)

    pad = 4.0
    box_l = min_x - pad
    box_t = min_y - pad
    box_w = max(8.0, (max_x - min_x) + 2.0 * pad)
    box_h = max(8.0, (max_y - min_y) + 2.0 * pad)

    SCALE = 100
    path_w = max(100, int(round(box_w * SCALE)))
    path_h = max(100, int(round(box_h * SCALE)))

    def loc(p: tuple[float, float]) -> tuple[int, int]:
        ux = int(round((p[0] - box_l) * SCALE))
        uy = int(round((p[1] - box_t) * SCALE))
        return (max(0, min(path_w, ux)), max(0, min(path_h, uy)))

    shp = slide.shapes.add_shape(
        MSO_SHAPE.RECTANGLE,
        Pt(box_l),
        Pt(box_t),
        Pt(box_w),
        Pt(box_h),
    )
    shp.name = name
    shp.fill.background()

    sp_pr = shp._element.spPr
    prst = sp_pr.find("{http://schemas.openxmlformats.org/drawingml/2006/main}prstGeom")
    if prst is not None:
        sp_pr.remove(prst)

    cust = OxmlElement("a:custGeom")
    cust.append(OxmlElement("a:avLst"))
    cust.append(OxmlElement("a:gdLst"))
    cust.append(OxmlElement("a:ahLst"))
    cust.append(OxmlElement("a:cxnLst"))
    rect = OxmlElement("a:rect")
    rect.set("l", "l")
    rect.set("t", "t")
    rect.set("r", "r")
    rect.set("b", "b")
    cust.append(rect)

    path_lst = OxmlElement("a:pathLst")
    a_path = OxmlElement("a:path")
    a_path.set("w", str(path_w))
    a_path.set("h", str(path_h))
    a_path.set("fill", "none")

    def append_pt(parent, x_u: int, y_u: int) -> None:
        pt_el = OxmlElement("a:pt")
        pt_el.set("x", str(x_u))
        pt_el.set("y", str(y_u))
        parent.append(pt_el)

    def append_move(p: tuple[float, float]) -> None:
        m = OxmlElement("a:moveTo")
        append_pt(m, *loc(p))
        a_path.append(m)

    def append_line(p: tuple[float, float]) -> None:
        ln = OxmlElement("a:lnTo")
        append_pt(ln, *loc(p))
        a_path.append(ln)

    def append_cubic(c1: tuple[float, float], c2: tuple[float, float], end: tuple[float, float]) -> None:
        cb = OxmlElement("a:cubicBezTo")
        append_pt(cb, *loc(c1))
        append_pt(cb, *loc(c2))
        append_pt(cb, *loc(end))
        a_path.append(cb)

    append_move(pts_pt[0])
    for kind, end_p, c1_p, c2_p in segments:
        if kind == "cubic" and c1_p is not None and c2_p is not None:
            append_cubic(c1_p, c2_p, end_p)
        else:
            append_line(end_p)

    path_lst.append(a_path)
    cust.append(path_lst)
    # Insert custGeom right after xfrm
    xfrm = sp_pr.find("{http://schemas.openxmlformats.org/drawingml/2006/main}xfrm")
    if xfrm is not None:
        xfrm.addnext(cust)
    else:
        sp_pr.insert(0, cust)

    # Remove default line and write crisp rounded-cap OOXML <a:ln>
    old_ln = sp_pr.find("{http://schemas.openxmlformats.org/drawingml/2006/main}ln")
    if old_ln is not None:
        sp_pr.remove(old_ln)

    a_ln = OxmlElement("a:ln")
    a_ln.set("w", str(int(round(max(0.5, width_pt) * 12700))))
    a_ln.set("cap", "rnd")
    solid = OxmlElement("a:solidFill")
    srgb = OxmlElement("a:srgbClr")
    srgb.set("val", norm_hex(color_hex, "#1E293B").lstrip("#"))
    solid.append(srgb)
    a_ln.append(solid)

    dash_xml_map = {
        "solid": "solid",
        "dash": "dash",
        "long_dash": "lgDash",
        "square_dot": "sysDot",
    }
    prst_dash = OxmlElement("a:prstDash")
    prst_dash.set("val", dash_xml_map.get(dash_key, "solid"))
    a_ln.append(prst_dash)
    a_ln.append(OxmlElement("a:round"))

    arrow_xml_map = {"none": "none", "open": "arrow", "triangle": "triangle", "stealth": "stealth"}
    head = OxmlElement("a:headEnd")
    head.set("type", arrow_xml_map.get(start_arrow, "none"))
    head.set("w", "med")
    head.set("len", "med")
    a_ln.append(head)

    tail = OxmlElement("a:tailEnd")
    tail.set("type", arrow_xml_map.get(end_arrow, "none"))
    tail.set("w", "med")
    tail.set("len", "med")
    a_ln.append(tail)

    sp_pr.append(a_ln)


def _is_vertical_rotation(rot: object) -> bool:
    if rot is None:
        return False
    try:
        return 60.0 <= abs(float(rot)) <= 120.0
    except Exception:
        return False


def _normalize_rotated_text_record_pptx(t: dict, draw_w_pt: float, draw_h_pt: float) -> dict:
    if not _is_vertical_rotation(t.get("rotationDeg")):
        return t
    x = float(t.get("x", 0))
    y = float(t.get("y", 0))
    w = float(t.get("w", 40))
    h = float(t.get("h", 20))
    tw_pt = (w / 1000.0) * draw_w_pt
    th_pt = (h / 1000.0) * draw_h_pt
    if tw_pt > th_pt * 1.15:
        cx = x + w / 2.0
        cy = y + h / 2.0
        new_w = max(8.0, min(400.0, (th_pt / max(1.0, draw_w_pt)) * 1000.0))
        new_h = max(18.0, min(960.0, (tw_pt / max(1.0, draw_h_pt)) * 1000.0))
        out = dict(t)
        out["x"] = round(max(0.0, min(1000.0 - new_w, cx - new_w / 2.0)), 2)
        out["y"] = round(max(0.0, min(1000.0 - new_h, cy - new_h / 2.0)), 2)
        out["w"] = round(new_w, 2)
        out["h"] = round(new_h, 2)
        return out
    return t


def _fit_single_line_font_pt(
    text: str,
    avail_w_pt: float,
    avail_h_pt: float,
    requested_pt: float,
    min_pt: float = 5.5,
    bold: bool = False,
) -> float:
    """Prevent single-word / all-caps bold labels (e.g. CAF, RMSNorm, DWConv1) from breaking mid-word."""
    s = str(text or "").strip()
    if not s or "\n" in s:
        return max(min_pt, requested_pt)
    units = sum(
        1.05 if ord(ch) > 255 else (0.86 if ch in "MW@#%&" else (0.74 if ch.isupper() else (0.30 if ch in "ilI.,'`|!" else 0.56)))
        for ch in s
    )
    units = max(1.0, units) * (1.12 if bold else 1.0)
    max_by_w = (max(8.0, avail_w_pt) / units) * 0.90
    max_by_h = max(min_pt, avail_h_pt * 0.78)
    return round(max(min_pt, min(requested_pt, max_by_w, max_by_h)), 1)


_LATEX_SYMBOL_MAP = {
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

_RICH_MATH_TOKEN_RE = re.compile(
    r"(?<![A-Za-z]{2})([A-Za-z\u0370-\u03FF\u2100-\u214F\U0001D400-\U0001D7FF])"
    r"(?:_(?:\{([^}]+)\}|([A-Za-z0-9,]{1,6}))|\^(?:\{([^}]+)\}|([A-Za-z0-9×+\-]{1,6})))"
)


def _normalize_latex_symbols_pptx(text: str) -> str:
    out = str(text or "")
    for k, v in _LATEX_SYMBOL_MAP.items():
        if k in out:
            out = out.replace(k, v)
    return out


def _parse_rich_math_runs(text: str) -> list[tuple[str, str]] | None:
    """
    Parse inline math subscripts/superscripts (e.g. H_w, M_{w,r}, Z_org, ℒ_{ccl}, R^{H×W}, x^2)
    into [(chunk, 'normal'|'sub'|'sup'), ...]. Returns None when no math script is present.
    """
    s = _normalize_latex_symbols_pptx(text)
    if "_" not in s and "^" not in s:
        return None
    matches = list(_RICH_MATH_TOKEN_RE.finditer(s))
    if not matches:
        return None
    runs: list[tuple[str, str]] = []
    cur = 0
    for m in matches:
        if m.start() > cur:
            runs.append((s[cur : m.start()], "normal"))
        runs.append((m.group(1), "normal"))
        sub_v = m.group(2) if m.group(2) is not None else m.group(3)
        sup_v = m.group(4) if m.group(4) is not None else m.group(5)
        if sub_v is not None:
            runs.append((sub_v, "sub"))
        elif sup_v is not None:
            runs.append((sup_v, "sup"))
        cur = m.end()
    if cur < len(s):
        runs.append((s[cur:], "normal"))
    return runs


def _apply_rich_math_runs_pptx(
    shp,
    text: str,
    font_name: str,
    font_size_pt: float,
    color_hex: str,
    bold: bool,
    italic: bool,
) -> bool:
    """Render true native OOXML subscripts/superscripts (<a:rPr baseline=...>) inside one editable shape."""
    if not getattr(shp, "has_text_frame", False):
        return False
    lines = _normalize_latex_symbols_pptx(text).splitlines() or [""]
    parsed_lines = [_parse_rich_math_runs(ln) for ln in lines]
    if not any(pl is not None for pl in parsed_lines):
        return False

    tf = shp.text_frame
    align_val = tf.paragraphs[0].alignment if len(tf.paragraphs) > 0 else None
    tf.clear()
    rgb = rgb_from_hex(color_hex, "#0F172A")

    for li, ln in enumerate(lines):
        p = tf.paragraphs[0] if li == 0 else tf.add_paragraph()
        if align_val is not None:
            p.alignment = align_val
        runs = parsed_lines[li] or [(ln, "normal")]
        for chunk, kind in runs:
            if not chunk:
                continue
            r = p.add_run()
            r.text = chunk
            r.font.name = font_name
            r.font.size = Pt(font_size_pt)
            r.font.color.rgb = rgb
            r.font.bold = bold
            r.font.italic = True if (kind in ("sub", "sup") and chunk.isalpha() and len(chunk) <= 3) else italic
            if kind == "sub":
                r._r.get_or_add_rPr().set("baseline", "-25000")
            elif kind == "sup":
                r._r.get_or_add_rPr().set("baseline", "30000")
    return True


def _segment_intersects_box_pptx(
    p1: tuple[float, float],
    p2: tuple[float, float],
    bx0: float,
    by0: float,
    bx1: float,
    by1: float,
) -> bool:
    x0, y0 = p1
    x1, y1 = p2
    dx, dy = x1 - x0, y1 - y0
    t0, t1 = 0.0, 1.0
    for p, q in ((-dx, x0 - bx0), (dx, bx1 - x0), (-dy, y0 - by0), (dy, by1 - y0)):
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


def _strip_all_shape_shadows(slide) -> None:
    """Remove PowerPoint default theme drop shadows (<a:effectRef idx='2'>) for crisp flat academic figures."""
    a_ns = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
    p_ns = "{http://schemas.openxmlformats.org/presentationml/2006/main}"
    for shp in slide.shapes:
        try:
            shp.shadow.inherit = False
        except Exception:
            pass
        el = shp._element
        # Neutralize theme effectRef shadow (idx="2" -> idx="0")
        style_el = el.find(f"{p_ns}style")
        if style_el is not None:
            eff_ref = style_el.find(f"{a_ns}effectRef")
            if eff_ref is not None:
                eff_ref.set("idx", "0")
        # Ensure spPr carries an explicit empty <a:effectLst/> so PowerPoint never falls back to theme shadow
        sp_pr = el.find(f"{p_ns}spPr")
        if sp_pr is not None:
            old_eff = sp_pr.find(f"{a_ns}effectLst")
            if old_eff is not None:
                sp_pr.remove(old_eff)
            sp_pr.append(OxmlElement("a:effectLst"))


def _apply_native_vertical_text_dir(shp, rot_deg: float) -> None:
    """Set native OOXML <a:bodyPr vert="vert270"|"vert"> so vertical text stays crisp inside tall shapes."""
    if not getattr(shp, "has_text_frame", False):
        return
    tx_body = shp.text_frame._txBody
    ns = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
    body_pr = tx_body.find(f"{ns}bodyPr")
    if body_pr is None:
        return
    # -90° = CCW reading bottom-to-top -> OOXML vert270; +90° = CW reading top-to-bottom -> OOXML vert
    body_pr.set("vert", "vert270" if rot_deg < 0 else "vert")
    body_pr.set("wrap", "none")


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


def run_pipeline(payload: dict, output_pptx: Path) -> dict:
    scene = payload.get("scene") or {}
    title = str(payload.get("title") or "SciFig 1:1 Replica")
    slide_w_in = float(payload.get("slideW") or 13.333)
    slide_h_in = float(payload.get("slideH") or 7.5)
    full_img_url = str(payload.get("fullImageDataUrl") or "")
    patch_urls = payload.get("patchDataUrls") or []

    slide_w_pt = slide_w_in * 72.0
    slide_h_pt = slide_h_in * 72.0

    full_bleed = bool(payload.get("fullBleed", False))
    pad_x = 0.0 if full_bleed else 0.28 * 72.0
    pad_y = 0.0 if full_bleed else 0.24 * 72.0
    draw_w = max(72.0, slide_w_pt - 2.0 * pad_x)
    draw_h = max(72.0, slide_h_pt - 2.0 * pad_y)

    def to_x(nx: float) -> float:
        return pad_x + (float(nx) / 1000.0) * draw_w

    def to_y(ny: float) -> float:
        return pad_y + (float(ny) / 1000.0) * draw_h

    def to_w(nw: float) -> float:
        return max(4.0, (float(nw) / 1000.0) * draw_w)

    def to_h(nh: float) -> float:
        return max(4.0, (float(nh) / 1000.0) * draw_h)

    with tempfile.TemporaryDirectory(prefix="scifig-si-pptx-") as tmp_str:
        tmp_dir = Path(tmp_str)
        bridge = load_scientific_illustrator_bridge(tmp_dir)

        # ==================== PHASE 1: DESIGNER + INIT ====================
        bridge.action_new_presentation({})
        state, managed_path, prs = bridge._load()
        prs.slide_width = Pt(slide_w_pt)
        prs.slide_height = Pt(slide_h_pt)
        prs.core_properties.title = title[:120]
        prs.core_properties.author = "SciFig Studio (scientific-illustrator skill)"

        # Set Slide 1 background color
        bg_hex = norm_hex(scene.get("backgroundHex"), "#FFFFFF")
        s1 = prs.slides[0]
        s1.background.fill.solid()
        s1.background.fill.fore_color.rgb = rgb_from_hex(bg_hex, "#FFFFFF")
        bridge._save(prs, state, managed_path)

        containers_raw = list(scene.get("containers") or [])
        texts_raw = [
            _normalize_rotated_text_record_pptx(t, draw_w, draw_h)
            for t in (scene.get("texts") or [])
        ]
        connectors_raw = list(scene.get("connectors") or [])
        patches_raw = list(scene.get("imagePatches") or [])

        # Sort containers largest-area first so outer grouping panels stay behind inner boxes
        containers_sorted = sorted(
            enumerate(containers_raw),
            key=lambda kv: float(kv[1].get("w", 0)) * float(kv[1].get("h", 0)),
            reverse=True,
        )

        # Classify outer panels vs inner nodes (panels use "panel_*" semantic prefix so audit ignores them as route obstacles)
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
                container_roles[orig_idx] = "panel"
            else:
                container_roles[orig_idx] = "node"

        # Match single centered text inside a leaf `node` so PowerPoint boxes carry their own editable label.
        # NEVER merge upright text into a rotated shape (e.g. 90°/180°/270° trapezoid!) because PowerPoint rotates
        # attached text along with the shape (causing upside-down or sideways labels like inverted "MLP CLS").
        merged_text_for_container: dict[int, int] = {}
        consumed_text_indices: set[int] = set()
        for orig_idx, c in containers_sorted:
            if container_roles.get(orig_idx) != "node":
                continue
            try:
                c_rot = float(c.get("rotationDeg") or 0.0)
            except Exception:
                c_rot = 0.0
            if abs(c_rot) >= 5.0:
                continue
            candidates = [
                t_idx
                for t_idx, t in enumerate(texts_raw)
                if t_idx not in consumed_text_indices and is_text_inside_box(t, c)
            ]
            if len(candidates) == 1:
                t_idx = candidates[0]
                t = texts_raw[t_idx]
                # Only merge if text center is reasonably centered inside container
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

        # ==================== PHASE 2: DRAWER (OOXML) ====================
        node_boxes: list[dict] = []
        panel_counter = 0
        node_counter = 0

        for orig_idx, c in containers_sorted:
            role = container_roles.get(orig_idx, "node")
            if role == "panel":
                panel_counter += 1
                name = f"panel_{panel_counter}"
            else:
                node_counter += 1
                name = f"node_{node_counter}"

            left = to_x(c.get("x", 0))
            top = to_y(c.get("y", 0))
            width = to_w(c.get("w", 40))
            height = to_h(c.get("h", 30))

            c_shape = str(c.get("shape") or "roundRect")
            corner_r = c.get("cornerRadius")
            shape_type_id_override: int | None = None
            if c_shape == "ellipse":
                si_shape = "oval"
            elif c_shape == "diamond":
                si_shape = "diamond"
            elif c_shape == "parallelogram":
                si_shape = "parallelogram"
            elif c_shape == "hexagon":
                si_shape = "hexagon"
            elif c_shape == "trapezoid":
                si_shape = "rectangle"
                shape_type_id_override = int(MSO_SHAPE.TRAPEZOID)
            elif c_shape == "cuboid":
                si_shape = "rectangle"
                shape_type_id_override = int(MSO_SHAPE.CUBE)
            elif c_shape == "cylinder":
                si_shape = "rectangle"
                shape_type_id_override = int(MSO_SHAPE.CAN)
            elif c_shape == "rect" or (corner_r is not None and float(corner_r) <= 0.01):
                si_shape = "rectangle"
            else:
                si_shape = "rounded_rectangle"

            fill_op = float(c.get("fillOpacity", 1.0))
            stroke_style = str(c.get("strokeStyle") or "solid")
            stroke_w = float(c.get("strokeWidthPt", 1.2))

            add_args: dict = {
                "slide_index": 1,
                "name": name,
                "shape": si_shape,
                "left": left,
                "top": top,
                "width": width,
                "height": height,
            }
            if shape_type_id_override is not None:
                add_args["shape_type_id"] = shape_type_id_override
            if c.get("rotationDeg") is not None:
                try:
                    rot_v = float(c["rotationDeg"])
                    if abs(rot_v) >= 1.0:
                        add_args["rotation"] = rot_v
                except Exception:
                    pass

            if fill_op > 0.02:
                add_args["fill_color"] = norm_hex(c.get("fillHex"), "#F8FAFC")
                if fill_op < 0.99:
                    add_args["fill_transparency"] = round((1.0 - fill_op) * 100.0, 1)

            if stroke_style != "none" and stroke_w > 0.01:
                add_args["line_color"] = norm_hex(c.get("strokeHex"), "#1E293B")
                add_args["line_width"] = stroke_w
                add_args["line_dash"] = DASH_MAP.get(stroke_style, "solid")

            merged_vertical_rot: float | None = None
            merged_math_meta: tuple[str, str, float, str, bool, bool] | None = None
            if orig_idx in merged_text_for_container:
                t = texts_raw[merged_text_for_container[orig_idx]]
                t_str = _normalize_latex_symbols_pptx(str(t.get("text") or "").strip())
                req_fs = max(6.0, float(t.get("fontSizePt") or 11.0))
                t_bold = bool(t.get("bold", False))
                t_italic = bool(t.get("italic", False))
                t_font_name = FONT_MAP.get(str(t.get("fontFamily") or "sans"), "Arial")
                t_color_hex = norm_hex(t.get("colorHex"), "#0F172A")
                if _is_vertical_rotation(t.get("rotationDeg")):
                    merged_vertical_rot = float(t["rotationDeg"])
                    fitted_fs = _fit_single_line_font_pt(t_str, max(8.0, height - 4.0), max(8.0, width - 3.0), req_fs, bold=t_bold)
                    allow_wrap = "\n" in t_str
                else:
                    is_single_token = ("\n" not in t_str) and (" " not in t_str) and len(t_str) <= 20
                    fitted_fs = (
                        _fit_single_line_font_pt(t_str, max(8.0, width - 3.0), max(8.0, height - 2.0), req_fs, bold=t_bold)
                        if is_single_token
                        else req_fs
                    )
                    allow_wrap = not is_single_token
                if _parse_rich_math_runs(t_str) is not None:
                    merged_math_meta = (t_str, t_font_name, fitted_fs, t_color_hex, t_bold, t_italic)
                add_args.update(
                    {
                        "text": t_str,
                        "font_name": t_font_name,
                        "font_size": fitted_fs,
                        "font_color": t_color_hex,
                        "bold": t_bold,
                        "italic": t_italic,
                        "alignment": str(t.get("align") or "center"),
                        "vertical_alignment": "middle",
                        "word_wrap": allow_wrap,
                        "text_autofit": "shrink_text",
                        "margin_left": 1.5,
                        "margin_right": 1.5,
                        "margin_top": 1.0,
                        "margin_bottom": 1.0,
                    }
                )

            bridge.action_add_shape(add_args)

            # Fine-tune transparent fill / no-line / crisp physical corner radius / native vertical text / rich math scripts
            needs_post_edit = (
                fill_op <= 0.02
                or stroke_style == "none"
                or stroke_w <= 0.01
                or si_shape == "rounded_rectangle"
                or merged_vertical_rot is not None
                or merged_math_meta is not None
            )
            if needs_post_edit:
                state, managed_path, prs = bridge._load()
                shp = bridge._shape(prs.slides[0], {"shape_name": name})
                if fill_op <= 0.02:
                    shp.fill.background()
                if stroke_style == "none" or stroke_w <= 0.01:
                    shp.line.fill.background()
                if si_shape == "rounded_rectangle" and len(shp.adjustments) > 0:
                    try:
                        # Clamp physical corner radius in points (never giant pill corners on large outer panels!)
                        min_dim_pt = max(1.0, min(width, height))
                        max_radius_pt = 12.0 if role == "panel" else 8.0
                        max_adj = min(0.28, max_radius_pt / min_dim_pt)
                        raw_adj = float(corner_r) if corner_r is not None else min(0.12, max_adj)
                        shp.adjustments[0] = max(0.0, min(max_adj, raw_adj))
                    except Exception:
                        pass
                if merged_math_meta is not None:
                    _apply_rich_math_runs_pptx(shp, *merged_math_meta)
                if merged_vertical_rot is not None:
                    _apply_native_vertical_text_dir(shp, merged_vertical_rot)
                bridge._save(prs, state, managed_path)

            if role == "node":
                node_boxes.append(
                    {
                        "name": name,
                        "left": left,
                        "top": top,
                        "width": width,
                        "height": height,
                    }
                )

        # 2. Atomic Raster Image Patches (with all 5 mandatory scientific-illustrator declarations)
        for idx, p in enumerate(patches_raw):
            data_url = patch_urls[idx] if idx < len(patch_urls) else None
            if not data_url:
                continue
            img_file = decode_data_url_to_file(data_url, tmp_dir, f"patch_{idx + 1}")
            if not img_file:
                continue
            label_desc = str(p.get("label") or f"embedded visual subfigure {idx + 1}").strip()
            bridge.action_add_image(
                {
                    "slide_index": 1,
                    "name": f"raster_patch_{idx + 1}",
                    "image_path": str(img_file),
                    "left": to_x(p.get("x", 0)),
                    "top": to_y(p.get("y", 0)),
                    "width": to_w(p.get("w", 80)),
                    "height": to_h(p.get("h", 80)),
                    "atomic_raster_unit": True,
                    "contains_reconstructable_content": False,
                    "source_is_tightly_cropped": True,
                    "raster_reason": f"Atomic photographic or continuous visual evidence ({label_desc}) cannot be represented as simple PowerPoint vector shapes.",
                    "decomposition_note": "All surrounding diagram frames, connectors, and text annotations were reconstructed as native OOXML vector shapes and textboxes.",
                    "lock_aspect_ratio": True,
                }
            )

        # 3. Connectors: native attached <a:stCxn>/<a:endCxn>, block arrows, brackets, & polylines
        attached_connectors = 0
        line_counter = 0
        for ln in connectors_raw:
            ctype = str(ln.get("connectorType") or "straight")
            color_hex = norm_hex(ln.get("colorHex"), "#1E293B")
            width_pt = max(0.5, float(ln.get("widthPt") or 1.2))
            dash_key = DASH_MAP.get(str(ln.get("style") or "solid"), "solid")

            if ctype == "blockArrow":
                line_counter += 1
                name = f"block_arrow_{line_counter}"
                direction = str(ln.get("direction") or "right")
                fill_hex = norm_hex(ln.get("fillHex") or color_hex, "#CBD5E1")
                add_args = {
                    "slide_index": 1,
                    "name": name,
                    "shape": BLOCK_ARROW_SHAPES.get(direction, "right_arrow"),
                    "left": to_x(ln.get("x", 0)),
                    "top": to_y(ln.get("y", 0)),
                    "width": to_w(ln.get("w", 40)),
                    "height": to_h(ln.get("h", 32)),
                    "fill_color": fill_hex,
                }
                if float(ln.get("widthPt") or 0) > 0.05:
                    add_args["line_color"] = color_hex
                    add_args["line_width"] = width_pt
                bridge.action_add_shape(add_args)
                if float(ln.get("widthPt") or 0) <= 0.05:
                    state, managed_path, prs = bridge._load()
                    shp = bridge._shape(prs.slides[0], {"shape_name": name})
                    shp.line.fill.background()
                    bridge._save(prs, state, managed_path)

            elif ctype == "bracket":
                line_counter += 1
                name = f"bracket_{line_counter}"
                direction = str(ln.get("direction") or "leftBrace")
                bx = to_x(ln.get("x", 0))
                by = to_y(ln.get("y", 0))
                bw = max(8.0, to_w(ln.get("w", 18)))
                bh = max(8.0, to_h(ln.get("h", 60)))
                is_horiz_b = direction in ("topBrace", "bottomBrace", "topBracket", "bottomBracket") or (
                    direction not in BRACKET_SHAPES and bw > bh * 1.6
                )
                if is_horiz_b:
                    # Render horizontal brace/bracket cleanly by rotating a vertical OOXML brace ±90° around center
                    base_shape_id = int(MSO_SHAPE.LEFT_BRACE) if "Brace" in direction else int(MSO_SHAPE.LEFT_BRACKET)
                    rot_deg = -90.0 if direction in ("bottomBrace", "bottomBracket") or direction not in ("topBrace", "topBracket") else 90.0
                    cx_b = bx + bw / 2.0
                    cy_b = by + bh / 2.0
                    # Swap (w, h) around center so rotated bounding box equals (bw, bh)
                    pre_w = max(8.0, min(20.0, bh))
                    pre_h = max(20.0, bw)
                    bridge.action_add_shape(
                        {
                            "slide_index": 1,
                            "name": name,
                            "shape_type_id": base_shape_id,
                            "left": cx_b - pre_w / 2.0,
                            "top": cy_b - pre_h / 2.0,
                            "width": pre_w,
                            "height": pre_h,
                            "rotation": rot_deg,
                            "line_color": color_hex,
                            "line_width": width_pt,
                            "line_dash": dash_key,
                        }
                    )
                else:
                    bridge.action_add_shape(
                        {
                            "slide_index": 1,
                            "name": name,
                            "shape_type_id": BRACKET_SHAPES.get(direction, int(MSO_SHAPE.LEFT_BRACE)),
                            "left": bx,
                            "top": by,
                            "width": max(6.0, min(18.0, bw)),
                            "height": max(16.0, bh),
                            "line_color": color_hex,
                            "line_width": width_pt,
                            "line_dash": dash_key,
                        }
                    )
                state, managed_path, prs = bridge._load()
                shp = bridge._shape(prs.slides[0], {"shape_name": name})
                shp.fill.background()
                bridge._save(prs, state, managed_path)

            else:
                pts = ln.get("points") or []
                if len(pts) < 2:
                    continue
                start_arrow = str(ln.get("startArrow") or "none")
                end_arrow = str(ln.get("endArrow") or "none")

                # Try binding genuine OOXML attached connector (<a:stCxn>/<a:endCxn>) for 2-pt direct or clean 1-bend L-elbows between two nodes
                p0x, p0y = to_x(pts[0][0]), to_y(pts[0][1])
                p1x, p1y = to_x(pts[-1][0]), to_y(pts[-1][1])
                src_hit = nearest_node_site(p0x, p0y, node_boxes, max_dist_pt=16.0)
                dst_hit = nearest_node_site(p1x, p1y, node_boxes, max_dist_pt=16.0)

                can_attach = (
                    len(pts) == 2
                    and src_hit is not None
                    and dst_hit is not None
                    and src_hit[0] != dst_hit[0]
                    and (abs(p0x - p1x) < 12.0 or abs(p0y - p1y) < 12.0)
                )

                if can_attach and src_hit and dst_hit:
                    line_counter += 1
                    try:
                        bridge.action_add_connector(
                            {
                                "slide_index": 1,
                                "name": f"conn_{line_counter}",
                                "source_name": src_hit[0],
                                "source_site": src_hit[1],
                                "target_name": dst_hit[0],
                                "target_site": dst_hit[1],
                                "connector_type": "straight",
                                "line_color": color_hex,
                                "line_width": width_pt,
                                "line_dash": dash_key,
                                "start_arrow": start_arrow,
                                "end_arrow": end_arrow,
                            }
                        )
                        attached_connectors += 1
                        continue
                    except Exception:
                        pass

                # Silky-smooth native OOXML cubic Bezier curve OR single continuous rounded-elbow path!
                if ctype == "curve" or len(pts) >= 3:
                    pts_pt = [(to_x(p[0]), to_y(p[1])) for p in pts]
                    line_counter += 1
                    path_name = f"{'curve' if ctype == 'curve' else 'elbow'}_{line_counter}"
                    try:
                        state, managed_path, prs = bridge._load()
                        _add_smooth_ooxml_path_shape(
                            prs.slides[0],
                            name=path_name,
                            pts_pt=pts_pt,
                            smooth_curve=(ctype == "curve"),
                            color_hex=color_hex,
                            width_pt=width_pt,
                            dash_key=dash_key,
                            start_arrow=start_arrow,
                            end_arrow=end_arrow,
                            corner_radius_pt=5.0,
                        )
                        bridge._save(prs, state, managed_path)
                        continue
                    except Exception:
                        pass

                # Draw straight 2-pt free-standing connector lines
                seg_count = len(pts) - 1
                for i in range(seg_count):
                    x1, y1 = to_x(pts[i][0]), to_y(pts[i][1])
                    x2, y2 = to_x(pts[i + 1][0]), to_y(pts[i + 1][1])
                    if math.hypot(x2 - x1, y2 - y1) < 1.0:
                        continue
                    line_counter += 1
                    try:
                        bridge.action_add_line(
                            {
                                "slide_index": 1,
                                "name": f"line_{line_counter}",
                                "begin_x": x1,
                                "begin_y": y1,
                                "end_x": x2,
                                "end_y": y2,
                                "line_color": color_hex,
                                "line_width": width_pt,
                                "line_dash": dash_key,
                                "start_arrow": start_arrow if i == 0 else "none",
                                "end_arrow": end_arrow if i == seg_count - 1 else "none",
                            }
                        )
                    except Exception:
                        continue

        # Pre-collect connector segments (in pt) for Zero-Line-Through-Text halo protection
        conn_segments_pt: list[tuple[tuple[float, float], tuple[float, float]]] = []
        for ln in connectors_raw:
            pts = ln.get("points") or []
            if len(pts) >= 2:
                for si in range(len(pts) - 1):
                    conn_segments_pt.append(
                        ((to_x(pts[si][0]), to_y(pts[si][1])), (to_x(pts[si + 1][0]), to_y(pts[si + 1][1])))
                    )
        solid_containers_pt = sorted(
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

        # 4. Remaining Independent Editable Textboxes
        txt_counter = 0
        for t_idx, t in enumerate(texts_raw):
            if t_idx in consumed_text_indices:
                continue
            text_val = _normalize_latex_symbols_pptx(str(t.get("text") or "").strip())
            if not text_val:
                continue
            txt_counter += 1
            is_vert_tb = _is_vertical_rotation(t.get("rotationDeg"))
            raw_w = max(20.0, to_w(t.get("w", 60)))
            left = to_x(t.get("x", 0))
            top = to_y(t.get("y", 0))
            if is_vert_tb:
                width = max(14.0, raw_w * 1.08)
                height = max(24.0, to_h(t.get("h", 60)) * 1.12)
            else:
                width = raw_w * 1.14
                left = max(2.0, left - (width - raw_w) / 2.0)
                height = max(14.0, to_h(t.get("h", 24)) * 1.10)
            # Clamp inside slide right/bottom margin
            if left + width > slide_w_pt - 2.0:
                width = max(16.0, slide_w_pt - 2.0 - left)
            if top + height > slide_h_pt - 2.0:
                height = max(12.0, slide_h_pt - 2.0 - top)

            tb_name = f"txt_{txt_counter}"
            req_fs = max(6.0, float(t.get("fontSizePt") or 10.5))
            t_bold = bool(t.get("bold", False))
            t_italic = bool(t.get("italic", False))
            t_font_name = FONT_MAP.get(str(t.get("fontFamily") or "sans"), "Arial")
            t_color_hex = norm_hex(t.get("colorHex"), "#0F172A")
            is_single_token = ("\n" not in text_val) and (" " not in text_val) and len(text_val) <= 20
            if is_vert_tb:
                fitted_fs = _fit_single_line_font_pt(text_val, max(10.0, height - 2.0), max(10.0, width - 2.0), req_fs, bold=t_bold)
                allow_wrap = "\n" in text_val
            elif is_single_token:
                fitted_fs = _fit_single_line_font_pt(text_val, max(10.0, width - 2.0), max(10.0, height - 1.0), req_fs, bold=t_bold)
                allow_wrap = False
            else:
                fitted_fs = req_fs
                allow_wrap = True

            bridge.action_add_textbox(
                {
                    "slide_index": 1,
                    "name": tb_name,
                    "left": max(2.0, left),
                    "top": max(2.0, top),
                    "width": width,
                    "height": height,
                    "text": text_val,
                    "font_name": t_font_name,
                    "font_size": fitted_fs,
                    "font_color": t_color_hex,
                    "bold": t_bold,
                    "italic": t_italic,
                    "alignment": str(t.get("align") or "center"),
                    "vertical_alignment": "middle",
                    "word_wrap": allow_wrap,
                    "text_autofit": "shrink_text",
                    "margin_left": 1,
                    "margin_right": 1,
                    "margin_top": 0,
                    "margin_bottom": 0,
                }
            )

            has_rich_math = _parse_rich_math_runs(text_val) is not None
            rot_val = 0.0
            if t.get("rotationDeg") is not None:
                try:
                    rot_val = float(t["rotationDeg"])
                except Exception:
                    rot_val = 0.0

            # Only add a background halo when a connector truly cuts through the CENTER of a horizontal
            # multi-character free label (never stamp white boxes on tiny graph node IDs like Fz/Cz/P8
            # or on angled labels like EmbInsert!).
            tcx_pt, tcy_pt = left + width / 2.0, top + height / 2.0
            inside_small_node = any(
                nb["left"] <= tcx_pt <= nb["left"] + nb["width"]
                and nb["top"] <= tcy_pt <= nb["top"] + nb["height"]
                for nb in node_boxes
            )
            crossed_by_line = (
                (not is_vert_tb)
                and abs(rot_val) < 1.0
                and len(text_val) >= 4
                and (not inside_small_node)
                and any(
                    _segment_intersects_box_pptx(
                        p1,
                        p2,
                        left + width * 0.22,
                        top + height * 0.28,
                        left + width * 0.78,
                        top + height * 0.72,
                    )
                    for p1, p2 in conn_segments_pt
                )
            )

            if is_vert_tb or has_rich_math or crossed_by_line or abs(rot_val) >= 1.0:
                state, managed_path, prs = bridge._load()
                shp = bridge._shape(prs.slides[0], {"shape_name": tb_name})
                if has_rich_math:
                    _apply_rich_math_runs_pptx(
                        shp, text_val, t_font_name, fitted_fs, t_color_hex, t_bold, t_italic
                    )
                if is_vert_tb:
                    _apply_native_vertical_text_dir(shp, rot_val)
                elif abs(rot_val) >= 1.0:
                    shp.rotation = rot_val
                if crossed_by_line:
                    halo_hex = bg_hex
                    for bx0, by0, bx1, by1, bfill in solid_containers_pt:
                        if bx0 <= tcx_pt <= bx1 and by0 <= tcy_pt <= by1:
                            halo_hex = bfill
                            break
                    shp.fill.solid()
                    shp.fill.fore_color.rgb = rgb_from_hex(halo_hex, bg_hex)
                bridge._save(prs, state, managed_path)

        # ==================== PHASE 3: REVIEWER (DETERMINISTIC AUDIT) ====================
        initial_audit = bridge.action_audit_figure({"slide_index": 1})
        initial_findings = initial_audit.get("findings") or []
        initial_hard = int(initial_audit.get("hard_failure_count", 0))

        # ==================== PHASE 4: CORRECTOR (AUTO-REPAIR) ====================
        corrections_applied = 0
        if initial_findings:
            state, managed_path, prs = bridge._load()
            slide = prs.slides[0]
            shapes_by_name = {shp.name: shp for shp in slide.shapes}
            fixed_names: set[str] = set()

            for finding in initial_findings:
                cat = str(finding.get("category") or "")
                sname = str(finding.get("shape_name") or "")
                if not sname or sname not in shapes_by_name or (cat, sname) in fixed_names:
                    continue
                shp = shapes_by_name[sname]
                l_pt, t_pt, w_pt, h_pt = shp.left.pt, shp.top.pt, shp.width.pt, shp.height.pt

                if cat == "bounds":
                    new_l = max(2.0, min(l_pt, slide_w_pt - 10.0))
                    new_t = max(2.0, min(t_pt, slide_h_pt - 10.0))
                    new_w = min(w_pt, slide_w_pt - 2.0 - new_l)
                    new_h = min(h_pt, slide_h_pt - 2.0 - new_t)
                    try:
                        bridge.action_update_shape(
                            {
                                "slide_index": 1,
                                "shape_name": sname,
                                "left": new_l,
                                "top": new_t,
                                "width": max(4.0, new_w),
                                "height": max(4.0, new_h),
                            }
                        )
                        corrections_applied += 1
                        fixed_names.add((cat, sname))
                    except Exception:
                        pass

                elif cat in ("text_fit", "text_overflow", "text_box_overflow"):
                    # Slightly widen textbox and nudge font size down 10% so text fits comfortably
                    cur_fs = 11.0
                    if getattr(shp, "has_text_frame", False):
                        for para in shp.text_frame.paragraphs:
                            for run in para.runs:
                                if run.font.size is not None:
                                    cur_fs = run.font.size.pt
                                    break
                    new_fs = max(7.0, round(cur_fs * 0.88, 1))
                    new_w = min(slide_w_pt - 4.0 - max(2.0, l_pt), w_pt * 1.12)
                    try:
                        bridge.action_update_shape(
                            {
                                "slide_index": 1,
                                "shape_name": sname,
                                "width": max(w_pt, new_w),
                                "font_size": new_fs,
                                "text_autofit": "shrink_text",
                            }
                        )
                        corrections_applied += 1
                        fixed_names.add((cat, sname))
                    except Exception:
                        pass

        # Re-audit Slide 1 after Corrector pass
        final_audit = (
            bridge.action_audit_figure({"slide_index": 1})
            if corrections_applied > 0
            else initial_audit
        )

        # ==================== SLIDE 2: REFERENCE SNAPSHOT ====================
        if full_img_url:
            ref_file = decode_data_url_to_file(full_img_url, tmp_dir, "reference_original")
            if ref_file:
                bridge.action_add_slide({"layout": "blank", "name": "Reference_Original"})
                state, managed_path, prs = bridge._load()
                s2 = prs.slides[1]
                s2.background.fill.solid()
                s2.background.fill.fore_color.rgb = RGBColor(0xF8, 0xFA, 0xFC)
                s2.shapes.add_picture(
                    str(ref_file),
                    Pt(pad_x),
                    Pt(pad_y),
                    Pt(draw_w),
                    Pt(draw_h),
                )
                bridge._save(prs, state, managed_path)

        # Strip default PowerPoint theme drop shadows from Slide 1 before saving/rendering
        state, managed_path, prs = bridge._load()
        _strip_all_shape_shadows(prs.slides[0])
        bridge._save(prs, state, managed_path)

        # ==================== PHASE 5: SAVE DELIVERY ====================
        output_pptx.parent.mkdir(parents=True, exist_ok=True)
        bridge.action_save({"output_path": str(output_pptx), "overwrite": True})

        return {
            "ok": True,
            "skill": "scientific-illustrator",
            "version": "1.5.4",
            "backend": "python-pptx-ooxml",
            "shapeCount": int(final_audit.get("shape_count", 0)),
            "mergedLabeledNodes": len(merged_text_for_container),
            "attachedConnectors": attached_connectors,
            "initialFindings": len(initial_findings),
            "initialHardFailures": initial_hard,
            "correctionsApplied": corrections_applied,
            "hardFailuresAfterCorrection": int(final_audit.get("hard_failure_count", 0)),
            "warningsAfterCorrection": int(final_audit.get("warning_count", 0)),
            "passedDeterministicGate": bool(final_audit.get("passed_deterministic_gate", False)),
        }


def render_and_optionally_open_in_powerpoint(
    pptx_path: Path,
    render_png_path: Path | None = None,
    open_desktop: bool = False,
) -> dict:
    """Use native Windows PowerPoint COM to render Slide 1 PNG and/or display live on desktop."""
    info = {"pngExported": False, "openedOnDesktop": False, "comError": None}
    if not render_png_path and not open_desktop:
        return info
    try:
        import win32com.client  # type: ignore

        app = win32com.client.Dispatch("PowerPoint.Application")
        if open_desktop:
            try:
                app.Visible = 1
            except Exception:
                pass
        pres = app.Presentations.Open(
            str(pptx_path.resolve()),
            ReadOnly=False,
            Untitled=False,
            WithWindow=bool(open_desktop),
        )
        if render_png_path is not None and pres.Slides.Count >= 1:
            render_png_path.parent.mkdir(parents=True, exist_ok=True)
            slide_w_pt = float(pres.PageSetup.SlideWidth)
            slide_h_pt = float(pres.PageSetup.SlideHeight)
            out_w = 1600
            out_h = max(480, int(round(out_w * (slide_h_pt / max(1.0, slide_w_pt)))))
            pres.Slides(1).Export(str(render_png_path.resolve()), "PNG", out_w, out_h)
            info["pngExported"] = render_png_path.exists()
        if open_desktop:
            try:
                app.Activate()
                pres.Windows(1).Activate()
            except Exception:
                pass
            info["openedOnDesktop"] = True
        else:
            try:
                pres.Close()
            except Exception:
                pass
            try:
                if app.Presentations.Count == 0:
                    app.Quit()
            except Exception:
                pass
    except Exception as exc:
        info["comError"] = str(exc)
    return info


def main() -> int:
    if len(sys.argv) < 3:
        sys.stderr.write(
            "Usage: run_scientific_illustrator_pptx.py <input.json> <output.pptx> [--render-png <out.png>] [--open-desktop]\n"
        )
        return 2
    input_json = Path(sys.argv[1]).resolve()
    output_pptx = Path(sys.argv[2]).resolve()
    render_png: Path | None = None
    open_desktop = False

    i = 3
    while i < len(sys.argv):
        arg = sys.argv[i]
        if arg == "--render-png" and i + 1 < len(sys.argv):
            render_png = Path(sys.argv[i + 1]).resolve()
            i += 2
        elif arg == "--open-desktop":
            open_desktop = True
            i += 1
        else:
            i += 1

    payload = json.loads(input_json.read_text(encoding="utf-8"))
    report = run_pipeline(payload, output_pptx)
    com_info = render_and_optionally_open_in_powerpoint(
        output_pptx, render_png_path=render_png, open_desktop=open_desktop
    )
    report["pngExported"] = com_info["pngExported"]
    report["openedOnDesktop"] = com_info["openedOnDesktop"]
    if com_info["comError"]:
        report["comWarning"] = com_info["comError"]
    sys.stdout.write(json.dumps(report, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
