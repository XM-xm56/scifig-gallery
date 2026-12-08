from __future__ import annotations

import base64
import json
import os
import re
from pathlib import Path
from urllib.parse import urljoin

from PIL import Image

from figpipe.http_utils import http_get_bytes
from figpipe.models import AccessTier, ExtractedCandidate, PaperMetadata, SourceCategory

OPEN_SPDX_LICENSES = {
    "MIT",
    "Apache-2.0",
    "BSD-2-Clause",
    "BSD-3-Clause",
    "CC-BY-4.0",
    "CC-BY-SA-4.0",
    "CC0-1.0",
    "ISC",
    "Unlicense",
}

MD_IMG_RE = re.compile(r"!\[([^\]]*)\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
HTML_IMG_RE = re.compile(r"<img\b[^>]*?\bsrc=[\"']([^\"']+)[\"'][^>]*>", re.IGNORECASE)
HTML_ALT_RE = re.compile(r"\balt=[\"']([^\"']+)[\"']", re.IGNORECASE)

PAPER_URL_PATTERNS = [
    re.compile(r"https?://arxiv\.org/(?:abs|pdf)/(\d{4}\.\d{4,5})", re.IGNORECASE),
    re.compile(r"https?://(?:www\.)?nature\.com/articles/[a-zA-Z0-9\-_]+", re.IGNORECASE),
    re.compile(r"https?://aclanthology\.org/[a-zA-Z0-9\.\-_]+/?", re.IGNORECASE),
    re.compile(r"https?://openreview\.net/forum\?id=[a-zA-Z0-9_\-]+", re.IGNORECASE),
    re.compile(r"https?://openaccess\.thecvf\.com/[^\s\)\"'>]+", re.IGNORECASE),
    re.compile(r"https?://doi\.org/10\.\d{4,9}/[^\s\)\"'>]+", re.IGNORECASE),
]

DIAGRAM_HINT_RE = re.compile(
    r"(teaser|motivation|overview|framework|architecture|pipeline|workflow|method|model|diagram|system|concept|fig1|fig_1|fig2|fig_2|main|structure)",
    re.IGNORECASE,
)
SKIP_ASSET_RE = re.compile(
    r"(shields\.io|badge|logo|banner|icon|star-history|colab|huggingface\.co/datasets|demo\.gif|\.mp4|\.webm|wechat|qr|sponsor|avatar)",
    re.IGNORECASE,
)


def _gh_headers() -> dict[str, str]:
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "SciFigGalleryIngestor/0.1",
    }
    token = os.getenv("GITHUB_TOKEN", "").strip()
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return headers


def extract_paper_url_from_readme(readme_text: str, fallback_repo_url: str) -> str:
    """Extracts the canonical peer-reviewed / preprint paper link from a GitHub README."""
    arxiv_match = PAPER_URL_PATTERNS[0].search(readme_text)
    if arxiv_match:
        return f"https://arxiv.org/abs/{arxiv_match.group(1)}"

    for pat in PAPER_URL_PATTERNS[1:]:
        m = pat.search(readme_text)
        if m:
            return m.group(0).rstrip(".,;)")

    return fallback_repo_url


def normalize_github_raw_url(raw_src: str, owner: str, repo: str, default_branch: str) -> str:
    src = raw_src.strip()
    if src.startswith("http://") or src.startswith("https://"):
        # Convert github.com/.../blob/... -> raw.githubusercontent.com/...
        m = re.match(r"https?://github\.com/([^/]+)/([^/]+)/(?:blob|raw)/([^/]+)/(.+)", src)
        if m:
            o, r, br, rel = m.groups()
            clean_rel = rel.split("?")[0]
            return f"https://raw.githubusercontent.com/{o}/{r}/{br}/{clean_rel}"
        return src

    clean_rel = src.lstrip("./").split("?")[0]
    return urljoin(f"https://raw.githubusercontent.com/{owner}/{repo}/{default_branch}/", clean_rel)


def list_readme_diagram_urls(
    readme_text: str,
    owner: str,
    repo: str,
    default_branch: str,
) -> list[tuple[str, str]]:
    """Returns [(alt_or_hint, resolved_raw_url), ...] ranked by diagram likelihood."""
    found: list[tuple[str, str, int]] = []
    seen: set[str] = set()

    for alt, link in MD_IMG_RE.findall(readme_text):
        if SKIP_ASSET_RE.search(link) or link.lower().endswith(".gif"):
            continue
        url = normalize_github_raw_url(link, owner, repo, default_branch)
        if url in seen:
            continue
        seen.add(url)
        prio = 0 if DIAGRAM_HINT_RE.search(f"{alt} {link}") else 1
        found.append((alt.strip(), url, prio))

    for tag_match in HTML_IMG_RE.finditer(readme_text):
        full_tag = tag_match.group(0)
        link = tag_match.group(1)
        if SKIP_ASSET_RE.search(link) or link.lower().endswith(".gif"):
            continue
        alt_m = HTML_ALT_RE.search(full_tag)
        alt = alt_m.group(1).strip() if alt_m else ""
        url = normalize_github_raw_url(link, owner, repo, default_branch)
        if url in seen:
            continue
        seen.add(url)
        prio = 0 if DIAGRAM_HINT_RE.search(f"{alt} {link}") else 1
        found.append((alt, url, prio))

    found.sort(key=lambda x: x[2])
    return [(alt, url) for alt, url, _ in found]


def _detect_license_from_text(lic_text: str) -> tuple[str, AccessTier]:
    upper = lic_text.upper()
    if "MIT LICENSE" in upper or "PERMISSION IS HEREBY GRANTED, FREE OF CHARGE" in upper:
        return "MIT", "open_hd"
    if "APACHE LICENSE" in upper and "VERSION 2.0" in upper:
        return "Apache-2.0", "open_hd"
    if "REDISTRIBUTION AND USE IN SOURCE AND BINARY FORMS" in upper:
        return "BSD-3-Clause", "open_hd"
    if "CREATIVE COMMONS ATTRIBUTION 4.0" in upper or "CC-BY-4.0" in upper:
        if "NONCOMMERCIAL" in upper or "BY-NC" in upper:
            return "CC-BY-NC-4.0", "restricted_preview"
        return "CC-BY-4.0", "open_hd"
    return "github-copyrighted", "restricted_preview"


def _fetch_raw_readme_and_license(owner: str, repo: str) -> tuple[str, str, str, AccessTier]:
    """
    Fetches README and LICENSE directly via raw.githubusercontent.com first
    to avoid hitting GitHub REST API's 60 req/hr unauthenticated rate limit.
    Returns (branch, readme_text, license_code, access_tier).
    """
    ua = {"User-Agent": "SciFigGalleryIngestor/0.1"}
    for branch in ("main", "master"):
        for fname in ("README.md", "readme.md", "README.rst"):
            try:
                raw = http_get_bytes(
                    f"https://raw.githubusercontent.com/{owner}/{repo}/{branch}/{fname}",
                    headers=ua,
                    timeout=20.0,
                )
                readme_text = raw.decode("utf-8", errors="ignore")
                if len(readme_text.strip()) > 40:
                    license_code, access_tier = "github-copyrighted", "restricted_preview"
                    for lic_name in ("LICENSE", "LICENSE.txt", "LICENSE.md", "COPYING"):
                        try:
                            lic_raw = http_get_bytes(
                                f"https://raw.githubusercontent.com/{owner}/{repo}/{branch}/{lic_name}",
                                headers=ua,
                                timeout=12.0,
                            ).decode("utf-8", errors="ignore")
                            license_code, access_tier = _detect_license_from_text(lic_raw)
                            break
                        except Exception:  # noqa: BLE001
                            continue
                    return branch, readme_text, license_code, access_tier
            except Exception:  # noqa: BLE001
                continue

    # Fallback to GitHub REST API if non-standard default branch
    headers = _gh_headers()
    meta = json.loads(http_get_bytes(f"https://api.github.com/repos/{owner}/{repo}", headers=headers, timeout=25.0).decode("utf-8"))
    branch = meta.get("default_branch") or "main"
    spdx = ((meta.get("license") or {}).get("spdx_id") or "NOASSERTION").strip()
    if spdx in OPEN_SPDX_LICENSES:
        license_code, access_tier = spdx, "open_hd"
    else:
        license_code, access_tier = (spdx if spdx not in ("", "NOASSERTION") else "github-copyrighted"), "restricted_preview"

    readme_json = json.loads(
        http_get_bytes(f"https://api.github.com/repos/{owner}/{repo}/readme", headers=headers, timeout=25.0).decode("utf-8")
    )
    readme_text = base64.b64decode(readme_json.get("content", "")).decode("utf-8", errors="ignore")
    return branch, readme_text, license_code, access_tier


def fetch_github_repo_candidates(
    repo_full_name: str,
    source_category: SourceCategory,
    venue: str,
    venue_year: int,
    cache_dir: Path,
    award_or_track: str | None = None,
    paper_title_override: str | None = None,
    paper_url_override: str | None = None,
    max_figures: int = 2,
) -> list[ExtractedCandidate]:
    """
    Fetches repository README, SPDX open-source license, canonical paper URL,
    and downloads candidate diagram images from a GitHub official implementation repository.
    """
    owner, repo = repo_full_name.strip("/").split("/", 1)
    default_branch, readme_text, license_code, access_tier = _fetch_raw_readme_and_license(owner, repo)

    gh_url = f"https://github.com/{owner}/{repo}"
    paper_url = paper_url_override or extract_paper_url_from_readme(readme_text, gh_url)
    title = paper_title_override or repo

    paper = PaperMetadata(
        source_category=source_category,
        venue=venue,
        venue_year=venue_year,
        award_or_track=award_or_track,
        title=title,
        authors=[owner],
        external_id=f"github:{owner}/{repo}",
        paper_url=paper_url,
        github_url=gh_url,
        license_code=license_code,
        access_tier=access_tier,
    )

    repo_cache = cache_dir / f"gh_{owner}_{repo}"
    repo_cache.mkdir(parents=True, exist_ok=True)

    diagram_links = list_readme_diagram_urls(readme_text, owner, repo, default_branch)
    candidates: list[ExtractedCandidate] = []

    for idx, (alt_text, img_url) in enumerate(diagram_links):
        if len(candidates) >= max_figures:
            break
        ext = Path(img_url.split("?")[0]).suffix.lower()
        is_gh_asset = "github.com/" in img_url and "/assets/" in img_url
        if ext not in {".png", ".jpg", ".jpeg", ".webp"} and not is_gh_asset:
            continue
        try:
            img_bytes = http_get_bytes(img_url, headers={"User-Agent": "SciFigGalleryIngestor/0.1"}, timeout=45.0)
            tmp_path = repo_cache / f"fig_{idx + 1}_raw"
            tmp_path.write_bytes(img_bytes)
            with Image.open(tmp_path) as im:
                w, h = im.size
                fmt = (im.format or "PNG").lower()
            if fmt not in {"png", "jpeg", "jpg", "webp"}:
                tmp_path.unlink(missing_ok=True)
                continue
            real_ext = ".jpg" if fmt in {"jpeg", "jpg"} else f".{fmt}"
            local_img = repo_cache / f"fig_{idx + 1}{real_ext}"
            tmp_path.replace(local_img)
            # Skip tiny badges, narrow banners, or miniature icons
            if w < 480 or h < 180 or (w / max(1, h)) > 6.0:
                local_img.unlink(missing_ok=True)
                continue

            stem_hint = Path(img_url.split("?")[0]).stem
            caption = alt_text or f"Official diagram ({stem_hint}) from {owner}/{repo}"
            candidates.append(
                ExtractedCandidate(
                    paper=paper,
                    figure_label=f"Figure {len(candidates) + 1} ({stem_hint})",
                    caption=caption,
                    image_path=local_img,
                    figure_index=len(candidates) + 1,
                )
            )
        except Exception:  # noqa: BLE001
            continue

    return candidates
