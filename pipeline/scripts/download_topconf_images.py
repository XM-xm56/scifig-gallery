from __future__ import annotations

import concurrent.futures
import json
import tarfile
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
META_JSON = ROOT / "pipeline" / ".cache" / "topconf_meta" / "data__figures.json"
OUT_ROOT = ROOT / "web" / "public" / "seed" / "topconf"
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/125.0"}


def stream_from_tarball() -> int:
    url = "https://codeload.github.com/qwdwqfwq/topconf-paper-figure-gallery/tar.gz/refs/heads/main"
    req = urllib.request.Request(url, headers=UA)
    extracted = 0
    t0 = time.time()
    print("Connecting to codeload.github.com tarball stream...", flush=True)
    with urllib.request.urlopen(req, timeout=90) as resp:  # noqa: S310
        with tarfile.open(fileobj=resp, mode="r|gz") as tar:
            for member in tar:
                if not member.isfile():
                    continue
                # Member name looks like: topconf-paper-figure-gallery-main/images/iclr/final/iclr2025-0001.jpg
                parts = member.name.split("/", 1)
                if len(parts) < 2:
                    continue
                rel = parts[1]
                if not (rel.startswith("images/") and "/final/" in rel and rel.endswith(".jpg")):
                    continue
                # Map images/<venue>/final/<filename> -> web/public/seed/topconf/<venue>/<filename>
                segs = rel.split("/")
                if len(segs) != 4:
                    continue
                venue = segs[1]
                fname = segs[3]
                dest = OUT_ROOT / venue / fname
                if dest.exists() and dest.stat().st_size > 1000:
                    extracted += 1
                    continue
                dest.parent.mkdir(parents=True, exist_ok=True)
                fobj = tar.extractfile(member)
                if fobj is not None:
                    dest.write_bytes(fobj.read())
                    extracted += 1
                    if extracted % 500 == 0:
                        elapsed = time.time() - t0
                        print(f"  Streamed {extracted} images ({elapsed:.1f}s)...", flush=True)
    print(f"Tarball stream finished: {extracted} images in {time.time() - t0:.1f}s", flush=True)
    return extracted


def fetch_single_missing(row: dict) -> bool:
    venue = row["venue"]
    fname = f"{row['id']}.jpg"
    dest = OUT_ROOT / venue / fname
    if dest.exists() and dest.stat().st_size > 1000:
        return True
    dest.parent.mkdir(parents=True, exist_ok=True)
    url = f"https://raw.githubusercontent.com/qwdwqfwq/topconf-paper-figure-gallery/main/{row['image']}"
    for _ in range(3):
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=25) as r:  # noqa: S310
                blob = r.read()
            if len(blob) > 1000:
                dest.write_bytes(blob)
                return True
        except Exception:  # noqa: BLE001
            time.sleep(0.5)
    return False


def main() -> None:
    rows = json.loads(META_JSON.read_text(encoding="utf-8"))
    OUT_ROOT.mkdir(parents=True, exist_ok=True)

    already = sum(
        1 for r in rows
        if (OUT_ROOT / r["venue"] / f"{r['id']}.jpg").exists()
        and (OUT_ROOT / r["venue"] / f"{r['id']}.jpg").stat().st_size > 1000
    )
    print(f"Already cached on disk: {already} / {len(rows)}", flush=True)

    if len(rows) - already > 80:
        try:
            stream_from_tarball()
        except Exception as e:  # noqa: BLE001
            print(f"Tarball stream interrupted ({e}), falling back to parallel raw fetch...", flush=True)

    missing = [
        r for r in rows
        if not ((OUT_ROOT / r["venue"] / f"{r['id']}.jpg").exists()
                and (OUT_ROOT / r["venue"] / f"{r['id']}.jpg").stat().st_size > 1000)
    ]
    print(f"Remaining missing after tarball: {len(missing)}", flush=True)
    if missing:
        ok = 0
        with concurrent.futures.ThreadPoolExecutor(max_workers=16) as ex:
            for res in ex.map(fetch_single_missing, missing):
                if res:
                    ok += 1
        print(f"Top-up fetched: {ok} / {len(missing)}", flush=True)

    final_ok = sum(
        1 for r in rows
        if (OUT_ROOT / r["venue"] / f"{r['id']}.jpg").exists()
        and (OUT_ROOT / r["venue"] / f"{r['id']}.jpg").stat().st_size > 1000
    )
    total_mb = sum(f.stat().st_size for f in OUT_ROOT.rglob("*.jpg")) / (1024 * 1024)
    print(f"FINAL READY: {final_ok} / {len(rows)} images ({total_mb:.1f} MB)", flush=True)


if __name__ == "__main__":
    main()
