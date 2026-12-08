from __future__ import annotations

import json
import re
import tarfile
import time
from collections import Counter
from pathlib import Path

from expand_5000_common import (
    CACHE_DIR,
    EXISTING_INDEX_PATH,
    DedupRegistry,
    compute_image_hashes,
    compute_visual_quality,
    download_resumable,
    extract_openreview_id,
)

DB_DIR = CACHE_DIR / "diagrambank"
IMG_OUT = DB_DIR / "extracted"
IMG_OUT.mkdir(parents=True, exist_ok=True)
BOOST_MANIFEST = CACHE_DIR / "diagrambank_boost_major.json"

BASE_URL = "https://huggingface.co/datasets/ghzlmc/DiagramBank/resolve/main"

# Only major >=100 conferences (NeurIPS / ICLR / ICML) high-prestige Spotlight shards
BOOST_SHARDS = [
    ("data/NeurIPS_2024_accept_spotlight.tar.gz", "OpenReview/NeurIPS/figures/2024/accept_spotlight/", "NeurIPS 2024 Spotlight", "Spotlight"),
    ("data/ICLR_2024_accept_spotlight.tar.gz", "OpenReview/ICLR/figures/2024/accept_spotlight/", "ICLR 2024 Spotlight", "Spotlight"),
    ("data/ICLR_2023_accept_notable_top_25.tar.gz", "OpenReview/ICLR/figures/2023/accept_notable_top_25/", "ICLR 2023 Top-25%", "Notable Top-25%"),
]

POS_CAP_RE = re.compile(
    r"\b(overview|framework|architecture|pipeline|workflow|flowchart|schematic|paradigm|"
    r"illustration|structure|system|diagram|model|method|mechanism|module|network|agent|process|design)\b",
    re.IGNORECASE,
)
NEG_CAP_RE = re.compile(
    r"\b(ablation|confusion\s+matrix|roc\s+curve|pr\s+curve|t-?sne|umap|convergence|"
    r"training\s+loss|learning\s+curve|accuracy\s+vs|hyper-?parameter|sensitivity|"
    r"histogram|box\s*plot|violin\s*plot|scatter\s*plot|bar\s*chart|eigenvalue|singular\s+value|"
    r"qualitative\s+(results|examples|samples|comparisons)|failure\s+cases|prompt\s+template|"
    r"appendix|supplementary)\b",
    re.IGNORECASE,
)

NEED_BOOST = 140


def _avg_score(scores: list | None) -> float:
    if not scores:
        return 6.5
    nums = [float(s) for s in scores if isinstance(s, (int, float))]
    return sum(nums) / len(nums) if nums else 6.5


def main() -> None:
    t0 = time.time()
    reg = DedupRegistry.from_index_file(EXISTING_INDEX_PATH)
    for mf in ("paperbanana_selected.json", "figurebench_selected.json", "diagrambank_selected.json"):
        p = CACHE_DIR / mf
        if p.exists():
            for item in json.loads(p.read_text(encoding="utf-8")):
                reg.register(
                    title=item.get("paper_title"),
                    openreview_id=extract_openreview_id(item.get("paper_url")),
                    external_id=item.get("external_id"),
                    sha256=item.get("sha256"),
                    dhash=item.get("dhash"),
                    phash=item.get("phash"),
                )

    jsonl_path = DB_DIR / "data.jsonl"
    prefix_to_shard = {pref: (srel, lbl, awd) for srel, pref, lbl, awd in BOOST_SHARDS}
    shard_rows: dict[str, dict[str, dict]] = {srel: {} for srel, *_ in BOOST_SHARDS}

    with open(jsonl_path, "r", encoding="utf-8") as f:
        for line in f:
            if not line.strip():
                continue
            row = json.loads(line)
            if row.get("final_decision") != "keep" or not row.get("cascade_verified"):
                continue
            if int(row.get("cascade_diagram_votes") or 0) < 2 or float(row.get("clip_confidence") or 0) < 0.65:
                continue
            try:
                fnum = int(row.get("figure_number"))
            except Exception:
                continue
            if fnum < 1 or fnum > 5:
                continue
            fpath = str(row.get("figure_path") or "")
            matched = None
            for pref, meta in prefix_to_shard.items():
                if fpath.startswith(pref):
                    matched = meta
                    break
            if not matched:
                continue
            cap = str(row.get("figure_caption") or "")
            if NEG_CAP_RE.search(cap):
                continue
            if fnum >= 4 and not POS_CAP_RE.search(cap):
                continue
            title = str(row.get("title") or "").strip()
            pid = str(row.get("platform_id") or "")
            if reg.is_metadata_dup(title=title, openreview_id=pid):
                continue
            srel, lbl, awd = matched
            row["_awd"] = awd
            row["_fnum"] = fnum
            row["_has_pos_cap"] = bool(POS_CAP_RE.search(cap))
            shard_rows[srel][fpath] = row

    selected: list[dict] = []
    chosen_papers: set[str] = set()
    stats = Counter()

    for srel, pref, lbl, awd in BOOST_SHARDS:
        if len(selected) >= NEED_BOOST:
            break
        cands = shard_rows[srel]
        if not cands:
            continue
        tar_local = DB_DIR / Path(srel).name
        print(f"[{len(selected)}/{NEED_BOOST}] Downloading {lbl} ({Path(srel).name}, {len(cands)} cands)...", flush=True)
        download_resumable(f"{BASE_URL}/{srel}", tar_local)

        suffix_map = {"/".join(fp.split("/")[-2:]): r for fp, r in cands.items()}
        paper_cands: dict[str, list] = {}
        with tarfile.open(tar_local, "r:gz") as tf:
            for m in tf.getmembers():
                if not m.isfile():
                    continue
                parts = m.name.replace("\\", "/").split("/")
                if len(parts) < 2:
                    continue
                row = suffix_map.get("/".join(parts[-2:]))
                if not row:
                    continue
                pid = str(row.get("platform_id") or parts[-2])
                if pid in chosen_papers:
                    continue
                ext = Path(m.name).suffix.lower() or ".png"
                out_path = IMG_OUT / f"{row['venue']}_{row['year']}_{pid}_fig{row['_fnum']}{ext}"
                if not out_path.exists() or out_path.stat().st_size < 1000:
                    src = tf.extractfile(m)
                    if src is None:
                        continue
                    out_path.write_bytes(src.read())
                ok, vscore, met = compute_visual_quality(out_path)
                if not ok or vscore < 66.0:
                    stats["rej_visual"] += 1
                    out_path.unlink(missing_ok=True)
                    continue
                sha, dh, ph, w, h = compute_image_hashes(out_path)
                comp = (
                    vscore
                    + (6.0 if row["_fnum"] == 1 else (3.5 if row["_fnum"] == 2 else 0.0))
                    + (5.0 if row["_has_pos_cap"] else 0.0)
                    + (3.0 if int(row.get("cascade_diagram_votes") or 2) == 3 else 0.0)
                    + (float(row.get("clip_confidence") or 0.8) * 5.0)
                )
                paper_cands.setdefault(pid, []).append((comp, row, out_path, sha, dh, ph, w, h))

        best_list = []
        for pid, plist in paper_cands.items():
            plist.sort(key=lambda x: x[0], reverse=True)
            best_list.append(plist[0])
            for _, _, p_drop, *_ in plist[1:]:
                p_drop.unlink(missing_ok=True)

        best_list.sort(key=lambda x: x[0], reverse=True)
        added_here = 0
        for comp, row, out_path, sha, dh, ph, w, h in best_list:
            title = str(row.get("title") or "").strip()
            pid = str(row.get("platform_id") or "")
            if reg.is_metadata_dup(title=title, openreview_id=pid):
                continue
            if reg.is_visual_dup(sha, dh, ph, threshold=6):
                stats["dup_visual"] += 1
                continue
            reg.register(title=title, openreview_id=pid, external_id=f"diagrambank:{pid}:fig{row['_fnum']}", sha256=sha, dhash=dh, phash=ph)
            chosen_papers.add(pid)
            authors_raw = row.get("authors") or ""
            authors = [a.strip() for a in authors_raw.split(",") if a.strip()][:8] if isinstance(authors_raw, str) else list(authors_raw)[:8]
            kw_raw = row.get("keywords") or ""
            keywords = [k.strip() for k in kw_raw.split(",") if k.strip()][:4] if isinstance(kw_raw, str) else []
            selected.append({
                "source_channel": "diagrambank",
                "external_id": f"diagrambank:{pid}:fig{row['_fnum']}",
                "src_path": str(out_path),
                "source_category": "conference",
                "venue": str(row.get("venue") or "ICLR"),
                "venue_year": int(row.get("year") or 2024),
                "award_or_track": row["_awd"],
                "paper_title": title,
                "paper_authors": authors,
                "paper_url": str(row.get("url") or f"https://openreview.net/forum?id={pid}"),
                "github_url": "https://github.com/csml-rpi/DiagramBank",
                "figure_label": f"Figure {row['_fnum']}",
                "caption": str(row.get("figure_caption") or f"Figure {row['_fnum']}: {title}")[:900],
                "keywords": keywords,
                "areas": str(row.get("areas") or ""),
                "license_code": "CC-BY-4.0",
                "access_tier": "open_hd",
                "width": w,
                "height": h,
                "visual_score": round(comp, 2),
                "sha256": sha,
                "dhash": dh,
                "phash": ph,
            })
            added_here += 1
        print(f"  -> {lbl}: added {added_here} crisp Spotlight schematics (total={len(selected)}, {time.time()-t0:.0f}s)", flush=True)
        BOOST_MANIFEST.write_text(json.dumps(selected, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"Boost done in {time.time()-t0:.1f}s: selected={len(selected)} | by venue={Counter(x['venue'] for x in selected)}", flush=True)


if __name__ == "__main__":
    main()
