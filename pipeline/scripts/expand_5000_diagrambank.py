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
DB_DIR.mkdir(parents=True, exist_ok=True)
IMG_OUT = DB_DIR / "extracted"
IMG_OUT.mkdir(parents=True, exist_ok=True)
MANIFEST_PATH = CACHE_DIR / "diagrambank_selected.json"

BASE_URL = "https://huggingface.co/datasets/ghzlmc/DiagramBank/resolve/main"

# Prestige-first Oral / Top-5% / Spotlight / TMLR Journal shards ordered by prestige & yield/MB
SHARDS = [
    ("data/ICLR_2026_accept_oral.tar.gz", "OpenReview/ICLR/figures/2026/accept_oral/", "ICLR 2026 Oral", "conference", "Oral"),
    ("data/TMLR_2026_accepted_by_tmlr.tar.gz", "OpenReview/TMLR/figures/2026/accepted_by_tmlr/", "TMLR 2026", "journal", "Accepted"),
    ("data/NeurIPS_2025_accept_oral.tar.gz", "OpenReview/NeurIPS/figures/2025/accept_oral/", "NeurIPS 2025 Oral", "conference", "Oral"),
    ("data/NeurIPS_2024_accept_oral.tar.gz", "OpenReview/NeurIPS/figures/2024/accept_oral/", "NeurIPS 2024 Oral", "conference", "Oral"),
    ("data/ICML_2025_icml_2025_oral.tar.gz", "OpenReview/ICML/figures/2025/icml_2025_oral/", "ICML 2025 Oral", "conference", "Oral"),
    ("data/ICML_2024_icml_2024_oral.tar.gz", "OpenReview/ICML/figures/2024/icml_2024_oral/", "ICML 2024 Oral", "conference", "Oral"),
    ("data/ICLR_2024_accept_oral.tar.gz", "OpenReview/ICLR/figures/2024/accept_oral/", "ICLR 2024 Oral", "conference", "Oral"),
    ("data/ICLR_2023_accept_notable_top_5.tar.gz", "OpenReview/ICLR/figures/2023/accept_notable_top_5/", "ICLR 2023 Top-5%", "conference", "Notable Top-5%"),
    ("data/ICLR_2025_accept_oral.tar.gz", "OpenReview/ICLR/figures/2025/accept_oral/", "ICLR 2025 Oral", "conference", "Oral"),
    ("data/ICML_2023_icml_2023_oralposter.tar.gz", "OpenReview/ICML/figures/2023/icml_2023_oralposter/", "ICML 2023 Oral", "conference", "Oral"),
    ("data/ICML_2024_icml_2024_spotlight.tar.gz", "OpenReview/ICML/figures/2024/icml_2024_spotlight/", "ICML 2024 Spotlight", "conference", "Spotlight"),
    ("data/ICML_2025_icml_2025_spotlightposter.tar.gz", "OpenReview/ICML/figures/2025/icml_2025_spotlightposter/", "ICML 2025 Spotlight", "conference", "Spotlight"),
    ("data/NeurIPS_2021_accept_spotlight.tar.gz", "OpenReview/NeurIPS/figures/2021/accept_spotlight/", "NeurIPS 2021 Spotlight", "conference", "Spotlight"),
    ("data/ICLR_2022_accept_spotlight.tar.gz", "OpenReview/ICLR/figures/2022/accept_spotlight/", "ICLR 2022 Spotlight", "conference", "Spotlight"),
    ("data/NeurIPS_2024_accept_spotlight.tar.gz", "OpenReview/NeurIPS/figures/2024/accept_spotlight/", "NeurIPS 2024 Spotlight", "conference", "Spotlight"),
    ("data/ICLR_2024_accept_spotlight.tar.gz", "OpenReview/ICLR/figures/2024/accept_spotlight/", "ICLR 2024 Spotlight", "conference", "Spotlight"),
    ("data/ICLR_2023_accept_notable_top_25.tar.gz", "OpenReview/ICLR/figures/2023/accept_notable_top_25/", "ICLR 2023 Top-25%", "conference", "Notable Top-25%"),
    ("data/ICLR_2025_accept_spotlight.tar.gz", "OpenReview/ICLR/figures/2025/accept_spotlight/", "ICLR 2025 Spotlight", "conference", "Spotlight"),
    ("data/NeurIPS_2025_accept_spotlight.tar.gz", "OpenReview/NeurIPS/figures/2025/accept_spotlight/", "NeurIPS 2025 Spotlight", "conference", "Spotlight"),
    ("data/TMLR_2023_accepted_by_tmlr.tar.gz", "OpenReview/TMLR/figures/2023/accepted_by_tmlr/", "TMLR 2023", "journal", "Accepted"),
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

# Stop downloading extra shards once we have plenty of high-scoring candidates (target 935 needed -> collect ~1080 so merge picks top 935)
ENOUGH_SELECTED = 1080


def _avg_score(scores: list | None) -> float:
    if not scores:
        return 6.5
    nums = [float(s) for s in scores if isinstance(s, (int, float))]
    return sum(nums) / len(nums) if nums else 6.5


def main() -> None:
    t0 = time.time()
    reg = DedupRegistry.from_index_file(EXISTING_INDEX_PATH)

    for mf in ("chutj_selected.json", "paperbanana_selected.json"):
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

    jsonl_path = DB_DIR / "data.jsonl"
    download_resumable(f"{BASE_URL}/data.jsonl", jsonl_path)

    prefix_to_shard = {pref: (srel, lbl, cat, awd) for srel, pref, lbl, cat, awd in SHARDS}
    shard_rows: dict[str, dict[str, dict]] = {srel: {} for srel, *_ in SHARDS}

    with open(jsonl_path, "r", encoding="utf-8") as f:
        for line in f:
            if not line.strip():
                continue
            try:
                row = json.loads(line)
            except Exception:
                continue
            if row.get("final_decision") != "keep" or not row.get("cascade_verified"):
                continue
            votes = int(row.get("cascade_diagram_votes") or 0)
            clip_conf = float(row.get("clip_confidence") or 0.0)
            # Require at least 2/3 VLM+CLIP diagram votes (and high CLIP confidence)
            if votes < 2 or clip_conf < 0.65:
                continue
            try:
                fnum = int(row.get("figure_number"))
            except Exception:
                continue
            if fnum < 1 or fnum > 5:
                continue

            fpath = str(row.get("figure_path") or "")
            matched_shard = None
            for pref, meta in prefix_to_shard.items():
                if fpath.startswith(pref):
                    matched_shard = meta
                    break
            if not matched_shard:
                continue

            cap = str(row.get("figure_caption") or "")
            if NEG_CAP_RE.search(cap):
                continue
            if fnum >= 4 and not POS_CAP_RE.search(cap):
                continue

            title = str(row.get("title") or "").strip()
            pid = str(row.get("platform_id") or "")
            if reg.is_metadata_dup(title=title, openreview_id=pid, external_id=f"diagrambank:{pid}:fig{fnum}"):
                continue

            srel, lbl, cat, awd = matched_shard
            row["_shard_cat"] = cat
            row["_shard_awd"] = awd
            row["_fnum"] = fnum
            row["_has_pos_cap"] = bool(POS_CAP_RE.search(cap))
            shard_rows[srel][fpath] = row

    total_cands = sum(len(v) for v in shard_rows.values())
    print(f"Indexed {total_cands} high-prestige non-dup schematic candidates across {len(SHARDS)} shards.", flush=True)

    selected: list[dict] = []
    stats = Counter()
    chosen_papers: set[str] = set()

    for srel, pref, lbl, cat, awd in SHARDS:
        if len(selected) >= ENOUGH_SELECTED:
            print(f"Reached {len(selected)} >= {ENOUGH_SELECTED} high-quality schematics; stopping extra downloads.", flush=True)
            break
        candidates_map = shard_rows[srel]
        if not candidates_map:
            continue

        tar_local = DB_DIR / Path(srel).name
        print(f"\n[{len(selected)}/{ENOUGH_SELECTED}] Ensuring shard {lbl} ({Path(srel).name}, {len(candidates_map)} cands)...", flush=True)
        download_resumable(f"{BASE_URL}/{srel}", tar_local)

        suffix_map: dict[str, dict] = {}
        for fpath, row in candidates_map.items():
            parts = fpath.split("/")
            suffix_map["/".join(parts[-2:])] = row

        paper_candidates: dict[str, list[tuple[float, dict, Path, str, int, int, int, int]]] = {}
        with tarfile.open(tar_local, "r:gz") as tf:
            for member in tf.getmembers():
                if not member.isfile():
                    continue
                m_parts = member.name.replace("\\", "/").split("/")
                if len(m_parts) < 2:
                    continue
                row = suffix_map.get("/".join(m_parts[-2:]))
                if not row:
                    continue
                pid = str(row.get("platform_id") or m_parts[-2])
                if pid in chosen_papers:
                    continue
                ext = Path(member.name).suffix.lower() or ".png"
                safe_name = f"{row['venue']}_{row['year']}_{pid}_fig{row['_fnum']}{ext}"
                out_path = IMG_OUT / safe_name
                if not out_path.exists() or out_path.stat().st_size < 1000:
                    src_f = tf.extractfile(member)
                    if src_f is None:
                        continue
                    out_path.write_bytes(src_f.read())

                ok, vscore, metrics = compute_visual_quality(out_path)
                if not ok:
                    stats[f"rej_{metrics.get('reason', 'visual').split('_')[0]}"] += 1
                    try:
                        out_path.unlink(missing_ok=True)
                    except Exception:
                        pass
                    continue
                if vscore < 66.0:
                    stats["rej_low_vscore"] += 1
                    try:
                        out_path.unlink(missing_ok=True)
                    except Exception:
                        pass
                    continue

                sha, dh, ph, w, h = compute_image_hashes(out_path)
                votes = int(row.get("cascade_diagram_votes") or 2)
                composite = (
                    vscore
                    + (6.0 if row["_fnum"] == 1 else (3.5 if row["_fnum"] == 2 else 0.0))
                    + (5.0 if row["_has_pos_cap"] else 0.0)
                    + (3.0 if votes == 3 else 0.0)
                    + (float(row.get("clip_confidence") or 0.8) * 5.0)
                    + min(4.0, max(0.0, (_avg_score(row.get("scores")) - 5.0)))
                )
                paper_candidates.setdefault(pid, []).append((composite, row, out_path, sha, dh, ph, w, h))

        shard_added = 0
        best_per_paper = []
        for pid, plist in paper_candidates.items():
            plist.sort(key=lambda x: x[0], reverse=True)
            best_per_paper.append(plist[0])
            for _, _, p_drop, *_ in plist[1:]:
                try:
                    p_drop.unlink(missing_ok=True)
                except Exception:
                    pass

        best_per_paper.sort(key=lambda x: x[0], reverse=True)
        for composite, row, out_path, sha, dh, ph, w, h in best_per_paper:
            title = str(row.get("title") or "").strip()
            pid = str(row.get("platform_id") or "")
            if reg.is_metadata_dup(title=title, openreview_id=pid):
                stats["dup_meta"] += 1
                continue
            vdup = reg.is_visual_dup(sha, dh, ph, threshold=6)
            if vdup:
                stats[vdup] += 1
                continue

            reg.register(
                title=title,
                openreview_id=pid,
                external_id=f"diagrambank:{pid}:fig{row['_fnum']}",
                sha256=sha,
                dhash=dh,
                phash=ph,
            )
            chosen_papers.add(pid)
            authors_raw = row.get("authors") or ""
            authors = [a.strip() for a in authors_raw.split(",") if a.strip()][:8] if isinstance(authors_raw, str) else list(authors_raw)[:8]
            kw_raw = row.get("keywords") or ""
            keywords = [k.strip() for k in kw_raw.split(",") if k.strip()][:4] if isinstance(kw_raw, str) else []

            selected.append({
                "source_channel": "diagrambank",
                "external_id": f"diagrambank:{pid}:fig{row['_fnum']}",
                "src_path": str(out_path),
                "source_category": row["_shard_cat"],
                "venue": str(row.get("venue") or "ICLR"),
                "venue_year": int(row.get("year") or 2025),
                "award_or_track": row["_shard_awd"],
                "paper_title": title,
                "paper_authors": authors,
                "paper_url": str(row.get("url") or f"https://openreview.net/forum?id={pid}"),
                "github_url": "https://github.com/csml-rpi/DiagramBank",
                "figure_label": f"Figure {row['_fnum']}",
                "caption": str(row.get("figure_caption") or f"Figure {row['_fnum']}: {title}")[:900],
                "keywords": keywords,
                "areas": str(row.get("areas") or ""),
                "tldr": str(row.get("tldr") or "")[:300],
                "avg_review_score": round(_avg_score(row.get("scores")), 2),
                "clip_confidence": round(float(row.get("clip_confidence") or 0.9), 4),
                "license_code": "CC-BY-4.0",
                "access_tier": "open_hd",
                "width": w,
                "height": h,
                "visual_score": round(composite, 2),
                "sha256": sha,
                "dhash": dh,
                "phash": ph,
            })
            stats["accepted"] += 1
            shard_added += 1

        print(f"  -> {lbl}: added {shard_added} crisp schematics (running total={len(selected)}, elapsed={time.time()-t0:.0f}s)", flush=True)
        MANIFEST_PATH.write_text(json.dumps(selected, ensure_ascii=False), encoding="utf-8")

    selected.sort(key=lambda x: x["visual_score"], reverse=True)
    MANIFEST_PATH.write_text(json.dumps(selected, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nDiagramBank curation done in {time.time() - t0:.1f}s: selected={len(selected)} | stats={dict(stats)}", flush=True)
    print("  By venue x year:", Counter((x["venue"], x["venue_year"]) for x in selected).most_common())
    print("  By source_category:", Counter(x["source_category"] for x in selected))


if __name__ == "__main__":
    main()
