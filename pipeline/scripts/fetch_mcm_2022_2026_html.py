from __future__ import annotations

import json
import re
import sys
import urllib.parse
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT_DIR / "pipeline"))

from figpipe.http_utils import http_get_bytes
from figpipe.ingestors.github_ingestor import fetch_github_repo_candidates

OUT_DIR = ROOT_DIR / "pipeline" / ".cache" / "mcm_2022_2026"
UA = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/json",
}

MCM_REPOS = [
    "czjthss/mcm2022C-outstanding-winner",
    "ydchen0806/24ICM_E_O_Award_Paper_code",
    "Catcat-Lee/Outstanding-Winner-Paper-for-Problem-E-at-ICM-2025",
    "lnlll162/2026_mcm_c_o_prize",
    "RamessesN/MCM2026-Eve_Of_Artemis",
    "xzzzzc217/25-MCM-ICM",
    "Jackksonns/MCM-ICM-Outstanding-Papers",
    "YuchenHuang2006/MCM-ICM-Outstanding-Papers",
    "WinstonCHEN1/MCM_papers",
]

EXTRA_VENUES = [
    {
        "repo": "danfenghong/IEEE_TGRS_SpectralFormer",
        "category": "journal",
        "venue": "IEEE TGRS",
        "year": 2022,
        "award": "ESI Hot Paper",
        "title": "SpectralFormer: Rethinking Hyperspectral Image Classification with Transformers",
        "paper_url": "https://doi.org/10.1109/TGRS.2021.3130716",
    },
    {
        "repo": "thuml/Flowformer",
        "category": "conference",
        "venue": "ICML",
        "year": 2022,
        "award": "Spotlight",
        "title": "Flowformer: Linearizing Transformers with Conservation Flows",
        "paper_url": "https://arxiv.org/abs/2202.06258",
    },
    {
        "repo": "thuml/Timer",
        "category": "conference",
        "venue": "ICML",
        "year": 2024,
        "award": None,
        "title": "Timer: Generative Pre-trained Transformers Are Large Time Series Models",
        "paper_url": "https://arxiv.org/abs/2402.02368",
    },
]

EMBEDDED_JSON_RE = re.compile(
    r'<script type="application/json" data-target="react-app\.embeddedData">(.*?)</script>',
    re.DOTALL,
)


def list_github_html_entries(owner: str, repo: str, subpath: str = "", branch_hint: str = "") -> tuple[str, list[dict]]:
    """Parses GitHub's HTML embedded JSON payload without touching api.github.com."""
    if not subpath:
        url = f"https://github.com/{owner}/{repo}"
    else:
        encoded = "/".join(urllib.parse.quote(seg) for seg in subpath.split("/"))
        url = f"https://github.com/{owner}/{repo}/tree/{branch_hint}/{encoded}"

    html = http_get_bytes(url, headers=UA, timeout=25.0).decode("utf-8", errors="ignore")
    for m in EMBEDDED_JSON_RE.finditer(html):
        try:
            data = json.loads(m.group(1))
            payload = data.get("payload") or {}
            ref_info = payload.get("refInfo") or {}
            branch = ref_info.get("name") or branch_hint or "main"
            items = (payload.get("tree") or {}).get("items") or []
            if items:
                return branch, items
        except Exception:  # noqa: BLE001
            continue

    # Fallback regex scrape for /blob/ and /tree/ links
    link_re = re.compile(rf'href="/{re.escape(owner)}/{re.escape(repo)}/(blob|tree)/([^/"]+)/([^"]+)"')
    items = []
    detected_branch = branch_hint or "main"
    seen = set()
    for kind, br, p in link_re.findall(html):
        detected_branch = br
        dec_p = urllib.parse.unquote(p)
        if dec_p not in seen:
            seen.add(dec_p)
            items.append({"path": dec_p, "contentType": "directory" if kind == "tree" else "file"})
    return detected_branch, items


def crawl_mcm_repo(full_name: str, max_depth: int = 2) -> dict:
    owner, repo = full_name.split("/", 1)
    branch, root_items = list_github_html_entries(owner, repo)
    found_files: list[str] = []

    def _walk(items: list[dict], depth: int) -> None:
        for it in items:
            p = it.get("path", "")
            ctype = it.get("contentType", "")
            low = p.lower()
            if ctype == "file":
                if any(low.endswith(ext) for ext in (".pdf", ".png", ".jpg", ".jpeg", ".tex")):
                    found_files.append(p)
            elif ctype == "directory" and depth < max_depth:
                # Explore folders likely containing papers or figures
                if any(
                    kw in low
                    for kw in (
                        "paper",
                        "pdf",
                        "fig",
                        "img",
                        "image",
                        "2022",
                        "2023",
                        "2024",
                        "2025",
                        "2026",
                        "outstanding",
                        "o奖",
                        "o-prize",
                        "thesis",
                        "latex",
                        "src",
                        "asset",
                    )
                ) or len(items) <= 10:
                    try:
                        _, sub_items = list_github_html_entries(owner, repo, p, branch)
                        _walk(sub_items, depth + 1)
                    except Exception:  # noqa: BLE001
                        pass

    _walk(root_items, 0)
    return {"repo": full_name, "branch": branch, "files": found_files}


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    # 1. Crawl MCM 2022-2026 repos via zero-rate-limit HTML parser
    mcm_index: list[dict] = []
    for r in MCM_REPOS:
        try:
            res = crawl_mcm_repo(r, max_depth=2)
            mcm_index.append(res)
            print(f"[MCM HTML] {r} ({res['branch']}): {len(res['files'])} files -> {res['files'][:6]}")
        except Exception as exc:  # noqa: BLE001
            print(f"[MCM WARN] {r}: {exc}")

    (OUT_DIR / "mcm_html_index.json").write_text(
        json.dumps(mcm_index, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    # 2. Fetch ICML & IEEE TGRS figures via raw.githubusercontent.com
    extra_manifest: list[dict] = []
    for spec in EXTRA_VENUES:
        try:
            cands = fetch_github_repo_candidates(
                repo_full_name=spec["repo"],
                source_category=spec["category"],
                venue=spec["venue"],
                venue_year=spec["year"],
                cache_dir=OUT_DIR / "extra_venues",
                award_or_track=spec["award"],
                paper_title_override=spec["title"],
                paper_url_override=spec["paper_url"],
                max_figures=2,
            )
            print(f"[EXTRA VENUE] {spec['venue']} {spec['year']} ({spec['repo']}): {len(cands)} fig(s)")
            for c in cands:
                extra_manifest.append(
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
                        "image_path": str(c.image_path),
                    }
                )
        except Exception as exc:  # noqa: BLE001
            print(f"[EXTRA WARN] {spec['repo']}: {exc}")

    (OUT_DIR / "extra_venues.json").write_text(
        json.dumps(extra_manifest, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
