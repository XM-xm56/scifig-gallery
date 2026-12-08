from __future__ import annotations

import concurrent.futures
import json
import re
import time
import urllib.parse
from collections import Counter
from pathlib import Path

import httpx

from expand_5000_common import (
    CACHE_DIR,
    EXISTING_INDEX_PATH,
    UA,
    DedupRegistry,
    compute_image_hashes,
    compute_visual_quality,
)

OUT_DIR = CACHE_DIR / "paperbanana"
OUT_DIR.mkdir(parents=True, exist_ok=True)
MANIFEST_PATH = CACHE_DIR / "paperbanana_selected.json"

BASE_URL = "https://huggingface.co/datasets/xqwu/MTPaperBananaBench/resolve/main"

CAT_TO_DOMAIN = {
    "vision_perception": ["CV & Representation", "Multimodal / VLM"],
    "agent_reasoning": ["Agent & Planning", "LLM & Reasoning"],
    "generative_learning": ["Diffusion & Generation", "Machine Learning"],
    "science_applications": ["Graph & Science", "AI for Science"],
    "nlp_language": ["LLM & Reasoning", "NLP"],
    "reinforcement_learning": ["Robotics & Embodied AI", "Reinforcement Learning"],
}


def _clean_title(raw_name: str) -> str:
    t = re.sub(r"\.pdf$", "", raw_name.strip(), flags=re.IGNORECASE)
    # Clean common filename-encoded LaTeX math tokens
    t = t.replace("$epsilon$", "ε").replace("$varepsilon$", "ε")
    t = re.sub(r"\$mathcal\{([^}]+)\}\$", r"\1", t)
    t = re.sub(r"\$texttt\{([^}]+)\}\$", r"\1", t)
    t = re.sub(r"\$([^$]+)\$", r"\1", t)
    t = re.sub(r"\s+", " ", t).strip()
    return t


def _download_one(row: dict) -> tuple[dict, Path | None, str | None]:
    rel = row.get("path_to_gt_image") or ""
    if not rel:
        return row, None, "no_path"
    rid = row["id"]
    dest = OUT_DIR / f"{rid}.jpg"
    if dest.exists() and dest.stat().st_size > 2000:
        return row, dest, None

    quoted = "/".join(urllib.parse.quote(part, safe="") for part in rel.split("/"))
    url = f"{BASE_URL}/{quoted}"
    for attempt in range(4):
        try:
            with httpx.Client(headers={"User-Agent": UA}, timeout=30.0, follow_redirects=True) as client:
                r = client.get(url)
                if r.status_code == 200 and len(r.content) > 2000:
                    dest.write_bytes(r.content)
                    return row, dest, None
                if r.status_code == 404:
                    return row, None, "http_404"
        except Exception as e:
            if attempt == 3:
                return row, None, str(e)
            time.sleep(1.5 * (attempt + 1))
    return row, None, "download_failed"


def main() -> None:
    t0 = time.time()
    reg = DedupRegistry.from_index_file(EXISTING_INDEX_PATH)

    # Also load Chutj hashes if already generated
    chutj_manifest = CACHE_DIR / "chutj_selected.json"
    if chutj_manifest.exists():
        for item in json.loads(chutj_manifest.read_text(encoding="utf-8")):
            reg.register(
                title=item.get("paper_title"),
                doi=item.get("doi"),
                external_id=item.get("external_id"),
                sha256=item.get("sha256"),
                dhash=item.get("dhash"),
                phash=item.get("phash"),
            )

    rows: list[dict] = []
    for split_file in ("ref.json", "test.json"):
        local_f = OUT_DIR / split_file
        if not local_f.exists():
            with httpx.Client(headers={"User-Agent": UA}, timeout=45.0, follow_redirects=True) as client:
                r = client.get(f"{BASE_URL}/{split_file}")
                r.raise_for_status()
                local_f.write_bytes(r.content)
        data = json.loads(local_f.read_text(encoding="utf-8"))
        rows.extend(data if isinstance(data, list) else list(data.values()))

    print(f"Loaded {len(rows)} PaperBananaBench curated methodology diagrams", flush=True)

    # Pre-filter metadata duplicates against existing 3512 catalog
    to_download: list[dict] = []
    meta_skipped = 0
    seen_local_titles: set[str] = set()
    for row in rows:
        info = row.get("additional_info") or {}
        raw_fn = info.get("file_name") or Path(row.get("path_to_gt_image", "")).stem.replace("_diagram", "")
        title = _clean_title(raw_fn)
        row["_clean_title"] = title
        if reg.is_metadata_dup(title=title, external_id=f"paperbanana:{row['id']}"):
            meta_skipped += 1
            continue
        nt = re.sub(r"[^a-z0-9]+", "", title.lower())
        if nt in seen_local_titles:
            meta_skipped += 1
            continue
        seen_local_titles.add(nt)
        to_download.append(row)

    print(f"After title dedup: {len(to_download)} to download ({meta_skipped} already in gallery)", flush=True)

    downloaded: list[tuple[dict, Path]] = []
    dl_err = 0
    with concurrent.futures.ThreadPoolExecutor(max_workers=16) as ex:
        for row, path, err in ex.map(_download_one, to_download):
            if path is not None:
                downloaded.append((row, path))
            else:
                dl_err += 1
    print(f"Downloaded {len(downloaded)}/{len(to_download)} (err={dl_err}) in {time.time() - t0:.1f}s", flush=True)

    selected: list[dict] = []
    stats = Counter()
    for row, path in downloaded:
        ok, vscore, metrics = compute_visual_quality(path)
        if not ok:
            stats[f"rej_{metrics.get('reason', 'visual')}"] += 1
            continue
        if vscore < 64.0:
            stats["rej_low_vscore"] += 1
            continue
        sha, dh, ph, w, h = compute_image_hashes(path)
        dup = reg.is_visual_dup(sha, dh, ph, threshold=6)
        if dup:
            stats[dup] += 1
            continue
        title = row["_clean_title"]
        reg.register(title=title, external_id=f"paperbanana:{row['id']}", sha256=sha, dhash=dh, phash=ph)

        caption = str(row.get("visual_intent") or f"Methodology diagram of {title}").strip()
        m_lbl = re.match(r"^(Fig(?:ure|\.)?\s*\d+)", caption, re.IGNORECASE)
        fig_label = f"{m_lbl.group(1)} (Methodology)" if m_lbl else "Figure 1 (Methodology)"
        cat = str(row.get("category") or "machine_learning")
        domains = CAT_TO_DOMAIN.get(cat, ["Machine Learning"])

        selected.append({
            "source_channel": "paperbanana_bench",
            "external_id": f"paperbanana:{row['id']}",
            "src_path": str(path),
            "source_category": "conference",
            "venue": "NeurIPS",
            "venue_year": 2025,
            "award_or_track": "PaperBanana Curated",
            "paper_title": title,
            "paper_authors": [],
            "paper_url": f"https://openreview.net/search?term={urllib.parse.quote(title[:90])}",
            "github_url": "https://github.com/dwzhu-pku/PaperBanana",
            "figure_label": fig_label,
            "caption": caption[:800],
            "pb_category": cat,
            "domains": domains,
            "license_code": "Apache-2.0 / CC-BY-4.0",
            "access_tier": "open_hd",
            "width": w,
            "height": h,
            "visual_score": vscore,
            "sha256": sha,
            "dhash": dh,
            "phash": ph,
        })
        stats["accepted"] += 1

    selected.sort(key=lambda x: x["visual_score"], reverse=True)
    MANIFEST_PATH.write_text(json.dumps(selected, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nPaperBanana curation done in {time.time() - t0:.1f}s: selected={len(selected)} | stats={dict(stats)}", flush=True)
    print("  By category:", Counter(x["pb_category"] for x in selected).most_common())


if __name__ == "__main__":
    main()
