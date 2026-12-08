#!/usr/bin/env python3
"""Check local Python runtime capabilities for SciFig setup self-check."""

from __future__ import annotations

import json


def main() -> int:
    mods = ["PIL", "numpy", "fitz", "pptx", "win32com.client"]
    res: dict[str, bool] = {}
    for mod in mods:
        try:
            __import__(mod)
            res[mod] = True
        except Exception:
            res[mod] = False
    print(json.dumps(res))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
