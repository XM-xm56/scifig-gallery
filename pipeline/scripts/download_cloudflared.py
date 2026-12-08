from __future__ import annotations

import urllib.request
from pathlib import Path

DEST = Path(__file__).resolve().parents[2] / "pipeline" / ".cache" / "cloudflared.exe"
URL = "https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-windows-amd64.exe"
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/125.0"}

if DEST.exists() and DEST.stat().st_size > 15_000_000:
    print(f"Already exists: {DEST} ({DEST.stat().st_size // (1024*1024)} MB)")
else:
    DEST.parent.mkdir(parents=True, exist_ok=True)
    req = urllib.request.Request(URL, headers=UA)
    with urllib.request.urlopen(req, timeout=90) as r:  # noqa: S310
        data = r.read()
    DEST.write_bytes(data)
    print(f"Downloaded cloudflared.exe ({len(data) // (1024*1024)} MB) -> {DEST}")
