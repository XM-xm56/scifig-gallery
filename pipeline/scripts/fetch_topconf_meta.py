from __future__ import annotations

import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "pipeline" / ".cache" / "topconf_meta"
OUT.mkdir(parents=True, exist_ok=True)
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/125.0"}

FILES = [
    "README.md",
    "LICENSE",
    "IMAGES_POLICY.md",
    "data/figures.json",
    "assets/app.js",
    "assets/i18n_gallery.js",
    "scripts/validate_gallery.py",
]

for fn in FILES:
    for br in ("main", "master"):
        url = f"https://raw.githubusercontent.com/qwdwqfwq/topconf-paper-figure-gallery/{br}/{fn}"
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=35) as r:  # noqa: S310
                blob = r.read()
            dest = OUT / fn.replace("/", "__")
            dest.write_bytes(blob)
            print(f"OK {fn:30s} ({br}) -> {len(blob)//1024} KB")
            break
        except Exception as e:  # noqa: BLE001
            if br == "master":
                print(f"ERR {fn}: {e}")
