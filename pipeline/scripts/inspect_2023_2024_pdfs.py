from __future__ import annotations

from pathlib import Path

try:
    import pymupdf as fitz
except ImportError:
    import fitz  # type: ignore[no-redef]

ROOT_DIR = Path(__file__).resolve().parents[2]
RAW_DIR = ROOT_DIR / "pipeline" / ".cache" / "mcm_raw_downloads"
OUT_DIR = ROOT_DIR / "pipeline" / ".cache" / "mcm_23_24_inspect"


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    targets = [
        "mcm_2023_C_2300348.pdf",
        "mcm_2023_E_2301428.pdf",
        "mcm_2024_C_2401298.pdf",
        "mcm_2024_A_2400996.pdf",
    ]
    for name in targets:
        p = RAW_DIR / name
        doc = fitz.open(str(p))
        print(f"=== {name} (pages={len(doc)}) ===")
        for pg_idx in range(1, min(6, len(doc))):
            page = doc[pg_idx]
            txt = " ".join(page.get_text("text").split())[:140]
            imgs = page.get_images(full=True)
            print(f"  p{pg_idx+1}: imgs={len(imgs)} | text='{txt}'")
            # Extract large embedded images (width >= 600, height >= 300) directly!
            for im_i, im_meta in enumerate(imgs):
                xref = im_meta[0]
                pix = fitz.Pixmap(doc, xref)
                if pix.width >= 600 and pix.height >= 300:
                    if pix.n - pix.alpha > 3:
                        pix = fitz.Pixmap(fitz.csRGB, pix)
                    out_f = OUT_DIR / f"{p.stem}_p{pg_idx+1}_img{im_i+1}_{pix.width}x{pix.height}.png"
                    pix.save(str(out_f))
                    print(f"    -> saved embedded {out_f.name}")
        doc.close()


if __name__ == "__main__":
    main()
