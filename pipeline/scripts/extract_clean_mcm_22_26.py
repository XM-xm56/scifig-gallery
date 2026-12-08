from __future__ import annotations

import concurrent.futures
import json
import math
import re
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT_DIR = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT_DIR / "pipeline"))

try:
    import pymupdf as fitz
except ImportError:
    import fitz  # type: ignore[no-redef]

WORK_DIR = ROOT_DIR / "pipeline" / ".cache" / "mcm_oprize_22_26"
CROP_DIR = WORK_DIR / "clean_candidates"
SHEET_DIR = WORK_DIR / "sheets"

POS_CAP_RE = re.compile(
    r"(our\s+work|flow\s*chart|workflow|framework|overview|roadmap|architecture|overall\s+structure|model\s+structure|research\s+framework|technical\s+route|thinking\s+process|mind\s*map|process\s+of\s+our|modeling\s+process|system\s+diagram|study\s+framework|organization\s+of)",
    re.IGNORECASE,
)
NEG_CAP_RE = re.compile(
    r"(scatter|histogram|heatmap|correlation\s+matrix|confusion\s+matrix|sensitivity\s+analysis\s+of|time\s+series\s+of|curve\s+of|fitting\s+result|distribution\s+map|geographical|topographic|residual|roc\s+curve|elbow\s+method|scree\s+plot|map\s+and\s+scenery|sea\s+lamprey)",
    re.IGNORECASE,
)
CAPTION_LINE_RE = re.compile(
    r"^\s*(fig(?:ure|\.)?\s*\d+[a-z]?|图\s*\d+(?:[\.\-]\d+)?)\s*[:：\.．\-\s]\s*(.+)$",
    re.IGNORECASE,
)


def extract_paper_title(doc: fitz.Document, fallback: str) -> str:
    if len(doc) == 0:
        return fallback
    blocks = doc[0].get_text("dict").get("blocks", [])
    best_txt = ""
    best_sz = 0.0
    for b in blocks:
        for line in b.get("lines", []):
            txt = "".join(sp.get("text", "") for sp in line.get("spans", [])).strip()
            if len(txt) < 6:
                continue
            low = txt.lower()
            if (
                any(
                    k in low
                    for k in (
                        "summary",
                        "team control",
                        "problem chosen",
                        "mcm/icm",
                        "2022",
                        "2023",
                        "2024",
                        "2025",
                        "2026",
                    )
                )
                and len(txt) < 28
            ):
                continue
            sz = max((float(sp.get("size", 0)) for sp in line.get("spans", [])), default=0.0)
            if sz > best_sz + 0.6:
                best_sz = sz
                best_txt = txt
            elif abs(sz - best_sz) <= 0.6 and best_sz >= 11.5:
                best_txt = f"{best_txt} {txt}".strip()
    clean = " ".join(best_txt.split())
    return clean if len(clean) >= 8 else fallback


def compute_dewatermark_model(doc: fitz.Document, is_scanned: bool, dpi: int = 210) -> tuple[np.ndarray, np.ndarray] | None:
    """
    Computes exact stationary watermark alpha_map & color Cw across pages 2..18 of a PDF
    using 85th-percentile background estimation + dark-ink under-watermark calibration.
    Works identically on both scanned raster PDFs and native vector/XObject-watermarked PDFs!
    """
    n_pages = len(doc)
    if n_pages < 6:
        return None

    sample_indices = list(range(1, min(19, n_pages)))
    stack: list[np.ndarray] = []
    target_shape = None

    for pi in sample_indices:
        pg = doc[pi]
        if is_scanned:
            imgs = pg.get_images(full=True)
            if not imgs:
                continue
            px = fitz.Pixmap(doc, imgs[0][0])
            if px.n - px.alpha > 3:
                px = fitz.Pixmap(fitz.csRGB, px)
            arr = np.frombuffer(px.samples, dtype=np.uint8).reshape(px.height, px.width, px.n)[:, :, :3]
        else:
            px = pg.get_pixmap(dpi=dpi, alpha=False)
            arr = np.frombuffer(px.samples, dtype=np.uint8).reshape(px.height, px.width, 3)

        if target_shape is None:
            target_shape = arr.shape
            stack.append(arr)
        elif arr.shape == target_shape:
            stack.append(arr)

    if len(stack) < 6:
        return None

    S = np.stack(stack, axis=0)
    M = np.percentile(S, 85, axis=0).astype(np.float32)
    H, W, _ = M.shape
    # Do not treat top header rule or bottom page-number footer as watermark
    M[: int(H * 0.068), :, :] = 255.0
    M[int(H * 0.945) :, :, :] = 255.0

    wm_mask = (255.0 - M).max(axis=2) > 4.5
    if int(wm_mask.sum()) < 300:
        return None

    S_min = S.min(axis=0).astype(np.float32)
    ink_under_wm = wm_mask & (S_min.min(axis=2) < 85.0)
    diff_M = np.maximum(0.0, 255.0 - M)

    if int(ink_under_wm.sum()) >= 40:
        one_minus_a = np.clip(
            (M[ink_under_wm].mean(axis=1) - S_min[ink_under_wm].mean(axis=1)) / 255.0,
            0.25,
            0.985,
        )
        a_est = float(np.median(1.0 - one_minus_a))
        peak_diff = np.percentile(diff_M[wm_mask], 92, axis=0)
        Cw = np.clip(255.0 - peak_diff / max(0.05, a_est), 0.0, 255.0)
        denom = np.maximum(1.0, 255.0 - Cw)
        alpha_map = np.clip((diff_M / denom).max(axis=2, keepdims=True), 0.0, 0.78)
        alpha_map[~wm_mask] = 0.0
        return alpha_map, Cw

    # Fallback multiplicative inverse model: I_rec = I_obs * (255 / M)
    # Represented as Cw = 0, alpha_map = 1 - M/255
    alpha_map = np.clip(diff_M / 255.0, 0.0, 0.75)
    alpha_map[~wm_mask] = 0.0
    return alpha_map, np.zeros(3, dtype=np.float32)


def render_clean_page(
    doc: fitz.Document,
    pg_idx: int,
    is_scanned: bool,
    wm_model: tuple[np.ndarray, np.ndarray] | None,
    dpi: int = 210,
) -> Image.Image:
    pg = doc[pg_idx]
    if is_scanned:
        imgs = pg.get_images(full=True)
        px = fitz.Pixmap(doc, imgs[0][0])
        if px.n - px.alpha > 3:
            px = fitz.Pixmap(fitz.csRGB, px)
        arr = np.frombuffer(px.samples, dtype=np.uint8).reshape(px.height, px.width, px.n)[:, :, :3].copy()
    else:
        px = pg.get_pixmap(dpi=dpi, alpha=False)
        arr = np.frombuffer(px.samples, dtype=np.uint8).reshape(px.height, px.width, 3).copy()

    if wm_model is not None:
        alpha_map, Cw = wm_model
        if alpha_map.shape[:2] == arr.shape[:2]:
            obs = arr.astype(np.float32)
            rec = np.clip((obs - alpha_map * Cw) / np.maximum(0.22, 1.0 - alpha_map), 0, 255).astype(np.uint8)
            return Image.fromarray(rec)
    return Image.fromarray(arr)


def find_flowchart_bands_on_clean_page(clean_pil: Image.Image) -> list[tuple[int, int, int, int]]:
    """
    Finds clean rectangular diagram bands inside a de-watermarked full page image
    (strictly inside [7%..93.5%] vertical body so headers/footers never appear).
    """
    W, H = clean_pil.size
    arr = np.asarray(clean_pil, dtype=np.int16)
    y_top = int(H * 0.068)
    y_bot = int(H * 0.935)
    sub = arr[y_top:y_bot, int(W * 0.05) : int(W * 0.95), :]
    mx = sub.max(axis=2)
    mn = sub.min(axis=2)
    chroma = mx - mn

    row_col = (chroma >= 18).mean(axis=1)
    row_ink = (mn < 236).mean(axis=1)
    smooth_col = np.convolve((row_col >= 0.02).astype(float), np.ones(29) / 29.0, mode="same")
    active = (row_col >= 0.024) | ((row_ink >= 0.028) & (smooth_col > 0.22))

    spans: list[tuple[int, int]] = []
    in_s = False
    s0 = 0
    for i, v in enumerate(active):
        if v and not in_s:
            s0 = i
            in_s = True
        elif not v and in_s:
            if i - s0 >= int(H * 0.13):
                spans.append((s0, i))
            in_s = False
    if in_s and len(active) - s0 >= int(H * 0.13):
        spans.append((s0, len(active)))

    merged: list[tuple[int, int]] = []
    for a, b in spans:
        if merged and a - merged[-1][1] < int(H * 0.025):
            merged[-1] = (merged[-1][0], b)
        else:
            merged.append((a, b))

    boxes: list[tuple[int, int, int, int]] = []
    for a, b in merged:
        span_h = b - a
        if span_h < int(H * 0.15) or span_h > int(H * 0.78):
            continue
        band = sub[a:b, :, :]
        cm = float(((band.max(axis=2) - band.min(axis=2)) >= 20).mean())
        if cm < 0.04:
            continue
        ya = a + y_top
        yb = b + y_top
        band_full = arr[ya:yb, :, :]
        # Trim any figure caption line at the very bottom if separated by white rows
        col_nonwhite = (band_full.min(axis=2) < 242).mean(axis=0)
        xs = np.where(col_nonwhite > 0.012)[0]
        if len(xs) < 10:
            continue
        xa = max(int(W * 0.04), int(xs[0]) - 12)
        xb = min(int(W * 0.96), int(xs[-1]) + 12)
        if (xb - xa) >= int(W * 0.46):
            boxes.append((xa, max(y_top, ya - 10), xb, min(y_bot, yb + 10)))
    return boxes


def score_flowchart_image(img_path: Path, caption: str, page_num: int) -> dict:
    with Image.open(img_path) as im:
        rgb = im.convert("RGB")
        w, h = rgb.size
        if w < 520 or h < 210:
            return {"keep": False, "score": -999}
        aspect = w / max(1.0, float(h))
        if aspect < 0.85 or aspect > 4.5:
            return {"keep": False, "score": -999}

        sw = min(600, w)
        sh = max(60, int(round(h * (sw / w))))
        arr = np.asarray(rgb.resize((sw, sh), Image.Resampling.BILINEAR), dtype=np.int16)

    dx = np.abs(arr[:, 2:, :] - arr[:, :-2, :]).max(axis=2)
    dy = np.abs(arr[2:, :, :] - arr[:-2, :, :]).max(axis=2)
    flat_mask = (dx[:-2, :] <= 3) & (dy[:, :-2] <= 3)
    flat_ratio = float(flat_mask.mean())

    r, g, b = arr[:, :, 0], arr[:, :, 1], arr[:, :, 2]
    mx = np.maximum(np.maximum(r, g), b)
    mn = np.minimum(np.minimum(r, g), b)
    chroma = mx - mn
    white_ratio = float(((mn >= 236) & (chroma <= 14)).mean())
    colored_ratio = float((chroma >= 18).mean())
    pastel_card_ratio = float(((mn >= 140) & (mx <= 252) & (chroma >= 14)).mean())
    dark_photo_ratio = float((mx < 85).mean())

    # Reject photographs, satellite maps, 3D surfaces, dark images, or pure B&W diagrams
    if flat_ratio < 0.44 or white_ratio < 0.14 or dark_photo_ratio > 0.22:
        return {"keep": False, "score": -500}
    if colored_ratio < 0.045:
        return {"keep": False, "score": -400}

    col_pts = arr[chroma >= 22]
    hue_bins = 0
    if len(col_pts) >= 50:
        cr = col_pts[:, 0].astype(np.float32)
        cg = col_pts[:, 1].astype(np.float32)
        cb = col_pts[:, 2].astype(np.float32)
        ang = np.arctan2(np.sqrt(3) * (cg - cb), 2 * cr - cg - cb)
        bins = np.floor(((ang + math.pi) / (2 * math.pi)) * 12).astype(int) % 12
        counts = np.bincount(bins, minlength=12)
        hue_bins = int((counts >= max(15, len(col_pts) * 0.04)).sum())

    # Require at least 2 distinct hues for high-aesthetic multi-color flowcharts (or very high pastel card coverage)
    if hue_bins < 2 and pastel_card_ratio < 0.12:
        return {"keep": False, "score": -300}

    score = 0.0
    score += flat_ratio * 38.0
    score += min(0.50, pastel_card_ratio) * 78.0
    score += min(0.42, colored_ratio) * 42.0
    score += min(6, hue_bins) * 7.5

    if POS_CAP_RE.search(caption):
        score += 58.0
    if NEG_CAP_RE.search(caption) and not POS_CAP_RE.search(caption):
        score -= 80.0
    if page_num in (2, 3, 4):
        score += 20.0
    elif page_num == 5:
        score += 10.0

    return {
        "keep": score >= 62.0,
        "score": round(score, 2),
        "w": w,
        "h": h,
        "flat_ratio": round(flat_ratio, 3),
        "white_ratio": round(white_ratio, 3),
        "colored_ratio": round(colored_ratio, 3),
        "pastel_ratio": round(pastel_card_ratio, 3),
        "hue_bins": hue_bins,
    }


def extract_one_paper(spec: dict) -> list[dict]:
    pdf_path = Path(spec["local_pdf"])
    if not pdf_path.is_file():
        return []

    year = spec["year"]
    prob = spec["prob"]
    team = spec["team"]
    kept: list[dict] = []

    try:
        doc = fitz.open(str(pdf_path))
        if len(doc) < 4:
            doc.close()
            return []

        p1_txt = doc[0].get_text("text")
        title = extract_paper_title(
            doc, f"{year} MCM/ICM Problem {prob} Outstanding Winner (#{team})"
        )
        p2_txt = doc[1].get_text("text").strip() if len(doc) > 1 else ""
        is_scanned = len(p2_txt) < 40 and (len(doc) <= 2 or len(doc[2].get_text("text").strip()) < 40)

        # Compute exact multi-page stationary watermark removal model
        wm_model = compute_dewatermark_model(doc, is_scanned=is_scanned, dpi=220)

        team_dir = CROP_DIR / f"{year}_{prob}_{team}"
        team_dir.mkdir(parents=True, exist_ok=True)

        # Inspect pages 2..6 (indices 1..5) where "Our Work" & Overall Framework flowcharts live
        for pg_idx in range(1, min(6, len(doc))):
            pg = doc[pg_idx]
            clean_pg_img = render_clean_page(doc, pg_idx, is_scanned=is_scanned, wm_model=wm_model, dpi=220)
            W_px, H_px = clean_pg_img.size

            # Extract page caption hints if text layer exists
            pg_captions: list[tuple[float, float, str, str]] = []
            pg_full_text = ""
            if not is_scanned:
                pg_full_text = " ".join(pg.get_text("text").split())
                sx = W_px / max(1.0, pg.rect.width)
                sy = H_px / max(1.0, pg.rect.height)
                for blk in pg.get_text("blocks"):
                    x0, y0, x1, y1, btxt, *_ = blk
                    clean_b = " ".join(str(btxt).split())
                    m = CAPTION_LINE_RE.match(clean_b)
                    if m:
                        pg_captions.append((y0 * sy, y1 * sy, m.group(1).strip(), clean_b))

            boxes = find_flowchart_bands_on_clean_page(clean_pg_img)
            for bi, (xa, ya, xb, yb) in enumerate(boxes):
                # Match nearest caption below or above this band
                matched_label = "Figure 1 (Our Work)"
                matched_cap = "Our Work Framework" if POS_CAP_RE.search(pg_full_text) else ""
                for cy0, cy1, clab, cfull in pg_captions:
                    if -40 <= (cy0 - yb) <= 130:
                        # Trim crop bottom right above caption text so caption text isn't baked into image!
                        if cy0 > ya + 150 and cy0 < yb:
                            yb = int(cy0) - 4
                        matched_label = clab
                        matched_cap = cfull
                        break
                    if -40 <= (ya - cy1) <= 90:
                        matched_label = clab
                        matched_cap = cfull
                        break

                if yb - ya < 180:
                    continue
                crop_img = clean_pg_img.crop((xa, ya, xb, yb))
                out_p = team_dir / f"p{pg_idx+1}_b{bi+1}.png"
                crop_img.save(out_p)

                cap_for_score = matched_cap or ("Our Work" if is_scanned and pg_idx in (1, 2, 3) else "")
                metrics = score_flowchart_image(out_p, cap_for_score, pg_idx + 1)
                if metrics["keep"]:
                    kept.append({
                        "cand_id": f"{year}_{prob}_{team}_p{pg_idx+1}_b{bi+1}",
                        "year": year,
                        "prob": prob,
                        "team": team,
                        "title": title,
                        "figure_label": matched_label,
                        "caption": matched_cap or f"Framework of Our Work ({year} MCM/ICM Problem {prob} O-Prize #{team})",
                        "page": pg_idx + 1,
                        "is_scanned": is_scanned,
                        "dewatermarked": wm_model is not None,
                        "crop_path": str(out_p),
                        "paper_url": spec["paper_url"],
                        "github_url": spec["github_url"],
                        "metrics": metrics,
                    })
                else:
                    out_p.unlink(missing_ok=True)

        doc.close()
    except Exception as e:
        print(f"[ERR] {year}-{prob} #{team}: {e}")

    kept.sort(key=lambda x: x["metrics"]["score"], reverse=True)
    for extra in kept[1:]:
        Path(extra["crop_path"]).unlink(missing_ok=True)
    return kept[:1]


def build_contact_sheets(candidates: list[dict], per_sheet: int = 16) -> list[str]:
    SHEET_DIR.mkdir(parents=True, exist_ok=True)
    for old in SHEET_DIR.glob("*.jpg"):
        old.unlink()

    cols = 4
    cell_w, cell_h = 460, 310
    header_h = 34
    sheets: list[str] = []

    try:
        font = ImageFont.truetype("C:/Windows/Fonts/arialbd.ttf", 16)
    except Exception:
        font = ImageFont.load_default()

    for s_idx in range(0, len(candidates), per_sheet):
        batch = candidates[s_idx : s_idx + per_sheet]
        rows = math.ceil(len(batch) / cols)
        canvas = Image.new("RGB", (cols * cell_w, rows * (cell_h + header_h)), (241, 245, 249))
        draw = ImageDraw.Draw(canvas)

        for i, item in enumerate(batch):
            r = i // cols
            c = i % cols
            x0 = c * cell_w
            y0 = r * (cell_h + header_h)

            draw.rectangle([x0 + 2, y0 + 2, x0 + cell_w - 3, y0 + header_h - 2], fill=(15, 23, 42))
            wm_tag = "DW" if item.get("dewatermarked") else "CL"
            label_txt = f"[{s_idx + i}] {item['year']}-{item['prob']} #{item['team']} ({wm_tag} s={item['metrics']['score']:.0f})"
            draw.text((x0 + 8, y0 + 8), label_txt, fill=(255, 255, 255), font=font)

            draw.rectangle(
                [x0 + 2, y0 + header_h, x0 + cell_w - 3, y0 + header_h + cell_h - 3],
                fill=(255, 255, 255),
                outline=(203, 213, 225),
            )
            with Image.open(item["crop_path"]) as im:
                rgb = im.convert("RGB")
                rgb.thumbnail((cell_w - 14, cell_h - 14), Image.Resampling.LANCZOS)
                px = x0 + (cell_w - rgb.width) // 2
                py = y0 + header_h + (cell_h - rgb.height) // 2
                canvas.paste(rgb, (px, py))

        sp = SHEET_DIR / f"sheet_{len(sheets) + 1}.jpg"
        canvas.save(sp, quality=88)
        sheets.append(str(sp))
    return sheets


def main() -> None:
    CROP_DIR.mkdir(parents=True, exist_ok=True)
    dl_manifest = json.loads((WORK_DIR / "downloaded_manifest.json").read_text(encoding="utf-8"))
    ready_pdfs = dl_manifest.get("ready_pdfs", [])
    direct_2026 = dl_manifest.get("direct_2026_images", [])

    print(f"Processing {len(ready_pdfs)} O-Prize PDFs + {len(direct_2026)} 2026 direct images in sandbox...")

    all_kept: list[dict] = []
    # Also evaluate 2026 direct images
    for d26 in direct_2026:
        ip = Path(d26["image_path"])
        if ip.is_file():
            metrics = score_flowchart_image(ip, "Our Work Framework", 2)
            if metrics["keep"]:
                all_kept.append({
                    "cand_id": f"2026_{d26['prob']}_{d26['team']}_{ip.stem}",
                    "year": 2026,
                    "prob": d26["prob"],
                    "team": d26["team"],
                    "title": d26.get("desc") or f"2026 MCM/ICM Problem {d26['prob']} Outstanding Winner (#{d26['team']})",
                    "figure_label": "Figure 1 (Our Work)",
                    "caption": f"Framework of Our Work (2026 MCM/ICM Problem {d26['prob']} O-Prize #{d26['team']})",
                    "page": 2,
                    "is_scanned": False,
                    "dewatermarked": False,
                    "crop_path": str(ip),
                    "paper_url": d26["paper_url"],
                    "github_url": d26["github_url"],
                    "metrics": metrics,
                })

    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex:
        futs = {ex.submit(extract_one_paper, sp): sp for sp in ready_pdfs}
        done = 0
        for fut in concurrent.futures.as_completed(futs):
            done += 1
            res = fut.result()
            if res:
                all_kept.extend(res)
                r0 = res[0]
                print(
                    f"[{done}/{len(ready_pdfs)}] +KEEP {r0['year']}-{r0['prob']} #{r0['team']} "
                    f"(dewm={r0['dewatermarked']}, score={r0['metrics']['score']}) | {r0['caption'][:50]}",
                    flush=True,
                )
            elif done % 15 == 0:
                print(f"[{done}/{len(ready_pdfs)}] processed...", flush=True)

    all_kept.sort(key=lambda x: (-x["year"], -x["metrics"]["score"]))
    sheets = build_contact_sheets(all_kept, per_sheet=16)

    summary = {
        "total_candidates": len(all_kept),
        "by_year": {yr: sum(1 for x in all_kept if x["year"] == yr) for yr in sorted({x["year"] for x in all_kept})},
        "sheets": sheets,
        "candidates": all_kept,
    }
    (WORK_DIR / "clean_harvest_manifest.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"EXTRACTION COMPLETE! Kept {len(all_kept)} clean flowcharts across {len(sheets)} contact sheets.")
    print("By year:", summary["by_year"])


if __name__ == "__main__":
    main()
