from __future__ import annotations

import concurrent.futures
import json
import os
import queue
import re
import tarfile
import threading
import time
from collections import Counter
from pathlib import Path

import numpy as np

from expand_5000_common import (
    CACHE_DIR,
    CATALOG_PATH,
    compute_image_hashes,
    compute_visual_quality,
    download_resumable,
    extract_openreview_id,
    norm_title,
)

DB_DIR = CACHE_DIR / "diagrambank"
DB_DIR.mkdir(parents=True, exist_ok=True)
IMG_OUT = CACHE_DIR / "expand_10k_imgs"
IMG_OUT.mkdir(parents=True, exist_ok=True)
BASE_5K_INDEX = CACHE_DIR / "base_5k_index.json"
MANIFEST_10K = CACHE_DIR / "expand_10k_selected.json"
DONE_SHARDS_PATH = CACHE_DIR / "expand_10k_done_shards.json"

BASE_URL = "https://huggingface.co/datasets/ghzlmc/DiagramBank/resolve/main"

# Ordered strictly NEWEST YEARS FIRST (2026 -> 2025 -> 2024 -> 2023 -> 2022 -> ...)
# (tar_rel_path, figure_path_prefix, label, source_category, award_or_track, is_high_tier, delete_tar_after)
SHARDS_10K: list[tuple[str, str, str, str, str, bool, bool]] = [
    # --- 2026 ---
    ("data/TMLR_2026_accepted_by_tmlr.tar.gz", "OpenReview/TMLR/figures/2026/accepted_by_tmlr/", "TMLR 2026", "journal", "Accepted", True, False),
    ("data/ICLR_2026_accept_poster.tar.gz", "OpenReview/ICLR/figures/2026/accept_poster/", "ICLR 2026", "conference", "Poster", False, True),

    # --- 2025 ---
    ("data/NeurIPS_2025_accept_spotlight.tar.gz", "OpenReview/NeurIPS/figures/2025/accept_spotlight/", "NeurIPS 2025 Spotlight", "conference", "Spotlight", True, True),
    ("data/ICLR_2025_accept_spotlight.tar.gz", "OpenReview/ICLR/figures/2025/accept_spotlight/", "ICLR 2025 Spotlight", "conference", "Spotlight", True, True),
    ("data/TMLR_2025_accepted_by_tmlr.tar.gz", "OpenReview/TMLR/figures/2025/accepted_by_tmlr/", "TMLR 2025", "journal", "Accepted", True, True),
    ("data/ICML_2025_icml_2025_poster.tar.gz", "OpenReview/ICML/figures/2025/icml_2025_poster/", "ICML 2025", "conference", "Poster", False, True),
    ("data/ICLR_2025_accept_poster.tar.gz", "OpenReview/ICLR/figures/2025/accept_poster/", "ICLR 2025", "conference", "Poster", False, True),
    ("data/NeurIPS_2025_accept_poster.tar.gz", "OpenReview/NeurIPS/figures/2025/accept_poster/", "NeurIPS 2025", "conference", "Poster", False, True),

    # --- 2024 ---
    ("data/TMLR_2024_accepted_by_tmlr.tar.gz", "OpenReview/TMLR/figures/2024/accepted_by_tmlr/", "TMLR 2024", "journal", "Accepted", True, True),
    ("data/ICLR_2024_accept_poster.tar.gz", "OpenReview/ICLR/figures/2024/accept_poster/", "ICLR 2024", "conference", "Poster", False, True),
    ("data/ICML_2024_icml_2024_poster.tar.gz", "OpenReview/ICML/figures/2024/icml_2024_poster/", "ICML 2024", "conference", "Poster", False, True),
    ("data/NeurIPS_2024_accept_poster.tar.gz", "OpenReview/NeurIPS/figures/2024/accept_poster/", "NeurIPS 2024", "conference", "Poster", False, True),

    # --- 2023 ---
    ("data/ICLR_2023_accept_notable_top_25.tar.gz", "OpenReview/ICLR/figures/2023/accept_notable_top_25/", "ICLR 2023 Top-25%", "conference", "Notable Top-25%", True, True),
    ("data/TMLR_2023_accepted_by_tmlr.tar.gz", "OpenReview/TMLR/figures/2023/accepted_by_tmlr/", "TMLR 2023", "journal", "Accepted", True, True),
    ("data/ICLR_2023_accept_poster.tar.gz", "OpenReview/ICLR/figures/2023/accept_poster/", "ICLR 2023", "conference", "Poster", False, True),
    ("data/ICML_2023_icml_2023_poster.tar.gz", "OpenReview/ICML/figures/2023/icml_2023_poster/", "ICML 2023", "conference", "Poster", False, True),

    # --- 2022 & Earlier (fallback only if needed) ---
    ("data/NeurIPS_2022_accept.tar.gz", "OpenReview/NeurIPS/figures/2022/accept/", "NeurIPS 2022", "conference", "Accepted", False, True),
    ("data/TMLR_2022_accepted_by_tmlr.tar.gz", "OpenReview/TMLR/figures/2022/accepted_by_tmlr/", "TMLR 2022", "journal", "Accepted", True, True),
    ("data/ICLR_2022_accept_oral.tar.gz", "OpenReview/ICLR/figures/2022/accept_oral/", "ICLR 2022 Oral", "conference", "Oral", True, True),
    ("data/ICLR_2022_accept_spotlight.tar.gz", "OpenReview/ICLR/figures/2022/accept_spotlight/", "ICLR 2022 Spotlight", "conference", "Spotlight", True, True),
    ("data/ICLR_2022_accept_poster.tar.gz", "OpenReview/ICLR/figures/2022/accept_poster/", "ICLR 2022", "conference", "Poster", False, True),
    ("data/NeurIPS_2021_accept_oral.tar.gz", "OpenReview/NeurIPS/figures/2021/accept_oral/", "NeurIPS 2021 Oral", "conference", "Oral", True, True),
    ("data/NeurIPS_2021_accept_spotlight.tar.gz", "OpenReview/NeurIPS/figures/2021/accept_spotlight/", "NeurIPS 2021 Spotlight", "conference", "Spotlight", True, True),
    ("data/NeurIPS_2021_accept_poster.tar.gz", "OpenReview/NeurIPS/figures/2021/accept_poster/", "NeurIPS 2021", "conference", "Poster", False, True),
    ("data/ICLR_2021_accept_oral.tar.gz", "OpenReview/ICLR/figures/2021/accept_oral/", "ICLR 2021 Oral", "conference", "Oral", True, True),
    ("data/ICLR_2021_accept_spotlight.tar.gz", "OpenReview/ICLR/figures/2021/accept_spotlight/", "ICLR 2021 Spotlight", "conference", "Spotlight", True, True),
    ("data/ICLR_2021_accept_poster.tar.gz", "OpenReview/ICLR/figures/2021/accept_poster/", "ICLR 2021", "conference", "Poster", False, True),
    ("data/ICLR_2020_accept_talk.tar.gz", "OpenReview/ICLR/figures/2020/accept_talk/", "ICLR 2020 Oral", "conference", "Oral", True, True),
    ("data/ICLR_2020_accept_spotlight.tar.gz", "OpenReview/ICLR/figures/2020/accept_spotlight/", "ICLR 2020 Spotlight", "conference", "Spotlight", True, True),
    ("data/ICLR_2020_accept_poster.tar.gz", "OpenReview/ICLR/figures/2020/accept_poster/", "ICLR 2020", "conference", "Poster", False, True),
    ("data/ICLR_2019_accept_oral.tar.gz", "OpenReview/ICLR/figures/2019/accept_oral/", "ICLR 2019 Oral", "conference", "Oral", True, True),
    ("data/ICLR_2019_accept_poster.tar.gz", "OpenReview/ICLR/figures/2019/accept_poster/", "ICLR 2019", "conference", "Poster", False, True),
    ("data/ICLR_2018_accept_oral.tar.gz", "OpenReview/ICLR/figures/2018/accept_oral/", "ICLR 2018 Oral", "conference", "Oral", True, True),
    ("data/ICLR_2018_accept_poster.tar.gz", "OpenReview/ICLR/figures/2018/accept_poster/", "ICLR 2018", "conference", "Poster", False, True),
    ("data/ICLR_2017_accept_oral.tar.gz", "OpenReview/ICLR/figures/2017/accept_oral/", "ICLR 2017 Oral", "conference", "Oral", True, True),
    ("data/ICLR_2017_accept_poster.tar.gz", "OpenReview/ICLR/figures/2017/accept_poster/", "ICLR 2017", "conference", "Poster", False, True),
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

# Collect ~5,250 top-scoring crisp candidates -> final merge takes top 5,000 exact!
TARGET_CANDS = 5250

# Precompute byte popcount table for ultra-fast vectorized 64-bit Hamming distance
_POP8 = np.array([bin(i).count("1") for i in range(256)], dtype=np.uint8)


class FastDedupIndex:
    """Vectorized 3-layer dedup (Title + OpenReview ID + SHA256 + NumPy vectorized 64-bit dHash/pHash)."""

    def __init__(self) -> None:
        self.titles: set[str] = set()
        self.openreview_ids: set[str] = set()
        self.external_ids: set[str] = set()
        self.sha256s: set[str] = set()
        self._dhash_list: list[int] = []
        self._phash_list: list[int] = []
        self._dhash_arr = np.empty((0,), dtype=np.uint64)
        self._phash_arr = np.empty((0,), dtype=np.uint64)
        self._dirty = False

    def _sync_arrays(self) -> None:
        if self._dirty:
            self._dhash_arr = np.array(self._dhash_list, dtype=np.uint64)
            self._phash_arr = np.array(self._phash_list, dtype=np.uint64)
            self._dirty = False

    def is_meta_dup(self, title: str | None, or_id: str | None, ext_id: str | None = None) -> bool:
        nt = norm_title(title)
        if nt and len(nt) >= 12 and nt in self.titles:
            return True
        if or_id and or_id in self.openreview_ids:
            return True
        if ext_id and ext_id in self.external_ids:
            return True
        return False

    def is_visual_dup(self, sha: str, dhash: int, phash: int, threshold: int = 6) -> bool:
        if sha in self.sha256s:
            return True
        self._sync_arrays()
        if len(self._dhash_arr) == 0:
            return False
        # Fast vectorized popcount on uint64 -> view as uint8 (N, 8)
        x_d = np.bitwise_xor(self._dhash_arr, np.uint64(dhash)).view(np.uint8).reshape(-1, 8)
        if int(_POP8[x_d].sum(axis=1).min()) <= threshold:
            return True
        x_p = np.bitwise_xor(self._phash_arr, np.uint64(phash)).view(np.uint8).reshape(-1, 8)
        if int(_POP8[x_p].sum(axis=1).min()) <= threshold:
            return True
        return False

    def register(
        self,
        title: str | None = None,
        or_id: str | None = None,
        ext_id: str | None = None,
        sha: str | None = None,
        dhash: int | None = None,
        phash: int | None = None,
    ) -> None:
        nt = norm_title(title)
        if nt and len(nt) >= 12:
            self.titles.add(nt)
        if or_id:
            self.openreview_ids.add(or_id)
        if ext_id:
            self.external_ids.add(ext_id)
        if sha:
            self.sha256s.add(sha)
        if dhash is not None:
            self._dhash_list.append(int(dhash))
            self._dirty = True
        if phash is not None:
            self._phash_list.append(int(phash))
            self._dirty = True


def _hash_one_file(path_str: str) -> tuple[str, int, int] | None:
    p = Path(path_str)
    if not p.exists():
        return None
    try:
        sha, dh, ph, _, _ = compute_image_hashes(p)
        return sha, dh, ph
    except Exception:
        return None


def build_base_5k_index() -> FastDedupIndex:
    """Build or load dedup fingerprint index covering ALL 5,000 items currently in catalog.json."""
    t0 = time.time()
    if not BASE_5K_INDEX.exists():
        cat = json.loads(CATALOG_PATH.read_text(encoding="utf-8"))
        titles: set[str] = set()
        or_ids: set[str] = set()
        ext_ids: set[str] = set()
        img_paths: list[str] = []
        root_pub = CATALOG_PATH.parents[2]
        for it in cat:
            nt = norm_title(it.get("paper_title"))
            if nt and len(nt) >= 12:
                titles.add(nt)
            if it.get("external_id"):
                ext_ids.add(str(it["external_id"]))
            oid = extract_openreview_id(it.get("paper_url"))
            if oid:
                or_ids.add(oid)
            rel = it.get("hd_url") or it.get("thumb_url") or ""
            if rel:
                img_paths.append(str(root_pub / rel.lstrip("/")))

        workers = min(12, max(2, os.cpu_count() or 4))
        shas, dhs, phs = [], [], []
        with concurrent.futures.ProcessPoolExecutor(max_workers=workers) as ex:
            for res in ex.map(_hash_one_file, img_paths, chunksize=40):
                if res is not None:
                    shas.append(res[0])
                    dhs.append(res[1])
                    phs.append(res[2])

        payload = {
            "count": len(cat),
            "titles": sorted(titles),
            "openreview_ids": sorted(or_ids),
            "external_ids": sorted(ext_ids),
            "sha256s": sorted(set(shas)),
            "dhashes": dhs,
            "phashes": phs,
        }
        BASE_5K_INDEX.write_text(json.dumps(payload), encoding="utf-8")
        print(f"Built base 5,000 dedup index ({len(shas)} visual hashes) in {time.time() - t0:.1f}s", flush=True)

    data = json.loads(BASE_5K_INDEX.read_text(encoding="utf-8"))
    idx = FastDedupIndex()
    idx.titles = set(data["titles"])
    idx.openreview_ids = set(data["openreview_ids"])
    idx.external_ids = set(data["external_ids"])
    idx.sha256s = set(data["sha256s"])
    idx._dhash_list = [int(x) for x in data["dhashes"]]
    idx._phash_list = [int(x) for x in data["phashes"]]
    idx._dirty = True
    idx._sync_arrays()
    return idx


def _score_and_hash_one(args: tuple[str, dict]) -> tuple[str, bool, float, str, int, int, int, int, dict] | None:
    path_str, row = args
    p = Path(path_str)
    ok, vscore, met = compute_visual_quality(p)
    if not ok or vscore < 66.0:
        try:
            p.unlink(missing_ok=True)
        except Exception:
            pass
        return None
    sha, dh, ph, w, h = compute_image_hashes(p)
    return path_str, True, vscore, sha, dh, ph, w, h, row


def _avg_score(scores: list | None) -> float:
    if not scores:
        return 6.5
    nums = [float(s) for s in scores if isinstance(s, (int, float))]
    return sum(nums) / len(nums) if nums else 6.5


def main() -> None:
    t0 = time.time()
    reg = build_base_5k_index()

    # Load incremental checkpoints if resuming
    selected: list[dict] = []
    done_shards: set[str] = set()
    if MANIFEST_10K.exists():
        selected = json.loads(MANIFEST_10K.read_text(encoding="utf-8"))
        for it in selected:
            reg.register(
                title=it.get("paper_title"),
                or_id=extract_openreview_id(it.get("paper_url")),
                ext_id=it.get("external_id"),
                sha=it.get("sha256"),
                dhash=int(it["dhash"]),
                phash=int(it["phash"]),
            )
    if DONE_SHARDS_PATH.exists():
        done_shards = set(json.loads(DONE_SHARDS_PATH.read_text(encoding="utf-8")))
    print(f"Resuming 10k curation: {len(selected)}/{TARGET_CANDS} already selected across {len(done_shards)} completed shards.", flush=True)

    # Index matching rows from local data.jsonl
    prefix_map = {pref: (srel, lbl, cat, awd, is_hi) for srel, pref, lbl, cat, awd, is_hi, _ in SHARDS_10K}
    shard_rows: dict[str, dict[str, dict]] = {srel: {} for srel, *_ in SHARDS_10K}

    jsonl_path = DB_DIR / "data.jsonl"
    with open(jsonl_path, "r", encoding="utf-8") as f:
        for line in f:
            if not line.strip():
                continue
            row = json.loads(line)
            if row.get("final_decision") != "keep" or not row.get("cascade_verified"):
                continue
            fp = str(row.get("figure_path") or "")
            parts = fp.split("/")
            if len(parts) < 5:
                continue
            pref = "/".join(parts[:5]) + "/"
            meta = prefix_map.get(pref)
            if not meta:
                continue
            srel, lbl, cat, awd, is_hi = meta
            if srel in done_shards:
                continue

            votes = int(row.get("cascade_diagram_votes") or 0)
            clip_conf = float(row.get("clip_confidence") or 0.0)
            try:
                fnum = int(row.get("figure_number"))
            except Exception:
                continue
            # Strict quality gate: unanimous 3-judge diagram vote for Posters, >=2 for Oral/Spotlight/TMLR
            if is_hi:
                if votes < 2 or clip_conf < 0.65 or fnum < 1 or fnum > 5:
                    continue
            else:
                if votes < 3 or clip_conf < 0.72 or fnum < 1 or fnum > 4:
                    continue

            cap = str(row.get("figure_caption") or "")
            if NEG_CAP_RE.search(cap):
                continue
            if fnum >= 4 and not POS_CAP_RE.search(cap):
                continue

            title = str(row.get("title") or "").strip()
            pid = str(row.get("platform_id") or "")
            if reg.is_meta_dup(title, pid):
                continue

            row["_shard_cat"] = cat
            row["_shard_awd"] = awd
            row["_fnum"] = fnum
            row["_has_pos_cap"] = bool(POS_CAP_RE.search(cap))
            row["_is_hi"] = is_hi
            shard_rows[srel][fp] = row

    todo_shards = [s for s in SHARDS_10K if s[0] not in done_shards and shard_rows[s[0]]]
    print(f"Remaining shards to process: {len(todo_shards)} (total candidate figures indexed={sum(len(shard_rows[s[0]]) for s in todo_shards)})", flush=True)

    # Background 3-way parallel shard prefetcher so multi-stream downloads overlap with CPU extraction/scoring!
    prefetch_q: queue.Queue = queue.Queue(maxsize=4)
    stop_prefetch = threading.Event()

    def _download_one_shard(s: tuple) -> None:
        if stop_prefetch.is_set():
            return
        srel = s[0]
        tar_local = DB_DIR / Path(srel).name
        try:
            download_resumable(f"{BASE_URL}/{srel}", tar_local)
            prefetch_q.put((s, tar_local, None))
        except Exception as e:
            prefetch_q.put((s, tar_local, str(e)))

    def _prefetch_coordinator() -> None:
        with concurrent.futures.ThreadPoolExecutor(max_workers=3) as dl_ex:
            pending: list[concurrent.futures.Future] = []
            for s in todo_shards:
                if stop_prefetch.is_set():
                    break
                # Keep at most 3 shards downloading in flight simultaneously
                while len(pending) >= 3 and not stop_prefetch.is_set():
                    done, not_done = concurrent.futures.wait(pending, timeout=1.0, return_when=concurrent.futures.FIRST_COMPLETED)
                    pending = list(not_done)
                if stop_prefetch.is_set():
                    break
                pending.append(dl_ex.submit(_download_one_shard, s))
            concurrent.futures.wait(pending)
        prefetch_q.put(None)

    dl_thread = threading.Thread(target=_prefetch_coordinator, daemon=True)
    dl_thread.start()

    workers = min(12, max(2, os.cpu_count() or 4))
    chosen_papers: set[str] = {extract_openreview_id(x.get("paper_url")) for x in selected}

    with concurrent.futures.ProcessPoolExecutor(max_workers=workers) as pool:
        while True:
            pkt = prefetch_q.get()
            if pkt is None:
                break
            shard_tuple, tar_local, dl_err = pkt
            srel, pref, lbl, cat, awd, is_hi, del_tar = shard_tuple
            if len(selected) >= TARGET_CANDS:
                stop_prefetch.set()
                if del_tar and tar_local.exists():
                    tar_local.unlink(missing_ok=True)
                break
            if dl_err:
                print(f"  ERR downloading {lbl}: {dl_err}", flush=True)
                continue

            cands_map = shard_rows[srel]
            suffix_map = {"/".join(fp.split("/")[-2:]): r for fp, r in cands_map.items()}
            extracted_tasks: list[tuple[str, dict]] = []

            try:
                with tarfile.open(tar_local, "r:gz") as tf:
                    for m in tf.getmembers():
                        if not m.isfile():
                            continue
                        mp = m.name.replace("\\", "/").split("/")
                        if len(mp) < 2:
                            continue
                        row = suffix_map.get("/".join(mp[-2:]))
                        if not row:
                            continue
                        pid = str(row.get("platform_id") or mp[-2])
                        if pid in chosen_papers:
                            continue
                        ext = Path(m.name).suffix.lower() or ".png"
                        out_p = IMG_OUT / f"{row['venue']}_{row['year']}_{pid}_fig{row['_fnum']}{ext}"
                        if not out_p.exists() or out_p.stat().st_size < 1000:
                            sf = tf.extractfile(m)
                            if sf is None:
                                continue
                            out_p.write_bytes(sf.read())
                        extracted_tasks.append((str(out_p), row))
            except Exception as e:
                print(f"  ERR extracting {lbl}: {e}", flush=True)
                continue

            # Delete tarball immediately after extraction to save disk space!
            if del_tar and tar_local.exists():
                try:
                    tar_local.unlink(missing_ok=True)
                except Exception:
                    pass

            # Score & hash extracted PNGs in parallel across all CPU cores
            paper_best: dict[str, list] = {}
            for res in pool.map(_score_and_hash_one, extracted_tasks, chunksize=16):
                if res is None:
                    continue
                path_str, _, vscore, sha, dh, ph, w, h, row = res
                pid = str(row.get("platform_id") or "")
                votes = int(row.get("cascade_diagram_votes") or 2)
                comp = (
                    vscore
                    + (6.0 if row["_fnum"] == 1 else (3.5 if row["_fnum"] == 2 else 0.0))
                    + (5.0 if row["_has_pos_cap"] else 0.0)
                    + (4.0 if row["_is_hi"] else 0.0)
                    + (3.0 if votes == 3 else 0.0)
                    + (float(row.get("clip_confidence") or 0.8) * 5.0)
                    + min(4.0, max(0.0, (_avg_score(row.get("scores")) - 5.0)))
                )
                paper_best.setdefault(pid, []).append((comp, row, path_str, sha, dh, ph, w, h))

            # Select best 1 figure per paper + vectorized 3-layer dedup
            ranked = []
            for pid, plist in paper_best.items():
                plist.sort(key=lambda x: x[0], reverse=True)
                ranked.append(plist[0])
                for _, _, drop_p, *_ in plist[1:]:
                    Path(drop_p).unlink(missing_ok=True)
            ranked.sort(key=lambda x: x[0], reverse=True)

            shard_added = 0
            for comp, row, path_str, sha, dh, ph, w, h in ranked:
                title = str(row.get("title") or "").strip()
                pid = str(row.get("platform_id") or "")
                if reg.is_meta_dup(title, pid):
                    Path(path_str).unlink(missing_ok=True)
                    continue
                if reg.is_visual_dup(sha, dh, ph, threshold=6):
                    Path(path_str).unlink(missing_ok=True)
                    continue

                ext_id = f"db10k:{pid}:fig{row['_fnum']}"
                reg.register(title=title, or_id=pid, ext_id=ext_id, sha=sha, dhash=dh, phash=ph)
                chosen_papers.add(pid)
                authors_raw = row.get("authors") or ""
                authors = [a.strip() for a in authors_raw.split(",") if a.strip()][:8] if isinstance(authors_raw, str) else list(authors_raw)[:8]
                kw_raw = row.get("keywords") or ""
                keywords = [k.strip() for k in kw_raw.split(",") if k.strip()][:4] if isinstance(kw_raw, str) else []

                selected.append({
                    "source_channel": "diagrambank_10k",
                    "external_id": ext_id,
                    "src_path": path_str,
                    "source_category": row["_shard_cat"],
                    "venue": str(row.get("venue") or "ICLR"),
                    "venue_year": int(row.get("year") or 2023),
                    "award_or_track": row["_shard_awd"],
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
                shard_added += 1

            done_shards.add(srel)
            MANIFEST_10K.write_text(json.dumps(selected, ensure_ascii=False), encoding="utf-8")
            DONE_SHARDS_PATH.write_text(json.dumps(sorted(done_shards), indent=2), encoding="utf-8")
            print(
                f"  [DONE] {lbl:24s} -> +{shard_added:4d} crisp schematics | "
                f"running total={len(selected)}/{TARGET_CANDS} | elapsed={time.time() - t0:.0f}s",
                flush=True,
            )
            if len(selected) >= TARGET_CANDS:
                stop_prefetch.set()
                break

    selected.sort(key=lambda x: x["visual_score"], reverse=True)
    MANIFEST_10K.write_text(json.dumps(selected, ensure_ascii=False), encoding="utf-8")
    print(f"\n=== 10K CURATION DONE in {time.time() - t0:.1f}s: selected={len(selected)} ===", flush=True)
    print("  By venue:", Counter(x["venue"] for x in selected).most_common())
    print("  By year:", sorted(Counter(x["venue_year"] for x in selected).items(), reverse=True))
    print("  By category:", Counter(x["source_category"] for x in selected))


if __name__ == "__main__":
    main()
