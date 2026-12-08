#!/usr/bin/env python3
"""Pack web/public/seed image directories into dist/scifig-seed-images.zip for GitHub Releases."""

from __future__ import annotations

import os
import sys
import zipfile
from pathlib import Path

SEED_FOLDERS = ("curated_v2", "curated_v3", "images", "journals", "topconf")


def main() -> int:
    repo_root = Path(__file__).resolve().parents[2]
    seed_dir = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else repo_root / "web" / "public" / "seed"
    out_zip = Path(sys.argv[2]).resolve() if len(sys.argv) > 2 else repo_root / "dist" / "scifig-seed-images.zip"

    missing = [name for name in SEED_FOLDERS if not (seed_dir / name).is_dir()]
    if missing:
        sys.stderr.write(f"Missing seed folders under {seed_dir}: {', '.join(missing)}\n")
        return 1

    out_zip.parent.mkdir(parents=True, exist_ok=True)
    if out_zip.exists():
        out_zip.unlink()

    count = 0
    with zipfile.ZipFile(out_zip, "w", compression=zipfile.ZIP_STORED) as zf:
        for folder in SEED_FOLDERS:
            base = seed_dir / folder
            for root, _, files in os.walk(base):
                for fname in files:
                    fpath = Path(root) / fname
                    arcname = fpath.relative_to(seed_dir).as_posix()
                    zf.write(fpath, arcname)
                    count += 1

    size_mb = out_zip.stat().st_size / (1024 * 1024)
    print(f"PACKED_OK files={count} size_mb={size_mb:.2f} path={out_zip}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
