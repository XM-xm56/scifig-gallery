from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT_DIR / "pipeline"))

from figpipe.ingestors.github_ingestor import fetch_github_repo_candidates

CACHE_DIR = ROOT_DIR / "pipeline" / ".cache" / "gh_curated"

TARGET_REPOS = [
    # === Top Journals (Nature Portfolio & IEEE TPAMI) ===
    {
        "repo": "bowang-lab/scGPT",
        "category": "journal",
        "venue": "Nature Methods",
        "year": 2024,
        "award": "Cover / Featured",
        "title": "scGPT: toward building a foundation model for single-cell multi-omics using generative AI",
        "paper_url": "https://www.nature.com/articles/s41592-024-02201-0",
        "max_figures": 2,
    },
    {
        "repo": "bowang-lab/MedSAM",
        "category": "journal",
        "venue": "Nature Communications",
        "year": 2024,
        "award": "Highly Cited",
        "title": "Segment anything in medical images",
        "paper_url": "https://www.nature.com/articles/s41467-024-44824-z",
        "max_figures": 2,
    },
    {
        "repo": "MahmoodLab/CONCH",
        "category": "journal",
        "venue": "Nature Medicine",
        "year": 2024,
        "award": None,
        "title": "A visual-language foundation model for computational pathology",
        "paper_url": "https://www.nature.com/articles/s41591-024-02856-4",
        "max_figures": 2,
    },
    {
        "repo": "MahmoodLab/UNI",
        "category": "journal",
        "venue": "Nature Medicine",
        "year": 2024,
        "award": None,
        "title": "Towards a general-purpose foundation model for computational pathology",
        "paper_url": "https://www.nature.com/articles/s41591-024-02857-3",
        "max_figures": 2,
    },
    {
        "repo": "Sense-X/UniFormer",
        "category": "journal",
        "venue": "IEEE TPAMI",
        "year": 2023,
        "award": None,
        "title": "UniFormer: Unifying Convolution and Self-Attention for Visual Recognition",
        "paper_url": "https://arxiv.org/abs/2201.09450",
        "max_figures": 2,
    },
    # === Top Conferences (ICLR / NeurIPS / CVPR / ICCV / ACL / NAACL) ===
    {
        "repo": "thuml/iTransformer",
        "category": "conference",
        "venue": "ICLR",
        "year": 2024,
        "award": "Spotlight",
        "title": "iTransformer: Inverted Transformers Are Effective for Time Series Forecasting",
        "paper_url": "https://arxiv.org/abs/2310.06625",
        "max_figures": 3,
    },
    {
        "repo": "KimMeen/Time-LLM",
        "category": "conference",
        "venue": "ICLR",
        "year": 2024,
        "award": None,
        "title": "Time-LLM: Time Series Forecasting by Reprogramming Large Language Models",
        "paper_url": "https://arxiv.org/abs/2310.01728",
        "max_figures": 2,
    },
    {
        "repo": "thuml/TimeMixer",
        "category": "conference",
        "venue": "ICLR",
        "year": 2024,
        "award": None,
        "title": "TimeMixer: Decomposable Multiscale Mixing for Time Series Forecasting",
        "paper_url": "https://arxiv.org/abs/2405.14616",
        "max_figures": 2,
    },
    {
        "repo": "princeton-nlp/tree-of-thought-llm",
        "category": "conference",
        "venue": "NeurIPS",
        "year": 2023,
        "award": "Oral",
        "title": "Tree of Thoughts: Deliberate Problem Solving with Large Language Models",
        "paper_url": "https://arxiv.org/abs/2305.10601",
        "max_figures": 2,
    },
    {
        "repo": "princeton-nlp/SWE-agent",
        "category": "conference",
        "venue": "NeurIPS",
        "year": 2024,
        "award": None,
        "title": "SWE-agent: Agent-Computer Interfaces Enable Automated Software Engineering",
        "paper_url": "https://arxiv.org/abs/2405.15793",
        "max_figures": 2,
    },
    {
        "repo": "OpenBMB/ChatDev",
        "category": "conference",
        "venue": "ACL",
        "year": 2024,
        "award": None,
        "title": "ChatDev: Communicative Agents for Software Development",
        "paper_url": "https://arxiv.org/abs/2307.07924",
        "max_figures": 2,
    },
    {
        "repo": "zjunlp/KnowAgent",
        "category": "conference",
        "venue": "NAACL",
        "year": 2025,
        "award": None,
        "title": "KnowAgent: Knowledge-Augmented Planning for LLM-Based Agents",
        "paper_url": "https://arxiv.org/abs/2403.03101",
        "max_figures": 2,
    },
    {
        "repo": "OpenBMB/AgentVerse",
        "category": "conference",
        "venue": "ICLR",
        "year": 2024,
        "award": None,
        "title": "AgentVerse: Facilitating Multi-Agent Collaboration and Exploring Emergent Behaviors",
        "paper_url": "https://arxiv.org/abs/2308.10848",
        "max_figures": 2,
    },
    {
        "repo": "stanford-oval/storm",
        "category": "conference",
        "venue": "NAACL",
        "year": 2024,
        "award": None,
        "title": "Assisting in Writing Wikipedia-like Articles From Scratch with Large Language Models",
        "paper_url": "https://arxiv.org/abs/2402.14207",
        "max_figures": 2,
    },
    {
        "repo": "OpenGVLab/InternVL",
        "category": "conference",
        "venue": "CVPR",
        "year": 2024,
        "award": "Oral",
        "title": "InternVL: Scaling up Vision Foundation Models and Aligning for Generic Visual-Linguistic Tasks",
        "paper_url": "https://arxiv.org/abs/2312.14238",
        "max_figures": 2,
    },
    {
        "repo": "DepthAnything/Depth-Anything-V2",
        "category": "conference",
        "venue": "NeurIPS",
        "year": 2024,
        "award": None,
        "title": "Depth Anything V2",
        "paper_url": "https://arxiv.org/abs/2406.09414",
        "max_figures": 2,
    },
    {
        "repo": "lllyasviel/ControlNet",
        "category": "conference",
        "venue": "ICCV",
        "year": 2023,
        "award": "Marr Prize (Best Paper)",
        "title": "Adding Conditional Control to Text-to-Image Diffusion Models",
        "paper_url": "https://arxiv.org/abs/2302.05543",
        "max_figures": 2,
    },
]


def main() -> None:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    manifest: list[dict] = []

    for spec in TARGET_REPOS:
        repo = spec["repo"]
        try:
            cands = fetch_github_repo_candidates(
                repo_full_name=repo,
                source_category=spec["category"],
                venue=spec["venue"],
                venue_year=spec["year"],
                cache_dir=CACHE_DIR,
                award_or_track=spec["award"],
                paper_title_override=spec["title"],
                paper_url_override=spec["paper_url"],
                max_figures=spec["max_figures"],
            )
            print(f"[OK] {repo}: downloaded {len(cands)} candidate figure(s)")
            for c in cands:
                manifest.append(
                    {
                        "repo": repo,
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
                        "caption": c.caption,
                        "image_path": str(c.image_path),
                    }
                )
        except Exception as exc:  # noqa: BLE001
            print(f"[WARN] {repo}: {exc}")

    manifest_path = CACHE_DIR / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nTotal downloaded candidates: {len(manifest)} -> {manifest_path}")


if __name__ == "__main__":
    main()
