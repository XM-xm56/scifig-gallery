from __future__ import annotations

import concurrent.futures
import json
import re
import time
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

OUT_DIR = CACHE_DIR / "chutj_journals"
OUT_DIR.mkdir(parents=True, exist_ok=True)
MANIFEST_PATH = CACHE_DIR / "chutj_selected.json"

PUBLIC_JSON_URL = "https://raw.githubusercontent.com/Chutj/sci-figure-gallery/main/data/gallery/public.json"

TIER_A_CATS = {
    "Schematics",
    "Flowcharts & research frameworks",
    "Paths & networks",
    "Sankey & chord diagrams",
}
TIER_B_CATS = {
    "Physical interpretation",
}
EXCLUDE_PRIMARY = {
    "Bar charts",
    "Scatter plots",
    "Histograms",
    "Error bars, intervals & forest plots",
    "Box, violin & raincloud plots",
    "Bubble plots",
    "Lines, curves & time series",
    "Density, ridgelines & cumulative distributions",
    "Heatmaps & matrices",
    "SHAP plots",
    "Model evaluation",
    "Composition charts",
    "Contours & response surfaces",
    "Polar plots",
}

TARGET_MAX = 240


def _pick_license(rights_obj: dict | str | None) -> tuple[str, str]:
    if isinstance(rights_obj, dict):
        lic = str(rights_obj.get("license") or rights_obj.get("spdx") or "CC BY 4.0").strip()
    else:
        lic = str(rights_obj or "CC BY 4.0").strip()
    up = lic.upper()
    if up.startswith("CC BY 4.0") or up == "CC-BY-4.0" or up == "CC0":
        return "CC-BY-4.0", "open_hd"
    return lic[:40], "restricted_preview"


def _download_one(rec: dict) -> tuple[dict, Path | None, str | None]:
    rid = rec["id"]
    url = rec.get("image") or rec.get("thumbnail")
    if not url:
        return rec, None, "no_url"
    ext = ".png" if url.lower().endswith(".png") else ".webp"
    dest = OUT_DIR / f"{rid}{ext}"
    if dest.exists() and dest.stat().st_size > 2000:
        return rec, dest, None

    for attempt in range(3):
        try:
            with httpx.Client(headers={"User-Agent": UA}, timeout=30.0, follow_redirects=True) as client:
                r = client.get(url)
                if r.status_code == 200 and len(r.content) > 2000:
                    dest.write_bytes(r.content)
                    return rec, dest, None
        except Exception as e:
            if attempt == 2:
                return rec, None, str(e)
            time.sleep(1.5 * (attempt + 1))
    return rec, None, "download_failed"


def main() -> None:
    t0 = time.time()
    reg = DedupRegistry.from_index_file(EXISTING_INDEX_PATH)

    raw_json_path = OUT_DIR / "public.json"
    if not raw_json_path.exists():
        with httpx.Client(headers={"User-Agent": UA}, timeout=30.0, follow_redirects=True) as client:
            r = client.get(PUBLIC_JSON_URL)
            r.raise_for_status()
            raw_json_path.write_bytes(r.content)
    recs = json.loads(raw_json_path.read_text(encoding="utf-8"))["records"]
    print(f"Loaded {len(recs)} reviewed SCI journal records from Chutj/sci-figure-gallery", flush=True)

    # Filter strictly to schematics, frameworks, flowcharts, paths/networks, Sankey, and clean physical-interpretation multi-panel figs
    candidates: list[tuple[int, dict]] = []
    for rec in recs:
        cats = set(rec.get("categories") or [])
        primary = str(rec.get("primary") or "")
        w = int(rec.get("width") or 0)
        h = int(rec.get("height") or 0)
        if w < 650 or h < 260:
            continue

        # Tier A: explicitly schematic / flowchart / framework / network / Sankey
        if primary in TIER_A_CATS or (cats & TIER_A_CATS):
            priority = 100 if primary in TIER_A_CATS else 85
            if "Multi-panel layouts" in cats:
                priority += 5
            if str(rec.get("journal")) in ("Nature", "Science", "Nature Communications", "Science Advances", "Nature Climate Change", "PNAS"):
                priority += 5
            candidates.append((priority, rec))
        # Tier B: Physical interpretation + Multi-panel (excluding plain charts)
        elif (cats & TIER_B_CATS) and primary not in EXCLUDE_PRIMARY:
            priority = 70
            if "Multi-panel layouts" in cats:
                priority += 5
            candidates.append((priority, rec))
        # Tier C: High-craft Nature/Science/PNAS conceptual maps with insets/multi-panel (capped later)
        elif primary == "Maps" and "Multi-panel layouts" in cats and "Map insets & close-ups" in cats and w >= 1200:
            if str(rec.get("journal")) in ("Nature", "Science", "Nature Communications", "Science Advances", "Nature Climate Change", "Nature Geoscience"):
                candidates.append((55, rec))

    # Sort highest priority & newest year first
    candidates.sort(key=lambda x: (x[0], int(x[1].get("year") or 0), int(x[1].get("width") or 0)), reverse=True)
    print(f"Qualified schematic/framework/conceptual journal candidates: {len(candidates)}", flush=True)

    # Pre-limit per paper (max 2 for Tier A, max 1 for Tier B/C)
    per_paper: Counter[str] = Counter()
    to_download: list[tuple[int, dict]] = []
    for prio, rec in candidates:
        doi = str(rec.get("doi") or rec.get("paper") or rec["id"])
        cap = 2 if prio >= 85 else 1
        if per_paper[doi] >= cap:
            continue
        if reg.is_metadata_dup(title=rec.get("paper"), doi=rec.get("doi"), external_id=f"chutj:{rec['id']}"):
            # Allow 2nd distinct schematic from SAME paper ONLY if it wasn't already in existing catalog
            continue
        per_paper[doi] += 1
        to_download.append((prio, rec))
        if len(to_download) >= TARGET_MAX + 60:
            break

    print(f"Downloading {len(to_download)} top-journal figures concurrently...", flush=True)
    downloaded: list[tuple[int, dict, Path]] = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=12) as ex:
        fut_map = {ex.submit(_download_one, rec): prio for prio, rec in to_download}
        for fut in concurrent.futures.as_completed(fut_map):
            prio = fut_map[fut]
            rec, path, err = fut.result()
            if path is not None:
                downloaded.append((prio, rec, path))
    print(f"Downloaded {len(downloaded)}/{len(to_download)} journal images in {time.time() - t0:.1f}s", flush=True)

    # Quality gate + 3-layer visual dedup
    downloaded.sort(key=lambda x: (x[0], int(x[1].get("year") or 0)), reverse=True)
    selected: list[dict] = []
    stats = Counter()
    for prio, rec, path in downloaded:
        is_map = str(rec.get("primary") or "") == "Maps"
        ok, vscore, metrics = compute_visual_quality(path, allow_colorful_maps=is_map)
        if not ok:
            stats[f"rej_{metrics.get('reason', 'visual')}"] += 1
            continue
        if vscore < 62.0:
            stats["rej_low_vscore"] += 1
            continue
        sha, dh, ph, w, h = compute_image_hashes(path)
        dup = reg.is_visual_dup(sha, dh, ph, threshold=6)
        if dup:
            stats[dup] += 1
            continue
        # Register visual hash only (we already capped per-paper above so 2 distinct schematics from one paper can pass)
        reg.register(sha256=sha, dhash=dh, phash=ph, external_id=f"chutj:{rec['id']}")

        lic_code, access_tier = _pick_license(rec.get("rights"))
        sections = rec.get("sections") or {}
        notes = []
        for k in ("Design ideas", "Color & encoding", "Figure content", "Layout"):
            val = sections.get(k)
            if isinstance(val, str) and len(val.strip()) > 20:
                notes.append(val.strip())
        selected.append({
            "source_channel": "chutj_sci_gallery",
            "external_id": f"chutj:{rec['id']}",
            "src_path": str(path),
            "source_category": "journal",
            "venue": str(rec.get("journal") or "Nature Communications"),
            "venue_year": int(rec.get("year") or 2025),
            "award_or_track": str(rec.get("primary") or "Featured"),
            "paper_title": str(rec.get("paper") or rec.get("title") or "").strip(),
            "paper_authors": [a.strip() for a in str(rec.get("author") or "").split(";") if a.strip()][:8],
            "paper_url": str(rec.get("source") or f"https://doi.org/{rec.get('doi')}"),
            "github_url": "https://github.com/Chutj/sci-figure-gallery",
            "doi": rec.get("doi"),
            "figure_label": str(rec.get("figure") or "Fig. 1"),
            "caption": f"{rec.get('figure', 'Fig. 1')}: {rec.get('title', '')}. {rec.get('paper', '')}".strip(),
            "primary_category": str(rec.get("primary") or ""),
            "categories": rec.get("categories") or [],
            "notes": notes,
            "license_code": lic_code,
            "access_tier": access_tier,
            "width": w,
            "height": h,
            "visual_score": vscore,
            "priority": prio,
            "sha256": sha,
            "dhash": dh,
            "phash": ph,
        })
        stats["accepted"] += 1
        if len(selected) >= TARGET_MAX:
            break

    MANIFEST_PATH.write_text(json.dumps(selected, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nChutj Journal curation done in {time.time() - t0:.1f}s: selected={len(selected)} | stats={dict(stats)}", flush=True)
    print("  By journal:", Counter(x["venue"] for x in selected).most_common())
    print("  By primary:", Counter(x["primary_category"] for x in selected).most_common())


if __name__ == "__main__":
    main()
