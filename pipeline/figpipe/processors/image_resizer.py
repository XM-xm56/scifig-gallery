from __future__ import annotations

from pathlib import Path

from PIL import Image

from figpipe.models import AccessTier


def create_tiered_derivatives(
    src_image: Path,
    out_dir: Path,
    file_stem: str,
    access_tier: AccessTier,
    thumb_max_width: int = 640,
    hd_max_width: int = 2200,
) -> tuple[Path, Path | None, int, int]:
    """
    Generates WebP derivatives strictly obeying copyright access_tier:
      - Always creates a low/medium-res `thumb` WebP for gallery masonry & color reference.
      - Creates `hd` WebP ONLY when `access_tier == 'open_hd'`.
        For `restricted_preview`, `hd_path` is None so closed-license HD images
        never enter the public object storage bucket.
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    with Image.open(src_image) as img:
        # Flatten alpha onto crisp white background for clean academic rendering
        if img.mode in ("RGBA", "LA") or (img.mode == "P" and "transparency" in img.info):
            rgba = img.convert("RGBA")
            canvas = Image.new("RGB", rgba.size, (255, 255, 255))
            canvas.paste(rgba, mask=rgba.split()[3])
            rgb = canvas
        else:
            rgb = img.convert("RGB")

        orig_w, orig_h = rgb.size

        # 1. Thumbnail WebP (capped at thumb_max_width)
        thumb_img = rgb.copy()
        if orig_w > thumb_max_width:
            ratio = thumb_max_width / float(orig_w)
            thumb_img = thumb_img.resize(
                (thumb_max_width, max(1, int(round(orig_h * ratio)))),
                Image.Resampling.LANCZOS,
            )
        thumb_path = out_dir / f"{file_stem}_thumb.webp"
        thumb_img.save(thumb_path, format="WEBP", quality=84, method=4)

        # 2. High-definition WebP ONLY for open-access Creative Commons works
        hd_path: Path | None = None
        if access_tier == "open_hd":
            hd_img = rgb.copy()
            if orig_w > hd_max_width:
                ratio = hd_max_width / float(orig_w)
                hd_img = hd_img.resize(
                    (hd_max_width, max(1, int(round(orig_h * ratio)))),
                    Image.Resampling.LANCZOS,
                )
            hd_path = out_dir / f"{file_stem}_hd.webp"
            hd_img.save(hd_path, format="WEBP", quality=92, method=4)

    return thumb_path, hd_path, orig_w, orig_h
