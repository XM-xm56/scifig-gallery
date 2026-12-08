from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT_DIR / "pipeline"))

from figpipe.ingestors.github_ingestor import fetch_github_repo_candidates

CACHE_DIR = ROOT_DIR / "pipeline" / ".cache" / "gh_curated_part2"

EXTRA_REPOS = [
    {
        "repo": "bowang-lab/scGPT",
        "category": "journal",
        "venue": "Nature Methods",
        "year": 2024,
        "award": "Featured",
        "title": "scGPT: toward building a foundation model for single-cell multi-omics using generative AI",
        "paper_url": "https://www.nature.com/articles/s41592-024-02201-0",
        "max_figures": 3,
    },
    {
        "repo": "bowang-lab/MedSAM",
        "category": "journal",
        "venue": "Nature Communications",
        "year": 2024,
        "award": "Highly Cited",
        "title": "Segment anything in medical images",
        "paper_url": "https://www.nature.com/articles/s41467-024-44824-z",
        "max_figures": 3,
    },
    {
        "repo": "THPCILab/DAT_MPNN",
        "category": "journal",
        "venue": "Nature Machine Intelligence",
        "year": 2024,
        "award": None,
        "title": "Directed acyclic graph message passing neural network for optical neural networks",
        "paper_url": "https://www.nature.com/natmachintell/",
        "max_figures": 2,
    },
    {
        "repo": "NVlabs/FoundationPose",
        "category": "conference",
        "venue": "CVPR",
        "year": 2024,
        "award": "Highlight",
        "title": "FoundationPose: Unified 6D Pose Estimation and Tracking of Novel Objects",
        "paper_url": "https://arxiv.org/abs/2312.08344",
        "max_figures": 3,
    },
    {
        "repo": "NVlabs/Sana",
        "category": "conference",
        "venue": "ICLR",
        "year": 2025,
        "award": "Oral",
        "title": "Sana: Efficient High-Resolution Image Synthesis with Linear Diffusion Transformer",
        "paper_url": "https://arxiv.org/abs/2410.10629",
        "max_figures": 3,
    },
    {
        "repo": "FoundationAgents/MetaGPT",
        "category": "conference",
        "venue": "ICLR",
        "year": 2024,
        "award": "Oral",
        "title": "MetaGPT: Meta Programming for A Multi-Agent Collaborative Framework",
        "paper_url": "https://arxiv.org/abs/2308.00352",
        "max_figures": 3,
    },
]


def main() -> None:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    out: list[dict] = []
    for spec in EXTRA_REPOS:
        try:
            cands = fetch_github_repo_candidates(
                repo_full_name=spec["repo"],
                source_category=spec["category"],
                venue=spec["venue"],
                venue_year=spec["year"],
                cache_dir=CACHE_DIR,
                award_or_track=spec["award"],
                paper_title_override=spec["title"],
                paper_url_override=None if "natmachintell" in spec["paper_url"] else spec["paper_url"],
                max_figures=spec["max_figures"],
            )
            print(f"[OK] {spec['repo']}: {len(cands)} figure(s) | paper={cands[0].paper.paper_url if cands else 'N/A'}")
            for c in cands:
                out.append(
                    {
                        "repo": spec["repo"],
                        "category": c.paper.source_category,
                        "venue": c.paper.venue,
                        "year": c.paper.venue_year,
                        "award": c.paper.award_or_track,
                        "title": c.paper.title,
                        "paper_url": c.paper.paper_url,
                        "github_url": c.paper.github_url,
                        "license_code": c.paper.license_code,
                        "access_tier": c.paper.access_tier,
                        "figure_label": c.figure_label,
                        "image_path": str(c.image_path),
                    }
                )
        except Exception as exc:  # noqa: BLE001
            print(f"[WARN] {spec['repo']}: {exc}")

    (CACHE_DIR / "manifest2.json").write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
