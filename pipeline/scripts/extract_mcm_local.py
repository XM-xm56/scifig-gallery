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

RAW_DIR = ROOT_DIR / "pipeline" / ".cache" / "mcm_raw_downloads"
CROPS_DIR = ROOT_DIR / "pipeline" / ".cache" / "mcm_local_crops"

OUR_WORK_RE = re.compile(
    r"(our\s+work|framework|flowchart|workflow|overview|roadmap|architecture|process|mind\s*map)",
    re.IGNORECASE,
)


def extract_summary_title(doc: fitz.Document, fallback: str) -> str:
    if len(doc) == 0:
        return fallback
    blocks = doc[0].get_text("dict").get("blocks", [])
    best_text = ""
    best_size = 0.0
    for b in blocks:
        for line in b.get("lines", []):
            line_txt = "".join(sp.get("text", "") for sp in line.get("spans", [])).strip()
            if not line_txt or len(line_txt) < 6:
                continue
            low = line_txt.lower()
            if any(skip in low for skip in ("summary", "team control", "problem chosen", "2022", "2023", "2024", "2025", "2026", "mcm/icm")):
                continue
            max_sz = max((float(sp.get("size", 0)) for sp in line.get("spans", [])), default=0.0)
            if max_sz > best_size + 0.6:
                best_size = max_sz
                best_text = line_txt
            elif abs(max_sz - best_size) <= 0.6 and best_size >= 12.0:
                best_text = f"{best_text} {line_txt}".strip()
    clean = " ".join(best_text.split())
    return clean if len(clean) >= 10 else fallback


def main() -> None:
    CROPS_DIR.mkdir(parents=True, exist_ok=True)
    manifest = json.loads((RAW_DIR / "manifest.json").read_text(encoding="utf-8"))
    extracted_summary: list[dict] = []

    for item in manifest.get("images", []):
        p = Path(item["local_path"])
        if p.is_file():
            extracted_summary.append({**item, "kind": "direct_image"})

    for spec in manifest.get("pdfs", []):
        pdf_path = Path(spec["local_path"])
        if not pdf_path.is_file():
            continue
        doc = fitz.open(str(pdf_path))
        title = extract_summary_title(
            doc,
            f"{spec['year']} MCM/ICM Problem {spec['prob']} Outstanding Winner (#{spec['team']})",
        )
        # Keep pages 2..9 (index 1..8) where MCM papers place Introduction & Our Work framework
        sub_doc = fitz.open()
        sub_doc.insert_pdf(doc, from_page=1, to_page=min(len(doc) - 1, 8))
        sub_pdf = CROPS_DIR / f"_sub_{spec['team']}.pdf"
        sub_doc.save(str(sub_pdf))
        sub_doc.close()
        doc.close()

        meta = PaperMetadata(
            source_category="math_modeling",
            venue="MCM/ICM (美赛)",
            venue_year=spec["year"],
            award_or_track="O-Prize",
            title=title,
            authors=[f"Team #{spec['team']}"],
            external_id=f"mcm:{spec['year']}:{spec['team']}",
            paper_url=spec["paper_url"],
            github_url=f"https://github.com/{spec['repo']}",
        )
        cands = extract_figures_from_pdf(
            sub_pdf,
            meta,
            CROPS_DIR / f"team_{spec['team']}",
            dpi=260,
            max_figures=5,
        )
        sub_pdf.unlink(missing_ok=True)

        cands.sort(key=lambda c: (0 if OUR_WORK_RE.search(c.caption) else 1, c.figure_index))
        print(f"[EXTRACTED] {spec['year']}-{spec['prob']} #{spec['team']} ('{title[:50]}'): {len(cands)} figs")
        for c in cands[:2]:
            print(f"   -> {c.figure_label}: {c.caption[:80]} | {c.image_path.name}")
            extracted_summary.append({
                "kind": "pdf_crop",
                "year": spec["year"],
                "prob": spec["prob"],
                "team": spec["team"],
                "title": title,
                "repo": spec["repo"],
                "paper_url": spec["paper_url"],
                "github_url": f"https://github.com/{spec['repo']}",
                "figure_label": c.figure_label,
                "caption": c.caption,
                "local_path": str(c.image_path),
            })

    (CROPS_DIR / "crops_manifest.json").write_text(
        json.dumps(extracted_summary, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
