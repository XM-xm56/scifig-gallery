from __future__ import annotations

import re
from pathlib import Path
from typing import Any

try:
    import pymupdf as fitz  # PyMuPDF >= 1.24 preferred import
except ImportError:
    import fitz  # type: ignore[no-redef]

from figpipe.models import AccessTier, ExtractedCandidate, PaperMetadata, SourceCategory

CAPTION_START_RE = re.compile(
    r"^\s*(?:fig(?:ure|\.)?\s*\d+[a-z]?|图\s*\d+(?:[\.\-]\d+)?)\s*[:：\.．\s]",
    re.IGNORECASE,
)
CAPTION_LABEL_RE = re.compile(
    r"^\s*(fig(?:ure|\.)?\s*\d+[a-z]?|图\s*\d+(?:[\.\-]\d+)?)",
    re.IGNORECASE,
)


def _try_load_doclayout_yolo() -> Any | None:
    """Loads DocLayout-YOLO automatically if installed by user; returns None otherwise."""
    try:
        from doclayout_yolo import YOLOv10  # type: ignore[import-not-found]
        from huggingface_hub import hf_hub_download  # type: ignore[import-not-found]

        weight_path = hf_hub_download(
            repo_id="juliozhao/DocLayout-YOLO-DocStructBench",
            filename="doclayout_yolo_docstructbench_imgsz1024.pt",
        )
        return YOLOv10(weight_path)
    except Exception:  # noqa: BLE001
        return None


def _merge_nearby_rects(rects: list[fitz.Rect], gap: float = 22.0) -> list[fitz.Rect]:
    merged: list[fitz.Rect] = []
    for r in rects:
        # Inflate 1D horizontal/vertical vector connector lines (where width==0 or height==0)
        inflated = fitz.Rect(r.x0 - 1.5, r.y0 - 1.5, r.x1 + 1.5, r.y1 + 1.5)
        if inflated.width > 4 or inflated.height > 4:
            merged.append(inflated)
    changed = True
    while changed:
        changed = False
        next_list: list[fitz.Rect] = []
        used = [False] * len(merged)
        for i in range(len(merged)):
            if used[i]:
                continue
            cur = fitz.Rect(merged[i])
            expanded = fitz.Rect(cur.x0 - gap, cur.y0 - gap, cur.x1 + gap, cur.y1 + gap)
            for j in range(i + 1, len(merged)):
                if used[j]:
                    continue
                if expanded.intersects(merged[j]):
                    cur.include_rect(merged[j])
                    expanded = fitz.Rect(cur.x0 - gap, cur.y0 - gap, cur.x1 + gap, cur.y1 + gap)
                    used[j] = True
                    changed = True
            next_list.append(cur)
        merged = next_list
    return merged


def _extract_page_candidates_pymupdf(
    page: fitz.Page,
    page_num: int,
    out_dir: Path,
    dpi: int = 300,
) -> list[tuple[str, str, Path]]:
    """
    Vector + Raster aware PDF figure extractor:
    Combines vector drawing clusters (`page.get_drawings()`) and embedded raster bboxes
    with caption anchor blocks (`Figure 1:` / `图 1：`) so PPT/Visio/TikZ flowcharts
    are cleanly cropped as whole diagrams at 300 DPI.
    """
    page_rect = page.rect
    blocks = page.get_text("blocks")
    captions: list[tuple[fitz.Rect, str, str]] = []

    for blk in blocks:
        x0, y0, x1, y1, text, *_ = blk
        clean = " ".join(str(text).split())
        if CAPTION_START_RE.match(clean):
            m = CAPTION_LABEL_RE.match(clean)
            label = m.group(1).strip() if m else f"Page {page_num + 1} Fig"
            captions.append((fitz.Rect(x0, y0, x1, y1), label, clean))

    if not captions:
        return []

    # Collect visual primitives (both embedded bitmaps AND vector shapes/arrows/boxes)
    visual_rects: list[fitz.Rect] = []
    for img_info in page.get_image_info(hashes=False):
        bbox = fitz.Rect(img_info["bbox"])
        if bbox.width >= 20 and bbox.height >= 20:
            visual_rects.append(bbox)

    for drawing in page.get_drawings():
        r = fitz.Rect(drawing["rect"])
        # Ignore full-page border rules or tiny underline ticks
        if r.width > page_rect.width * 0.94 and r.height > page_rect.height * 0.94:
            continue
        if r.width < 3 and r.height < 3:
            continue
        visual_rects.append(r)

    clustered = _merge_nearby_rects(visual_rects, gap=24.0)
    results: list[tuple[str, str, Path]] = []

    sorted_captions = sorted(captions, key=lambda item: item[0].y0)
    for idx, (cap_rect, label, cap_text) in enumerate(sorted_captions):
        prev_cap_bottom = sorted_captions[idx - 1][0].y1 if idx > 0 else page_rect.y0
        # Union sibling sub-figures (e.g. (a) left & (b) right) sitting above this caption
        matched_band_rects: list[fitz.Rect] = []
        for vr in clustered:
            if vr.width < 35 and vr.height < 35:
                continue
            if vr.y0 >= prev_cap_bottom - 8 and -35 <= (cap_rect.y0 - vr.y1) <= 180:
                matched_band_rects.append(vr)

        if not matched_band_rects:
            continue

        best_rect = fitz.Rect(matched_band_rects[0])
        for mr in matched_band_rects[1:]:
            best_rect.include_rect(mr)
        if best_rect.width < page_rect.width * 0.22 or best_rect.height < 55:
            continue

        # Include text labels located inside the diagram's bounding box + small padding
        padded = fitz.Rect(
            max(page_rect.x0, best_rect.x0 - 10),
            max(page_rect.y0, best_rect.y0 - 10),
            min(page_rect.x1, best_rect.x1 + 10),
            min(cap_rect.y0 - 2, best_rect.y1 + 8),
        )
        if padded.width < 80 or padded.height < 60:
            continue

        pix = page.get_pixmap(clip=padded, dpi=dpi, alpha=False)
        safe_name = re.sub(r"[^a-zA-Z0-9_\-]+", "_", f"p{page_num + 1}_{idx + 1}_{label}")
        crop_path = out_dir / f"{safe_name}.png"
        pix.save(str(crop_path))
        results.append((label, cap_text, crop_path))

    return results


def extract_figures_from_pdf(
    pdf_path: Path,
    paper: PaperMetadata,
    work_dir: Path,
    dpi: int = 300,
    max_figures: int = 8,
) -> list[ExtractedCandidate]:
    """Extracts high-DPI cropped figure images + captions from a single PDF document."""
    work_dir.mkdir(parents=True, exist_ok=True)
    doc = fitz.open(str(pdf_path))
    yolo_model = _try_load_doclayout_yolo()

    candidates: list[ExtractedCandidate] = []
    fig_counter = 0

    try:
        for page_idx in range(len(doc)):
            if fig_counter >= max_figures:
                break
            page = doc[page_idx]

            if yolo_model is not None:
                # Render page for DocLayout-YOLO inference, then crop 300 DPI regions
                page_pix = page.get_pixmap(dpi=180, alpha=False)
                tmp_page_img = work_dir / f"_tmp_page_{page_idx + 1}.png"
                page_pix.save(str(tmp_page_img))
                preds = yolo_model.predict(str(tmp_page_img), imgsz=1024, conf=0.28, verbose=False)
                tmp_page_img.unlink(missing_ok=True)

                scale_x = page.rect.width / float(page_pix.width)
                scale_y = page.rect.height / float(page_pix.height)
                fig_boxes: list[fitz.Rect] = []
                cap_boxes: list[tuple[fitz.Rect, str]] = []

                if preds:
                    names = preds[0].names
                    for box in preds[0].boxes:
                        cls_name = str(names[int(box.cls[0])]).lower()
                        x0, y0, x1, y1 = [float(v) for v in box.xyxy[0].tolist()]
                        pdf_rect = fitz.Rect(x0 * scale_x, y0 * scale_y, x1 * scale_x, y1 * scale_y)
                        if "figure" in cls_name and "caption" not in cls_name:
                            fig_boxes.append(pdf_rect)
                        elif "caption" in cls_name:
                            txt = " ".join(page.get_text("text", clip=pdf_rect).split())
                            cap_boxes.append((pdf_rect, txt))

                for f_idx, f_rect in enumerate(fig_boxes):
                    fig_counter += 1
                    best_cap = ""
                    for c_rect, c_txt in cap_boxes:
                        if abs(c_rect.y0 - f_rect.y1) < 110 or abs(f_rect.y0 - c_rect.y1) < 90:
                            best_cap = c_txt
                            break
                    m = CAPTION_LABEL_RE.match(best_cap)
                    label = m.group(1).strip() if m else f"Figure {fig_counter}"
                    pix = page.get_pixmap(clip=f_rect, dpi=dpi, alpha=False)
                    crop_path = work_dir / f"yolo_p{page_idx + 1}_{f_idx + 1}.png"
                    pix.save(str(crop_path))
                    candidates.append(
                        ExtractedCandidate(
                            paper=paper,
                            figure_label=label,
                            caption=best_cap,
                            image_path=crop_path,
                            figure_index=fig_counter,
                        )
                    )
                    if fig_counter >= max_figures:
                        break
            else:
                extracted = _extract_page_candidates_pymupdf(page, page_idx, work_dir, dpi=dpi)
                for label, cap_text, crop_path in extracted:
                    fig_counter += 1
                    candidates.append(
                        ExtractedCandidate(
                            paper=paper,
                            figure_label=label,
                            caption=cap_text,
                            image_path=crop_path,
                            figure_index=fig_counter,
                        )
                    )
                    if fig_counter >= max_figures:
                        break
    finally:
        doc.close()

    return candidates


def scan_pdf_directory(
    input_dir: Path,
    source_category: SourceCategory,
    venue: str,
    venue_year: int,
    work_dir: Path,
    award_or_track: str | None = None,
    access_tier: AccessTier = "restricted_preview",
    license_code: str = "copyrighted",
    default_paper_url: str = "https://www.comap.com/contests/mcm-icm",
) -> list[ExtractedCandidate]:
    """Batch-processes a folder of math modeling or journal PDFs."""
    pdf_files = sorted(input_dir.rglob("*.pdf"))
    all_candidates: list[ExtractedCandidate] = []

    for pdf_file in pdf_files:
        doc = fitz.open(str(pdf_file))
        meta_title = (doc.metadata or {}).get("title") or ""
        doc.close()
        clean_title = meta_title.strip() if len(meta_title.strip()) >= 6 else pdf_file.stem.replace("_", " ")

        paper = PaperMetadata(
            source_category=source_category,
            venue=venue,
            venue_year=venue_year,
            award_or_track=award_or_track,
            title=clean_title,
            external_id=f"local:{venue.lower()}:{venue_year}:{pdf_file.stem}",
            paper_url=default_paper_url,
            license_code=license_code,
            access_tier=access_tier,
        )
        paper_work = work_dir / pdf_file.stem
        all_candidates.extend(extract_figures_from_pdf(pdf_file, paper, paper_work))

    return all_candidates
