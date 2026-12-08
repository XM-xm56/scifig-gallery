from __future__ import annotations

import concurrent.futures
import json
import re
import time
import urllib.parse
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path

import httpx
import pyarrow.parquet as pq

from expand_5000_common import (
    CACHE_DIR,
    EXISTING_INDEX_PATH,
    UA,
    DedupRegistry,
    compute_image_hashes,
    compute_visual_quality,
    extract_openreview_id,
)

FB_DIR = CACHE_DIR / "figurebench"
IMG_OUT = FB_DIR / "images"
IMG_OUT.mkdir(parents=True, exist_ok=True)
ARXIV_META_CACHE = FB_DIR / "arxiv_meta.json"
MANIFEST_PATH = CACHE_DIR / "figurebench_selected.json"

BASE_URL = "https://huggingface.co/datasets/WestlakeNLP/FigureBench/resolve/main"

# Parse top-tier venue & year from arXiv comment field
VENUE_PATTERNS: list[tuple[str, str, re.Pattern[str]]] = [
    ("Nature Communications", "journal", re.compile(r"\bNature\s+Communications\b", re.I)),
    ("Nature Machine Intelligence", "journal", re.compile(r"\bNature\s+Machine\s+Intelligence\b", re.I)),
    ("Nature Methods", "journal", re.compile(r"\bNature\s+Methods\b", re.I)),
    ("Nature Medicine", "journal", re.compile(r"\bNature\s+Medicine\b", re.I)),
    ("Science Advances", "journal", re.compile(r"\bScience\s+Advances\b", re.I)),
    ("IEEE TPAMI", "journal", re.compile(r"\b(IEEE\s+)?T-?PAMI\b|Pattern\s+Analysis\s+and\s+Machine\s+Intelligence", re.I)),
    ("IEEE TIP", "journal", re.compile(r"\bIEEE\s+T-?IP\b|Transactions\s+on\s+Image\s+Processing", re.I)),
    ("IEEE TMI", "journal", re.compile(r"\bIEEE\s+T-?MI\b|Transactions\s+on\s+Medical\s+Imaging", re.I)),
    ("IEEE TNNLS", "journal", re.compile(r"\bIEEE\s+T-?NNLS\b", re.I)),
    ("IEEE TGRS", "journal", re.compile(r"\bIEEE\s+T-?GRS\b", re.I)),
    ("IEEE TVCG", "journal", re.compile(r"\bIEEE\s+T-?VCG\b", re.I)),
    ("IJCV", "journal", re.compile(r"\bIJCV\b|International\s+Journal\s+of\s+Computer\s+Vision", re.I)),
    ("TMLR", "journal", re.compile(r"\bTMLR\b", re.I)),
    ("CVPR", "conference", re.compile(r"\bCVPR\b", re.I)),
    ("ICCV", "conference", re.compile(r"\bICCV\b", re.I)),
    ("ECCV", "conference", re.compile(r"\bECCV\b", re.I)),
    ("NeurIPS", "conference", re.compile(r"\bNeurIPS\b|\bNIPS\b", re.I)),
    ("ICLR", "conference", re.compile(r"\bICLR\b", re.I)),
    ("ICML", "conference", re.compile(r"\bICML\b", re.I)),
    ("ACL", "conference", re.compile(r"\bACL\b(?!\s*Workshop)", re.I)),
    ("EMNLP", "conference", re.compile(r"\bEMNLP\b", re.I)),
    ("NAACL", "conference", re.compile(r"\bNAACL\b", re.I)),
    ("AAAI", "conference", re.compile(r"\bAAAI\b", re.I)),
    ("IJCAI", "conference", re.compile(r"\bIJCAI\b", re.I)),
    ("SIGGRAPH", "conference", re.compile(r"\bSIGGRAPH\b", re.I)),
    ("ACM MM", "conference", re.compile(r"\bACM\s*MM\b", re.I)),
    ("KDD", "conference", re.compile(r"\b(SIG)?KDD\b", re.I)),
    ("WWW", "conference", re.compile(r"\bWWW\b|TheWebConf", re.I)),
    ("MICCAI", "conference", re.compile(r"\bMICCAI\b", re.I)),
    ("ICRA", "conference", re.compile(r"\bICRA\b", re.I)),
    ("IROS", "conference", re.compile(r"\bIROS\b", re.I)),
    ("CoRL", "conference", re.compile(r"\bCoRL\b", re.I)),
    ("RSS", "conference", re.compile(r"\bRSS\b", re.I)),
    ("WACV", "conference", re.compile(r"\bWACV\b", re.I)),
    ("COLING", "conference", re.compile(r"\bCOLING\b", re.I)),
]

AWARD_RE = re.compile(r"\b(best\s+paper|oral|spotlight|highlight|honorable\s+mention)\b", re.I)

TARGET_MAX = 750


def _parse_venue(comment: str, default_year: int) -> tuple[str | None, str | None, int, str | None]:
    if not comment:
        return None, None, default_year, None
    # Skip explicitly rejected / workshop-only unless major
    if re.search(r"\b(workshop|withdrawn|rejected)\b", comment, re.I) and not re.search(r"\b(main|oral|spotlight|highlight)\b", comment, re.I):
        return None, None, default_year, None
    for vname, cat, pat in VENUE_PATTERNS:
        if pat.search(comment):
            ym = re.search(r"(202[1-6])", comment)
            yr = int(ym.group(1)) if ym else default_year
            am = AWARD_RE.search(comment)
            awd = am.group(1).title() if am else None
            return vname, cat, yr, awd
    return None, None, default_year, None


def _extract_caption_from_msg(user_text: str) -> str:
    m = re.search(r"\\caption\{(.*?)\}\s*(?:\\label|\\end)", user_text, re.S)
    if not m:
        m = re.search(r"\\caption\{([^\}]{15,600})\}", user_text, re.S)
    if not m:
        return ""
    cap = m.group(1)
    cap = re.sub(r"\\[a-zA-Z]+\*?\{([^}]*)\}", r"\1", cap)
    cap = re.sub(r"\\[a-zA-Z]+", " ", cap)
    cap = re.sub(r"[{}]", "", cap)
    return re.sub(r"\s+", " ", cap).strip()[:700]


def _fetch_arxiv_batch(ids: list[str]) -> dict[str, dict]:
    """Query official arXiv Atom API in batches of 75 IDs."""
    meta: dict[str, dict] = {}
    if ARXIV_META_CACHE.exists():
        try:
            meta = json.loads(ARXIV_META_CACHE.read_text(encoding="utf-8"))
        except Exception:
            meta = {}

    missing = [aid for aid in ids if aid not in meta]
    if not missing:
        return meta

    ns = {
        "atom": "http://www.w3.org/2005/Atom",
        "arxiv": "http://arxiv.org/schemas/atom",
    }
    print(f"Fetching arXiv metadata for {len(missing)} papers in batches of 75...", flush=True)
    with httpx.Client(headers={"User-Agent": UA}, timeout=35.0, follow_redirects=True) as client:
        for i in range(0, len(missing), 75):
            chunk = missing[i : i + 75]
            url = f"https://export.arxiv.org/api/query?id_list={','.join(chunk)}&max_results={len(chunk)}"
            for attempt in range(4):
                try:
                    r = client.get(url)
                    if r.status_code == 200 and "<entry>" in r.text:
                        root = ET.fromstring(r.text)
                        for entry in root.findall("atom:entry", ns):
                            id_url = (entry.findtext("atom:id", "", ns) or "").strip()
                            m_id = re.search(r"/abs/(\d{4}\.\d{4,5})", id_url)
                            if not m_id:
                                continue
                            aid = m_id.group(1)
                            title = re.sub(r"\s+", " ", (entry.findtext("atom:title", "", ns) or "")).strip()
                            comment = re.sub(r"\s+", " ", (entry.findtext("arxiv:comment", "", ns) or "")).strip()
                            published = (entry.findtext("atom:published", "", ns) or "")[:4]
                            authors = [
                                (a.findtext("atom:name", "", ns) or "").strip()
                                for a in entry.findall("atom:author", ns)
                            ]
                            prim_el = entry.find("arxiv:primary_category", ns)
                            prim_cat = prim_el.attrib.get("term", "") if prim_el is not None else ""
                            meta[aid] = {
                                "title": title,
                                "comment": comment,
                                "year": int(published) if published.isdigit() else int("20" + aid[:2]),
                                "authors": [a for a in authors if a][:8],
                                "primary_cat": prim_cat,
                            }
                        break
                except Exception as e:
                    if attempt == 3:
                        print(f"  arXiv batch {i} failed: {e}", flush=True)
                    time.sleep(2.0 * (attempt + 1))
            if (i // 75 + 1) % 5 == 0 or i + 75 >= len(missing):
                ARXIV_META_CACHE.write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
                print(f"  Fetched arXiv metadata: {min(i + 75, len(missing))}/{len(missing)}", flush=True)
            time.sleep(0.5)
    ARXIV_META_CACHE.write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
    return meta


def _download_one(cand: dict) -> tuple[dict, Path | None, str | None]:
    rel = cand["hf_path"]
    safe_name = rel.replace("/", "__")
    dest = IMG_OUT / safe_name
    if dest.exists() and dest.stat().st_size > 2000:
        return cand, dest, None
    quoted = "/".join(urllib.parse.quote(p, safe="") for p in rel.split("/"))
    url = f"{BASE_URL}/{quoted}"
    for attempt in range(4):
        try:
            with httpx.Client(headers={"User-Agent": UA}, timeout=30.0, follow_redirects=True) as client:
                r = client.get(url)
                if r.status_code == 200 and len(r.content) > 2000:
                    dest.write_bytes(r.content)
                    return cand, dest, None
                if r.status_code == 404:
                    return cand, None, "404"
        except Exception as e:
            if attempt == 3:
                return cand, None, str(e)
            time.sleep(1.5 * (attempt + 1))
    return cand, None, "failed"


def main() -> None:
    t0 = time.time()
    reg = DedupRegistry.from_index_file(EXISTING_INDEX_PATH)
    for mf in ("chutj_selected.json", "paperbanana_selected.json", "diagrambank_selected.json"):
        p = CACHE_DIR / mf
        if p.exists():
            for item in json.loads(p.read_text(encoding="utf-8")):
                reg.register(
                    title=item.get("paper_title"),
                    doi=item.get("doi"),
                    openreview_id=extract_openreview_id(item.get("paper_url")),
                    external_id=item.get("external_id"),
                    sha256=item.get("sha256"),
                    dhash=item.get("dhash"),
                    phash=item.get("phash"),
                )

    tbl = pq.read_table(FB_DIR / "dev.parquet")
    imgs_col = tbl["images"].to_pylist()
    msgs_col = tbl["messages"].to_pylist()

    # Strictly keep ONLY rows where assistant explicitly labeled 'yes' (the most important method illustration!)
    yes_rows: list[dict] = []
    seen_aid: set[str] = set()
    for im_list, msgs in zip(imgs_col, msgs_col):
        if not im_list or not msgs:
            continue
        ans = ""
        user_txt = ""
        for m in msgs:
            if m.get("role") == "assistant":
                ans = str(m.get("content") or "").strip().lower()
            elif m.get("role") == "user":
                user_txt = str(m.get("content") or "")
        if not ans.startswith("yes"):
            continue
        rel = im_list[0]
        m_id = re.search(r"images/(\d{4}\.\d{4,5})/", rel)
        if not m_id:
            continue
        aid = m_id.group(1)
        if aid in seen_aid:
            continue
        seen_aid.add(aid)
        yes_rows.append({
            "arxiv_id": aid,
            "hf_path": rel,
            "caption": _extract_caption_from_msg(user_txt),
        })

    print(f"FigureBench dev 'yes' core-method illustrations: {len(yes_rows)}", flush=True)
    arxiv_meta = _fetch_arxiv_batch([r["arxiv_id"] for r in yes_rows])

    # Strictly keep ONLY officially accepted top-venue (Journal / Top Conference) papers!
    venue_candidates: list[dict] = []
    skipped_no_venue = 0
    skipped_dup = 0
    for r in yes_rows:
        aid = r["arxiv_id"]
        info = arxiv_meta.get(aid)
        if not info or not info.get("title"):
            skipped_no_venue += 1
            continue
        vname, cat, yr, awd = _parse_venue(info.get("comment", ""), int(info.get("year", 2024)))
        if not vname:
            skipped_no_venue += 1
            continue
        title = info["title"]
        if reg.is_metadata_dup(title=title, external_id=f"arxiv:{aid}"):
            skipped_dup += 1
            continue

        # Boost under-represented venues in our gallery (Journals, ECCV, ICCV, EMNLP, SIGGRAPH, MICCAI, Robotics)
        prio = 100 if cat == "journal" else (95 if vname in ("ECCV", "ICCV", "EMNLP", "NAACL", "SIGGRAPH", "MICCAI", "ICRA", "CoRL", "RSS") else 80)
        if awd:
            prio += 15
        if yr >= 2024:
            prio += 5
        venue_candidates.append({
            **r,
            "paper_title": title,
            "paper_authors": info.get("authors") or [],
            "venue": vname,
            "source_category": cat,
            "venue_year": yr,
            "award_or_track": awd,
            "primary_cat": info.get("primary_cat", ""),
            "priority": prio,
        })

    venue_candidates.sort(key=lambda x: (x["priority"], x["venue_year"]), reverse=True)
    print(
        f"Verified top-venue non-dup candidates: {len(venue_candidates)} "
        f"(skipped_no_venue={skipped_no_venue}, skipped_title_dup={skipped_dup})",
        flush=True,
    )
    print("  Venue preview:", Counter(x["venue"] for x in venue_candidates).most_common(20), flush=True)

    # Download concurrently (up to TARGET_MAX + 250 buffer for strict visual quality filtering)
    to_dl = venue_candidates[: TARGET_MAX + 280]
    print(f"Downloading {len(to_dl)} original high-res PNGs concurrently...", flush=True)
    downloaded: list[tuple[dict, Path]] = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=14) as ex:
        for cand, path, err in ex.map(_download_one, to_dl):
            if path is not None:
                downloaded.append((cand, path))
    print(f"Downloaded {len(downloaded)}/{len(to_dl)} PNGs in {time.time() - t0:.1f}s", flush=True)

    # Strict visual quality gate + 3-layer visual dedup
    selected: list[dict] = []
    stats = Counter()
    for cand, path in downloaded:
        ok, vscore, metrics = compute_visual_quality(path)
        if not ok:
            stats[f"rej_{metrics.get('reason', 'visual').split('_')[0]}"] += 1
            continue
        if vscore < 68.0:
            stats["rej_low_vscore"] += 1
            continue
        sha, dh, ph, w, h = compute_image_hashes(path)
        vdup = reg.is_visual_dup(sha, dh, ph, threshold=6)
        if vdup:
            stats[vdup] += 1
            continue

        aid = cand["arxiv_id"]
        reg.register(
            title=cand["paper_title"],
            external_id=f"figurebench:{aid}",
            sha256=sha,
            dhash=dh,
            phash=ph,
        )
        caption = cand["caption"] or f"Core method architecture overview of {cand['paper_title']}."
        selected.append({
            "source_channel": "figurebench",
            "external_id": f"figurebench:{aid}",
            "src_path": str(path),
            "source_category": cand["source_category"],
            "venue": cand["venue"],
            "venue_year": cand["venue_year"],
            "award_or_track": cand["award_or_track"],
            "paper_title": cand["paper_title"],
            "paper_authors": cand["paper_authors"],
            "paper_url": f"https://arxiv.org/abs/{aid}",
            "github_url": "https://github.com/ResearAI/AutoFigure",
            "figure_label": "Figure 1 (Method Overview)",
            "caption": caption,
            "license_code": "CC-BY-4.0",
            "access_tier": "open_hd",
            "width": w,
            "height": h,
            "visual_score": round(vscore + (5.0 if cand["award_or_track"] else 0.0), 2),
            "priority": cand["priority"],
            "sha256": sha,
            "dhash": dh,
            "phash": ph,
        })
        stats["accepted"] += 1
        if len(selected) >= TARGET_MAX:
            break

    selected.sort(key=lambda x: (x["priority"], x["visual_score"]), reverse=True)
    MANIFEST_PATH.write_text(json.dumps(selected, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nFigureBench curation done in {time.time() - t0:.1f}s: selected={len(selected)} | stats={dict(stats)}", flush=True)
    print("  By venue:", Counter(x["venue"] for x in selected).most_common(20))
    print("  By source_category:", Counter(x["source_category"] for x in selected))


if __name__ == "__main__":
    main()
