from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT_DIR / "pipeline"))

try:
    import pymupdf as fitz
except ImportError:
    import fitz  # type: ignore[no-redef]

from figpipe.ingestors.pdf_ingestor import extract_figures_from_pdf
from figpipe.models import PaperMetadata

MEGA_DIR = ROOT_DIR / "pipeline" / ".cache" / "mega_batch"
OUT_DIR = MEGA_DIR / "mcm_crops"

FLOW_RE = re.compile(
    r"(our\s+work|framework|flowchart|flow\s+chart|workflow|overview|roadmap|architecture|structure|mind\s*map|process)",
    re.IGNORECASE,
)


def extract_title(doc: fitz.Document, fallback: str) -> str:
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
            if any(k in low for k in ("summary", "team control", "problem chosen", "mcm/icm")):
                continue
            sz = max((float(sp.get("size", 0)) for sp in line.get("spans", [])), default=0.0)
            if sz > best_sz + 0.6:
                best_sz = sz
                best_txt = txt
            elif abs(sz - best_sz) <= 0.6 and best_sz >= 12.0:
                best_txt = f"{best_txt} {txt}".strip()
    clean = " ".join(best_txt.split())
    return clean if len(clean) >= 8 else fallback


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    manifest = json.loads((MEGA_DIR / "mega_manifest.json").read_text(encoding="utf-8"))

    # Also check previously downloaded 2500759.pdf
    extra_prev = ROOT_DIR / "pipeline" / ".cache" / "mcm_raw_downloads" / "mcm_2025_C_2500759.pdf"
    pdf_items = list(manifest.get("mcm_pdfs", []))
    if extra_prev.is_file():
        pdf_items.append({
            "year": 2025,
            "prob": "C",
            "team": "2500759",
            "award": "O-Prize",
            "repo": "Jackksonns/MCM-ICM-Outstanding-Papers",
            "paper_url": "https://github.com/Jackksonns/MCM-ICM-Outstanding-Papers/blob/main/2025/C/2500759.pdf",
            "github_url": "https://github.com/Jackksonns/MCM-ICM-Outstanding-Papers",
            "local_pdf": str(extra_prev),
        })

    results: list[dict] = []
    for spec in pdf_items:
        pdf_p = Path(spec["local_pdf"])
        if not pdf_p.is_file():
            continue
        doc = fitz.open(str(pdf_p))
        title = extract_title(doc, f"{spec['year']} MCM/ICM Problem {spec['prob']} O-Prize (#{spec['team']})")

        sub = fitz.open()
        sub.insert_pdf(doc, from_page=1, to_page=min(len(doc) - 1, 7))
        sub_p = OUT_DIR / f"_sub_{spec['team']}.pdf"
        sub.save(str(sub_p))
        sub.close()

        meta = PaperMetadata(
            source_category="math_modeling",
            venue="MCM/ICM (美赛)",
            venue_year=spec["year"],
            award_or_track=spec.get("award", "O-Prize"),
            title=title,
            authors=[f"Team #{spec['team']}"],
            external_id=f"mcm:{spec['year']}:{spec['team']}",
            paper_url=spec["paper_url"],
            github_url=spec["github_url"],
        )
        cands = extract_figures_from_pdf(sub_p, meta, OUT_DIR / f"t_{spec['team']}", dpi=260, max_figures=5)
        sub_p.unlink(missing_ok=True)

        # If scanned/rasterized (0 text captions), save pages 3..5 embedded images for inspection
        if not cands:
            for pg_i in range(2, min(6, len(doc))):
                imgs = doc[pg_i].get_images(full=True)
                for im_i, im_meta in enumerate(imgs):
                    pix = fitz.Pixmap(doc, im_meta[0])
                    if pix.width >= 600 and pix.height >= 300:
                        if pix.n - pix.alpha > 3:
                            pix = fitz.Pixmap(fitz.csRGB, pix)
                        emb_p = OUT_DIR / f"emb_{spec['team']}_p{pg_i+1}_{im_i+1}.png"
                        pix.save(str(emb_p))
                        results.append({
                            **spec,
                            "title": title,
                            "figure_label": f"Page {pg_i+1} Embedded",
                            "caption": "Embedded page/figure",
                            "crop_path": str(emb_p),
                        })
        else:
            cands.sort(key=lambda c: (0 if FLOW_RE.search(c.caption) else 1, c.figure_index))
            for c in cands[:2]:
                results.append({
                    **spec,
                    "title": title,
                    "figure_label": c.figure_label,
                    "caption": c.caption,
                    "crop_path": str(c.image_path),
                })
        doc.close()
        print(f"[MCM CHECK] {spec['year']}-{spec['prob']} #{spec['team']} ('{title[:42]}'): {len(cands)} vector/caption crops")

    (OUT_DIR / "mcm_candidates.json").write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Total MCM candidate crops: {len(results)}")


if __name__ == "__main__":
    main()
