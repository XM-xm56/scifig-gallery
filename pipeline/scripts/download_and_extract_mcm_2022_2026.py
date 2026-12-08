from __future__ import annotations

import json
import re
import sys
import urllib.parse
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT_DIR / "pipeline"))

import pymupdf as fitz

from figpipe.http_utils import http_get_bytes
from figpipe.ingestors.github_ingestor import fetch_github_repo_candidates
from figpipe.ingestors.pdf_ingestor import extract_figures_from_pdf
from figpipe.models import PaperMetadata

WORK_DIR = ROOT_DIR / "pipeline" / ".cache" / "mcm_extracted"
UA = {"User-Agent": "SciFigGalleryIngestor/0.1"}

# Curated 2022-2025 official O-Prize PDFs from Jackksonns/MCM-ICM-Outstanding-Papers
MCM_PDF_TARGETS = [
    # 2022 O-Prize
    {"year": 2022, "prob": "C", "team": "2200401", "repo": "Jackksonns/MCM-ICM-Outstanding-Papers", "path": "2022/C/2200401.pdf"},
    {"year": 2022, "prob": "E", "team": "2202171", "repo": "Jackksonns/MCM-ICM-Outstanding-Papers", "path": "2022/E/2202171.pdf"},
    {"year": 2022, "prob": "A", "team": "2200289", "repo": "Jackksonns/MCM-ICM-Outstanding-Papers", "path": "2022/A/2200289.pdf"},
    # 2023 O-Prize
    {"year": 2023, "prob": "C", "team": "2300348", "repo": "Jackksonns/MCM-ICM-Outstanding-Papers", "path": "2023/C/2300348.pdf"},
    {"year": 2023, "prob": "E", "team": "2301428", "repo": "Jackksonns/MCM-ICM-Outstanding-Papers", "path": "2023/E/2301428.pdf"},
    # 2024 O-Prize
    {"year": 2024, "prob": "C", "team": "2401298", "repo": "Jackksonns/MCM-ICM-Outstanding-Papers", "path": "2024/C/2401298.pdf"},
    {"year": 2024, "prob": "A", "team": "2400996", "repo": "Jackksonns/MCM-ICM-Outstanding-Papers", "path": "2024/A/2400996.pdf"},
    # 2025 O-Prize
    {"year": 2025, "prob": "E", "team": "2508861", "repo": "Catcat-Lee/Outstanding-Winner-Paper-for-Problem-E-at-ICM-2025", "path": "2508861 (Compressed version).pdf"},
    {"year": 2025, "prob": "C", "team": "2500759", "repo": "Jackksonns/MCM-ICM-Outstanding-Papers", "path": "2025/C/2500759.pdf"},
]

DIRECT_IMAGES = [
    # 2024 ICM-E O-Prize + INFORMS Prize author original LaTeX figure
    {
        "year": 2024,
        "label": "2024_ICM_E_2413552_teasor",
        "repo": "ydchen0806/24ICM_E_O_Award_Paper_code",
        "path": "paper_source_24/figure/teasor.png",
        "paper_blob": "https://github.com/ydchen0806/24ICM_E_O_Award_Paper_code/blob/main/2413552.pdf",
    },
    {
        "year": 2024,
        "label": "2024_ICM_E_2413552_teasor2",
        "repo": "ydchen0806/24ICM_E_O_Award_Paper_code",
        "path": "paper_source_24/figure/teasor2.png",
        "paper_blob": "https://github.com/ydchen0806/24ICM_E_O_Award_Paper_code/blob/main/2413552.pdf",
    },
    # 2026 MCM repos
    {
        "year": 2026,
        "label": "2026_MCM_C_oprize_img1",
        "repo": "lnlll162/2026_mcm_c_o_prize",
        "path": "image.png",
        "paper_blob": "https://github.com/lnlll162/2026_mcm_c_o_prize",
    },
    {
        "year": 2026,
        "label": "2026_MCM_C_oprize_img2",
        "repo": "lnlll162/2026_mcm_c_o_prize",
        "path": "image copy 2.png",
        "paper_blob": "https://github.com/lnlll162/2026_mcm_c_o_prize",
    },
    {
        "year": 2026,
        "label": "2026_MCM_2600492_model",
        "repo": "RamessesN/MCM2026-Eve_Of_Artemis",
        "path": "paper/figures/model.png",
        "paper_blob": "https://github.com/RamessesN/MCM2026-Eve_Of_Artemis/blob/main/paper/2600492.pdf",
    },
]

ICML_AND_MORE = [
    {
        "repo": "InternLM/InternLM-XComposer",
        "category": "conference",
        "venue": "ICML",
        "year": 2024,
        "award": None,
        "title": "InternLM-XComposer2: Mastering Free-form Text-Image Composition and Comprehension in Vision-Language Large Model",
        "paper_url": "https://arxiv.org/abs/2401.16420",
    },
    {
        "repo": "Dao-AILab/flash-attention",
        "category": "conference",
        "venue": "NeurIPS",
        "year": 2022,
        "award": "Oral",
        "title": "FlashAttention: Fast and Memory-Efficient Exact Attention with IO-Awareness",
        "paper_url": "https://arxiv.org/abs/2205.14135",
    },
]

OUR_WORK_KW = re.compile(
    r"(our\s+work|framework|flowchart|workflow|overview|roadmap|architecture|process|pipeline|diagram)",
    re.IGNORECASE,
)


def extract_summary_title(doc: fitz.Document, fallback: str) -> str:
    """Extracts the winning paper's title from Page 1 (MCM Summary Sheet)."""
    if len(doc) == 0:
        return fallback
    blocks = doc[0].get_text("dict").get("blocks", [])
    best_text = ""
    best_size = 0.0
    for b in blocks:
        for line in b.get("lines", []):
            line_txt = "".join(sp.get("text", "") for sp in line.get("spans", [])).strip()
            if not line_txt or len(line_txt) < 8:
                continue
            low = line_txt.lower()
            if any(skip in low for skip in ("summary", "team control", "problem chosen", "mcm/icm")):
                continue
            max_sz = max((float(sp.get("size", 0)) for sp in line.get("spans", [])), default=0.0)
            if max_sz > best_size + 0.5:
                best_size = max_sz
                best_text = line_txt
            elif abs(max_sz - best_size) <= 0.6 and best_size > 12:
                best_text = f"{best_text} {line_txt}".strip()
    return best_text if len(best_text) >= 10 else fallback


def main() -> None:
    WORK_DIR.mkdir(parents=True, exist_ok=True)
    report: list[dict] = []

    # 1. Direct PNGs from 2024 & 2026 MCM repos
    for item in DIRECT_IMAGES:
        encoded_path = "/".join(urllib.parse.quote(seg) for seg in item["path"].split("/"))
        raw_url = f"https://raw.githubusercontent.com/{item['repo']}/main/{encoded_path}"
        try:
            data = http_get_bytes(raw_url, headers=UA, timeout=35.0)
            dst = WORK_DIR / f"{item['label']}.png"
            dst.write_bytes(data)
            print(f"[DIRECT IMG] {item['label']} ({len(data)//1024} KB)")
            report.append({
                "type": "direct",
                "year": item["year"],
                "repo": item["repo"],
                "paper_url": item["paper_blob"],
                "github_url": f"https://github.com/{item['repo']}",
                "image_path": str(dst),
                "label": item["label"],
            })
        except Exception as exc:  # noqa: BLE001
            print(f"[DIRECT WARN] {item['label']}: {exc}")

    # 2. Extract Our Work framework diagrams from 2022-2025 O-Prize PDFs
    for spec in MCM_PDF_TARGETS:
        encoded_path = "/".join(urllib.parse.quote(seg) for seg in spec["path"].split("/"))
        raw_url = f"https://raw.githubusercontent.com/{spec['repo']}/main/{encoded_path}"
        blob_url = f"https://github.com/{spec['repo']}/blob/main/{encoded_path}"
        pdf_file = WORK_DIR / f"mcm_{spec['year']}_{spec['prob']}_{spec['team']}.pdf"
        try:
            if not pdf_file.is_file():
                data = http_get_bytes(raw_url, headers=UA, timeout=60.0)
                pdf_file.write_bytes(data)

            doc = fitz.open(str(pdf_file))
            real_title = extract_summary_title(
                doc, f"{spec['year']} MCM/ICM Problem {spec['prob']} Outstanding Winner (#{spec['team']})"
            )
            # Slice first 8 pages (Summary + Intro + Framework/Our Work) into temp PDF for fast targeted extraction
            sub_doc = fitz.open()
            sub_doc.insert_pdf(doc, from_page=0, to_page=min(len(doc) - 1, 7))
            sub_pdf = WORK_DIR / f"_head_{spec['team']}.pdf"
            sub_doc.save(str(sub_pdf))
            sub_doc.close()
            doc.close()

            paper_meta = PaperMetadata(
                source_category="math_modeling",
                venue="MCM/ICM (美赛)",
                venue_year=spec["year"],
                award_or_track="O-Prize",
                title=real_title,
                authors=[f"Team #{spec['team']}"],
                external_id=f"mcm:{spec['year']}:{spec['team']}",
                paper_url=blob_url,
                github_url=f"https://github.com/{spec['repo']}",
            )
            cands = extract_figures_from_pdf(
                sub_pdf,
                paper_meta,
                WORK_DIR / f"crops_{spec['team']}",
                dpi=260,
                max_figures=4,
            )
            sub_pdf.unlink(missing_ok=True)

            # Rank candidates matching "Our Work / Framework / Flowchart" first
            cands.sort(key=lambda c: 0 if OUR_WORK_KW.search(c.caption) else 1)
            print(f"[MCM PDF] {spec['year']}-{spec['prob']} #{spec['team']} ('{real_title[:45]}'): {len(cands)} figs")
            for c in cands[:2]:
                report.append({
                    "type": "mcm_pdf_crop",
                    "year": spec["year"],
                    "prob": spec["prob"],
                    "team": spec["team"],
                    "title": real_title,
                    "repo": spec["repo"],
                    "paper_url": blob_url,
                    "github_url": f"https://github.com/{spec['repo']}",
                    "figure_label": c.figure_label,
                    "caption": c.caption,
                    "image_path": str(c.image_path),
                })
        except Exception as exc:  # noqa: BLE001
            print(f"[MCM PDF WARN] {spec['team']}: {exc}")

    # 3. ICML & NeurIPS 2022
    for v in ICML_AND_MORE:
        try:
            cands = fetch_github_repo_candidates(
                repo_full_name=v["repo"],
                source_category=v["category"],
                venue=v["venue"],
                venue_year=v["year"],
                cache_dir=WORK_DIR / "more_venues",
                award_or_track=v["award"],
                paper_title_override=v["title"],
                paper_url_override=v["paper_url"],
                max_figures=2,
            )
            print(f"[MORE VENUE] {v['venue']} {v['year']} ({v['repo']}): {len(cands)} fig(s)")
            for c in cands:
                report.append({
                    "type": "venue",
                    "year": v["year"],
                    "venue": v["venue"],
                    "category": v["category"],
                    "award": v["award"],
                    "title": v["title"],
                    "repo": v["repo"],
                    "paper_url": v["paper_url"],
                    "github_url": c.paper.github_url,
                    "license_code": c.paper.license_code,
                    "access_tier": c.paper.access_tier,
                    "image_path": str(c.image_path),
                })
        except Exception as exc:  # noqa: BLE001
            print(f"[MORE VENUE WARN] {v['repo']}: {exc}")

    (WORK_DIR / "extraction_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(f"\nDone! Total extracted items in report: {len(report)}")


if __name__ == "__main__":
    main()
