from __future__ import annotations

import collections
import concurrent.futures
import hashlib
import json
import os
import sys
import time
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT_DIR / "pipeline"))
sys.path.insert(0, str(ROOT_DIR / "pipeline" / "scripts"))

from expand_5000_common import CACHE_DIR, CATALOG_PATH, extract_openreview_id, norm_title  # noqa: E402
from expand_10k_diagrambank import BASE_5K_INDEX, MANIFEST_10K, FastDedupIndex  # noqa: E402
from expand_10k_merge_catalog import REPORT_10K, _process_one  # noqa: E402

MAJOR_KEEP = {"ICLR", "NeurIPS", "ICML", "TMLR", "CVPR", "ACL", "AAAI", "ICCV"}


def main() -> None:
    t0 = time.time()
    cat = json.loads(CATALOG_PATH.read_text(encoding="utf-8"))
    kept = [
        it for it in cat
        if it.get("source_category") == "math_modeling" or it.get("venue") in MAJOR_KEEP
    ]
    dropped = len(cat) - len(kept)
    need = 10000 - len(kept)
    print(f"Current catalog={len(cat)} | Dropped <100 venues={dropped} | Kept={len(kept)} | Need replacement={need}", flush=True)

    # Build fast dedup index from ALL kept 9,897 items + base_5k_index visual hashes
    reg = FastDedupIndex()
    idx_data = json.loads(BASE_5K_INDEX.read_text(encoding="utf-8"))
    reg.titles = set(idx_data["titles"])
    reg.openreview_ids = set(idx_data["openreview_ids"])
    reg.external_ids = set(idx_data["external_ids"])
    reg.sha256s = set(idx_data["sha256s"])
    reg._dhash_list = [int(x) for x in idx_data["dhashes"]]
    reg._phash_list = [int(x) for x in idx_data["phashes"]]
    for it in kept:
        reg.register(
            title=it.get("paper_title"),
            or_id=extract_openreview_id(it.get("paper_url")),
            ext_id=it.get("external_id"),
        )
    # Also register hashes of all db10k items already in kept
    cands = json.loads(MANIFEST_10K.read_text(encoding="utf-8"))
    kept_ext = {it.get("external_id") for it in kept}
    for c in cands:
        if c["external_id"] in kept_ext:
            reg.register(sha=c["sha256"], dhash=int(c["dhash"]), phash=int(c["phash"]))
    reg._sync_arrays()

    # Select top `need` unused high-scoring major-venue candidates
    unused = [c for c in cands if c["external_id"] not in kept_ext and c.get("venue") in MAJOR_KEEP]
    unused.sort(key=lambda x: x.get("visual_score", 0), reverse=True)

    to_add = []
    for item in unused:
        if len(to_add) >= need:
            break
        if not Path(item["src_path"]).exists():
            continue
        oid = extract_openreview_id(item.get("paper_url"))
        if reg.is_meta_dup(item.get("paper_title"), oid, item["external_id"]):
            continue
        if reg.is_visual_dup(item["sha256"], int(item["dhash"]), int(item["phash"]), threshold=6):
            continue
        reg.register(
            title=item.get("paper_title"),
            or_id=oid,
            ext_id=item["external_id"],
            sha=item["sha256"],
            dhash=int(item["dhash"]),
            phash=int(item["phash"]),
        )
        to_add.append(item)

    assert len(to_add) == need, f"Needed {need}, got {len(to_add)}"
    print(f"Encoding {len(to_add)} replacement WebP derivatives & palettes...", flush=True)

    # Use offset indices 9000+ so filenames never collide with existing v3_00000..v3_04897
    workers = min(12, max(2, os.cpu_count() or 4))
    new_recs = []
    with concurrent.futures.ProcessPoolExecutor(max_workers=workers) as ex:
        for rec in ex.map(_process_one, [(9000 + i, it) for i, it in enumerate(to_add)], chunksize=8):
            if rec is not None:
                new_recs.append(rec)

    assert len(new_recs) == need
    # Merge & sort nicely (keep hand-curated/math_modeling at front)
    hand = [it for it in kept if it.get("source_category") == "math_modeling" or not str(it.get("external_id", "")).startswith(("topconf:", "paperbanana:", "figurebench:", "diagrambank:", "db10k:"))]
    hand_ids = {it["id"] for it in hand}
    rest = [it for it in kept if it["id"] not in hand_ids] + new_recs
    rest.sort(key=lambda x: (x["quality_score"], x["venue_year"], x["created_at"]), reverse=True)
    final_catalog = hand + rest
    assert len(final_catalog) == 10000

    CATALOG_PATH.write_text(
        json.dumps(final_catalog, ensure_ascii=False, separators=(",", ":")) + "\n",
        encoding="utf-8",
    )

    # Full 10,000-item integrity + >=100 venue + zero-dup audit
    public_dir = ROOT_DIR / "web" / "public"
    ids, ext_ids, thumbs = set(), set(), set()
    missing = 0
    bad_schema = 0
    for it in final_catalog:
        ids.add(it["id"])
        ext_ids.add(it["external_id"])
        thumbs.add(it["thumb_url"])
        tp = public_dir / str(it["thumb_url"]).lstrip("/")
        if not tp.exists() or tp.stat().st_size < 400:
            missing += 1
        if it.get("hd_url"):
            hp = public_dir / str(it["hd_url"]).lstrip("/")
            if not hp.exists() or hp.stat().st_size < 400:
                missing += 1
        if not it.get("color_palette") or not (it.get("width", 0) > 0 and it.get("height", 0) > 0):
            bad_schema += 1

    under_100 = []
    for sc in ("journal", "conference"):
        vc = collections.Counter(x["venue"] for x in final_catalog if x["source_category"] == sc)
        for v, c in vc.items():
            if c < 100:
                under_100.append((sc, v, c))

    report = {
        "final_total": len(final_catalog),
        "unique_ids": len(ids),
        "unique_external_ids": len(ext_ids),
        "unique_thumb_urls": len(thumbs),
        "missing_files": missing,
        "bad_schema": bad_schema,
        "under_100_venues": under_100,
        "final_by_category": dict(collections.Counter(x["source_category"] for x in final_catalog)),
        "final_by_venue": collections.Counter(x["venue"] for x in final_catalog).most_common(),
        "final_by_figure_type": dict(collections.Counter(x["figure_type"] for x in final_catalog)),
        "final_by_year": sorted(collections.Counter(x["venue_year"] for x in final_catalog).items(), reverse=True),
        "catalog_size_mb": round(CATALOG_PATH.stat().st_size / (1024 * 1024), 2),
        "elapsed_sec": round(time.time() - t0, 1),
    }
    REPORT_10K.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2), flush=True)
    assert len(ids) == 10000 and len(ext_ids) == 10000 and len(thumbs) == 10000
    assert missing == 0 and bad_schema == 0 and len(under_100) == 0
    print("\nALL 10,000 CHECKS PASSED 100%!")


if __name__ == "__main__":
    main()
