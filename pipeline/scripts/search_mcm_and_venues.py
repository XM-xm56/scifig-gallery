from __future__ import annotations

import json
import sys
import urllib.parse
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT_DIR / "pipeline"))

from figpipe.http_utils import http_get_bytes
from figpipe.ingestors.github_ingestor import fetch_github_repo_candidates

CACHE_DIR = ROOT_DIR / "pipeline" / ".cache" / "gh_batch3"
HEADERS = {
    "Accept": "application/vnd.github+json",
    "User-Agent": "SciFigGalleryIngestor/0.1",
}

NEW_VENUES = [
    # === Additional Top Journals ===
    {
        "repo": "gao-lab/GLUE",
        "category": "journal",
        "venue": "Nature Biotechnology",
        "year": 2022,
        "award": None,
        "title": "Multi-omics data integration, interpretation, and regulatory inference with graph-linked embedding",
        "paper_url": "https://doi.org/10.1038/s41587-022-01284-4",
        "max_figures": 2,
    },
    {
        "repo": "JinmiaoChenLab/GraphST",
        "category": "journal",
        "venue": "Nature Communications",
        "year": 2023,
        "award": None,
        "title": "Spatially informed clustering, integration, and deconvolution of spatial transcriptomics with GraphST",
        "paper_url": "https://doi.org/10.1038/s41467-023-36796-3",
        "max_figures": 2,
    },
    {
        "repo": "danfenghong/IEEE_TPAMI_SpectralGPT",
        "category": "journal",
        "venue": "IEEE TPAMI",
        "year": 2024,
        "award": "ESI Highly Cited",
        "title": "SpectralGPT: Spectral Remote Sensing Foundation Model",
        "paper_url": "https://doi.org/10.1109/TPAMI.2024.3362475",
        "max_figures": 2,
    },
    # === Additional Top Conferences (ICML / ECCV / KDD / SIGIR / EMNLP / AAAI) ===
    {
        "repo": "SalesforceAIResearch/uni2ts",
        "category": "conference",
        "venue": "ICML",
        "year": 2024,
        "award": "Spotlight",
        "title": "Unified Training of Universal Time Series Forecasting Transformers (MOIRAI)",
        "paper_url": "https://arxiv.org/abs/2402.02592",
        "max_figures": 2,
    },
    {
        "repo": "fundamentalvision/BEVFormer",
        "category": "conference",
        "venue": "ECCV",
        "year": 2022,
        "award": "Oral",
        "title": "BEVFormer: Learning Bird's-Eye-View Representation from Multi-Camera Images via Spatiotemporal Transformers",
        "paper_url": "https://arxiv.org/abs/2203.17270",
        "max_figures": 2,
    },
    {
        "repo": "HKUDS/UrbanGPT",
        "category": "conference",
        "venue": "KDD",
        "year": 2024,
        "award": None,
        "title": "UrbanGPT: Spatio-Temporal Large Language Models",
        "paper_url": "https://arxiv.org/abs/2403.00813",
        "max_figures": 2,
    },
    {
        "repo": "HKUDS/GraphGPT",
        "category": "conference",
        "venue": "SIGIR",
        "year": 2024,
        "award": None,
        "title": "GraphGPT: Graph Instruction Tuning for Large Language Models",
        "paper_url": "https://arxiv.org/abs/2310.13023",
        "max_figures": 2,
    },
    {
        "repo": "PKU-YuanGroup/Video-LLaVA",
        "category": "conference",
        "venue": "EMNLP",
        "year": 2024,
        "award": None,
        "title": "Video-LLaVA: Learning United Visual Representation by Alignment Before Projection",
        "paper_url": "https://arxiv.org/abs/2311.10122",
        "max_figures": 2,
    },
    {
        "repo": "HKUDS/LightRAG",
        "category": "conference",
        "venue": "EMNLP",
        "year": 2025,
        "award": None,
        "title": "LightRAG: Simple and Fast Retrieval-Augmented Generation",
        "paper_url": "https://arxiv.org/abs/2410.05779",
        "max_figures": 2,
    },
    {
        "repo": "thuml/TimesNet",
        "category": "conference",
        "venue": "ICLR",
        "year": 2023,
        "award": None,
        "title": "TimesNet: Temporal 2D-Variation Modeling for General Time Series Analysis",
        "paper_url": "https://arxiv.org/abs/2210.02186",
        "max_figures": 2,
    },
    {
        "repo": "cure-lab/LTSF-Linear",
        "category": "conference",
        "venue": "AAAI",
        "year": 2023,
        "award": "Oral",
        "title": "Are Transformers Effective for Time Series Forecasting?",
        "paper_url": "https://arxiv.org/abs/2205.13504",
        "max_figures": 2,
    },
]

MCM_SEARCH_QUERIES = [
    "MCM Outstanding 2022",
    "MCM Outstanding 2023",
    "MCM Outstanding 2024",
    "MCM Outstanding 2025",
    "MCM 2026 O",
    "ICM Outstanding Winner",
    "MCM O奖 2025 OR 2026",
]

KNOWN_MCM_REPOS = [
    "ydchen0806/24ICM_E_O_Award_Paper_code",
    "xzzzzc217/25-MCM-ICM",
    "yicheng-dev/Material-of-MCM-ICM",
    "cherydeng/MCM-ICM",
]


def inspect_repo_tree(full_name: str) -> dict:
    meta = json.loads(http_get_bytes(f"https://api.github.com/repos/{full_name}", headers=HEADERS, timeout=20.0).decode("utf-8"))
    branch = meta.get("default_branch") or "main"
    tree_data = json.loads(
        http_get_bytes(
            f"https://api.github.com/repos/{full_name}/git/trees/{branch}?recursive=1",
            headers=HEADERS,
            timeout=25.0,
        ).decode("utf-8")
    )
    interesting = []
    for node in tree_data.get("tree", []):
        p = node.get("path", "")
        low = p.lower()
        if any(low.endswith(ext) for ext in (".pdf", ".png", ".jpg", ".jpeg")) and node.get("size", 0) > 15000:
            interesting.append({"path": p, "size": node.get("size", 0)})
    return {
        "repo": full_name,
        "branch": branch,
        "stars": meta.get("stargazers_count", 0),
        "description": meta.get("description") or "",
        "files": interesting[:60],
    }


def main() -> None:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)

    # 1. Fetch new journals & conferences
    venue_manifest: list[dict] = []
    for spec in NEW_VENUES:
        try:
            cands = fetch_github_repo_candidates(
                repo_full_name=spec["repo"],
                source_category=spec["category"],
                venue=spec["venue"],
                venue_year=spec["year"],
                cache_dir=CACHE_DIR / "venues",
                award_or_track=spec["award"],
                paper_title_override=spec["title"],
                paper_url_override=spec["paper_url"],
                max_figures=spec["max_figures"],
            )
            print(f"[VENUE OK] {spec['venue']} {spec['year']} ({spec['repo']}): {len(cands)} fig(s)")
            for c in cands:
                venue_manifest.append(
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
            print(f"[VENUE WARN] {spec['repo']}: {exc}")

    (CACHE_DIR / "venues_manifest.json").write_text(
        json.dumps(venue_manifest, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    # 2. Search GitHub for 2022-2026 MCM/ICM O-Prize repos
    discovered_mcm: list[str] = list(KNOWN_MCM_REPOS)
    for q in MCM_SEARCH_QUERIES:
        try:
            url = f"https://api.github.com/search/repositories?q={urllib.parse.quote(q)}&sort=stars&per_page=6"
            res = json.loads(http_get_bytes(url, headers=HEADERS, timeout=20.0).decode("utf-8"))
            for item in res.get("items", []):
                fn = item["full_name"]
                if fn not in discovered_mcm:
                    discovered_mcm.append(fn)
            print(f"[MCM SEARCH] '{q}' -> {len(res.get('items', []))} hits")
        except Exception as exc:  # noqa: BLE001
            print(f"[MCM SEARCH WARN] '{q}': {exc}")

    mcm_trees: list[dict] = []
    for repo_fn in discovered_mcm[:18]:
        try:
            info = inspect_repo_tree(repo_fn)
            if info["files"]:
                mcm_trees.append(info)
                print(f"[MCM TREE] {repo_fn} (★{info['stars']}): {len(info['files'])} PDF/image files")
        except Exception as exc:  # noqa: BLE001
            print(f"[MCM TREE WARN] {repo_fn}: {exc}")

    (CACHE_DIR / "mcm_trees.json").write_text(
        json.dumps(mcm_trees, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print("\nSaved venues_manifest.json and mcm_trees.json!")


if __name__ == "__main__":
    main()
