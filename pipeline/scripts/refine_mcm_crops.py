from __future__ import annotations

import json
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np
from PIL import Image, ImageDraw, ImageFont

try:
    import pymupdf as fitz
except ImportError:
    import fitz  # type: ignore[no-redef]

ROOT_DIR = Path(__file__).resolve().parents[2]
WORK_DIR = ROOT_DIR / "pipeline" / ".cache" / "mcm_oprize_22_26"
REFINED_DIR = WORK_DIR / "refined_curated"


def tolerant_dewatermark_page(pdf_path: Path, target_pg_1based: int) -> Image.Image:
    """De-watermarks a scanned PDF page even when individual pages differ by 1-12 pixels in width/height."""
    doc = fitz.open(str(pdf_path))
    pg0 = doc[target_pg_1based - 1]
    im0 = pg0.get_images(full=True)[0]
    px0 = fitz.Pixmap(doc, im0[0])
    if px0.n - px0.alpha > 3:
        px0 = fitz.Pixmap(fitz.csRGB, px0)
    obs_arr = np.frombuffer(px0.samples, dtype=np.uint8).reshape(px0.height, px0.width, px0.n)[:, :, :3].copy()
    H0, W0, _ = obs_arr.shape

    stack = []
    for pi in range(1, min(22, len(doc))):
        imgs = doc[pi].get_images(full=True)
        if not imgs:
            continue
        px = fitz.Pixmap(doc, imgs[0][0])
        if px.n - px.alpha > 3:
            px = fitz.Pixmap(fitz.csRGB, px)
        arr = np.frombuffer(px.samples, dtype=np.uint8).reshape(px.height, px.width, px.n)[:, :, :3]
        if arr.shape[:2] == (H0, W0):
            stack.append(arr)
        elif abs(arr.shape[0] - H0) <= 25 and abs(arr.shape[1] - W0) <= 25:
            pil_r = Image.fromarray(arr).resize((W0, H0), Image.Resampling.BILINEAR)
            stack.append(np.asarray(pil_r, dtype=np.uint8))

    doc.close()
    if len(stack) < 6:
        return Image.fromarray(obs_arr)

    S = np.stack(stack, axis=0)
    M = np.percentile(S, 85, axis=0).astype(np.float32)
    M[: int(H0 * 0.068), :, :] = 255.0
    M[int(H0 * 0.945) :, :, :] = 255.0

    wm_mask = (255.0 - M).max(axis=2) > 4.0
    if int(wm_mask.sum()) < 250:
        return Image.fromarray(obs_arr)

    S_min = S.min(axis=0).astype(np.float32)
    ink_under_wm = wm_mask & (S_min.min(axis=2) < 85.0)
    diff_M = np.maximum(0.0, 255.0 - M)

    if int(ink_under_wm.sum()) >= 35:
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
        rec = np.clip((obs_arr.astype(np.float32) - alpha_map * Cw) / np.maximum(0.22, 1.0 - alpha_map), 0, 255).astype(np.uint8)
        return Image.fromarray(rec)

    rec = np.clip(obs_arr.astype(np.float32) * (255.0 / np.maximum(M, 90.0)), 0, 255).astype(np.uint8)
    return Image.fromarray(rec)


def auto_trim_white(im: Image.Image, pad: int = 14) -> Image.Image:
    rgb = im.convert("RGB")
    arr = np.asarray(rgb, dtype=np.int16)
    non_white = arr.min(axis=2) < 245
    ys, xs = np.where(non_white)
    if len(xs) < 20:
        return rgb
    W, H = rgb.size
    x0 = max(0, int(xs.min()) - pad)
    y0 = max(0, int(ys.min()) - pad)
    x1 = min(W, int(xs.max()) + pad)
    y1 = min(H, int(ys.max()) + pad)
    return rgb.crop((x0, y0, x1, y1))


def main() -> None:
    REFINED_DIR.mkdir(parents=True, exist_ok=True)
    saved: list[tuple[str, Path]] = []

    # 1. 2024-C #2401298 from dewm_2401298.png (exact 4-quadrant framework without caption/body text)
    dewm_2401298 = WORK_DIR / "wm_test" / "dewm_2401298.png"
    with Image.open(dewm_2401298) as im:
        W, H = im.size
        c = auto_trim_white(im.crop((int(W * 0.08), int(H * 0.082), int(W * 0.92), int(H * 0.472))))
        dst = REFINED_DIR / "2024_C_2401298.png"
        c.save(dst)
        saved.append(("2024-C #2401298", dst))

    # 2. Trim extra body text on [2] 2515136 & [9] 2501687
    p_2515136 = WORK_DIR / "clean_candidates" / "2025_E_2515136" / "p4_b1.png"
    with Image.open(p_2515136) as im:
        W, H = im.size
        c = auto_trim_white(im.crop((0, 0, W, int(H * 0.675))))
        dst = REFINED_DIR / "2025_E_2515136.png"
        c.save(dst)
        saved.append(("2025-E #2515136", dst))

    p_2501687 = WORK_DIR / "clean_candidates" / "2025_B_2501687" / "p4_b1.png"
    with Image.open(p_2501687) as im:
        W, H = im.size
        c = auto_trim_white(im.crop((0, int(H * 0.435), W, H)))
        dst = REFINED_DIR / "2025_B_2501687.png"
        c.save(dst)
        saved.append(("2025-B #2501687", dst))

    # 3. Re-dewatermark [1] 2519935, [5] 2504218, [11] 2502355, [13] 2501909 using tolerant shape matching!
    for yr, pr, team, pg, y_frac in [
        (2025, "D", "2519935", 4, (0.08, 0.56)),
        (2025, "A", "2504218", 4, (0.14, 0.92)),
        (2025, "E", "2502355", 4, (0.07, 0.62)),
        (2025, "A", "2501909", 4, (0.07, 0.65)),
    ]:
        pdf_p = WORK_DIR / "pdfs" / f"mcm_{yr}_{pr}_{team}.pdf"
        if pdf_p.is_file():
            clean_pg = tolerant_dewatermark_page(pdf_p, pg)
            W, H = clean_pg.size
            c = auto_trim_white(clean_pg.crop((int(W * 0.06), int(H * y_frac[0]), int(W * 0.94), int(H * y_frac[1]))))
            dst = REFINED_DIR / f"{yr}_{pr}_{team}.png"
            c.save(dst)
            saved.append((f"{yr}-{pr} #{team} (RE-DW)", dst))

    # 4. Also scan additional 2023 O-Prize PDFs (pages 3..6) with tolerant_dewatermark_page to enrich 2023!
    from extract_clean_mcm_22_26 import find_flowchart_bands_on_clean_page, score_flowchart_image

    extra_2023 = sorted((WORK_DIR / "pdfs").glob("mcm_2023_*.pdf"))
    found_23 = 0
    for pdf_p in extra_2023:
        parts = pdf_p.stem.split("_")
        pr, team = parts[2], parts[3]
        if team in {"2300348", "2311035", "2307336", "2300229"}:
            continue
        doc = fitz.open(str(pdf_p))
        n_pg = len(doc)
        doc.close()
        best_23 = None
        for pg in (3, 4, 5, 6):
            if pg > n_pg:
                continue
            try:
                clean_pg = tolerant_dewatermark_page(pdf_p, pg)
                for xa, ya, xb, yb in find_flowchart_bands_on_clean_page(clean_pg):
                    sub = auto_trim_white(clean_pg.crop((xa, ya, xb, yb)))
                    tmp_p = REFINED_DIR / f"_tmp_2023_{pr}_{team}_p{pg}.png"
                    sub.save(tmp_p)
                    m = score_flowchart_image(tmp_p, "Our Work", pg)
                    if m["keep"] and m["score"] >= 115.0:
                        if best_23 is None or m["score"] > best_23[0]:
                            if best_23 is not None:
                                best_23[1].unlink(missing_ok=True)
                            best_23 = (m["score"], tmp_p, pg)
                        else:
                            tmp_p.unlink(missing_ok=True)
                    else:
                        tmp_p.unlink(missing_ok=True)
            except Exception:
                pass
        if best_23:
            sc, tp, pg = best_23
            final_p = REFINED_DIR / f"2023_{pr}_{team}.png"
            tp.replace(final_p)
            saved.append((f"2023-{pr} #{team} (s={sc:.0f})", final_p))
            found_23 += 1
            if found_23 >= 5:
                break

    # Build verification sheet of refined items
    cols = 3
    cw, ch, hh = 560, 360, 36
    rows = math.ceil(len(saved) / cols)
    sheet = Image.new("RGB", (cols * cw, max(1, rows) * (ch + hh)), (241, 245, 249))
    draw = ImageDraw.Draw(sheet)
    try:
        font = ImageFont.truetype("C:/Windows/Fonts/arialbd.ttf", 17)
    except Exception:
        font = ImageFont.load_default()

    for idx, (lab, fp) in enumerate(saved):
        r, c = idx // cols, idx % cols
        x0, y0 = c * cw, r * (ch + hh)
        draw.rectangle([x0 + 2, y0 + 2, x0 + cw - 3, y0 + hh - 2], fill=(15, 23, 42))
        draw.text((x0 + 10, y0 + 8), f"[{idx}] {lab}", fill=(255, 255, 255), font=font)
        draw.rectangle([x0 + 2, y0 + hh, x0 + cw - 3, y0 + hh + ch - 3], fill=(255, 255, 255), outline=(203, 213, 225))
        with Image.open(fp) as im:
            im_c = im.convert("RGB")
            im_c.thumbnail((cw - 16, ch - 16), Image.Resampling.LANCZOS)
            sheet.paste(im_c, (x0 + (cw - im_c.width) // 2, y0 + hh + (ch - im_c.height) // 2))

    sheet_p = WORK_DIR / "sheets" / "refined_sheet.jpg"
    sheet.save(sheet_p, quality=90)
    print(f"Refined {len(saved)} items -> {sheet_p}")
    for lab, fp in saved:
        print(" ", lab, "->", fp.name)


if __name__ == "__main__":
    main()
