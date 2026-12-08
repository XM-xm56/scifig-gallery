from __future__ import annotations

import json
import os
import shutil
from pathlib import Path
from typing import Any

from figpipe.http_utils import http_post_json
from figpipe.models import ProcessedFigureRecord


class LocalSeedExporter:
    """
    Writes processed figure thumbnails/HD WebPs and catalog JSON directly into
    `web/public/seed/` so the Next.js gallery works locally with zero cloud setup.
    """

    def __init__(self, seed_dir: Path) -> None:
        self.seed_dir = seed_dir
        self.images_dir = seed_dir / "images"
        self.catalog_path = seed_dir / "catalog.json"
        self.images_dir.mkdir(parents=True, exist_ok=True)

    def load_existing(self) -> list[dict[str, Any]]:
        if not self.catalog_path.is_file():
            return []
        data = json.loads(self.catalog_path.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else data.get("figures", [])

    def save_record(
        self,
        record: ProcessedFigureRecord,
        thumb_file: Path,
        hd_file: Path | None,
    ) -> ProcessedFigureRecord:
        dst_thumb = self.images_dir / thumb_file.name
        shutil.copy2(thumb_file, dst_thumb)
        record.thumb_url = f"/seed/images/{thumb_file.name}"

        if hd_file is not None and record.access_tier == "open_hd":
            dst_hd = self.images_dir / hd_file.name
            shutil.copy2(hd_file, dst_hd)
            record.hd_url = f"/seed/images/{hd_file.name}"
        else:
            record.hd_url = None

        existing = self.load_existing()
        dedup_key = (record.external_id, record.figure_label)
        updated = [
            item
            for item in existing
            if (item.get("external_id"), item.get("figure_label")) != dedup_key
        ]
        updated.insert(0, record.to_dict())
        self.catalog_path.write_text(
            json.dumps(updated, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        return record


class CloudStorageUploader:
    """
    Production uploader for Cloudflare R2 (or Aliyun OSS / Tencent COS via S3 API)
    + Supabase PostgreSQL upsert.
    """

    def __init__(self) -> None:
        import boto3  # Lazy import so local mode doesn't require boto3 credentials

        self.endpoint_url = os.environ["S3_ENDPOINT_URL"]
        self.bucket = os.environ["S3_BUCKET_NAME"]
        self.cdn_base = os.environ["PUBLIC_CDN_BASE_URL"].rstrip("/")
        self.supabase_url = os.environ["SUPABASE_URL"].rstrip("/")
        self.supabase_key = os.environ["SUPABASE_SERVICE_ROLE_KEY"]

        self.s3 = boto3.client(
            "s3",
            endpoint_url=self.endpoint_url,
            aws_access_key_id=os.environ["S3_ACCESS_KEY_ID"],
            aws_secret_access_key=os.environ["S3_SECRET_ACCESS_KEY"],
            region_name="auto",
        )

    def _upload_webp(self, local_file: Path, object_key: str) -> str:
        content_type = "image/svg+xml" if local_file.suffix.lower() == ".svg" else "image/webp"
        self.s3.upload_file(
            str(local_file),
            self.bucket,
            object_key,
            ExtraArgs={
                "ContentType": content_type,
                "CacheControl": "public, max-age=31536000, immutable",
            },
        )
        return f"{self.cdn_base}/{object_key}"

    def upload_and_upsert(
        self,
        record: ProcessedFigureRecord,
        thumb_file: Path,
        hd_file: Path | None,
    ) -> ProcessedFigureRecord:
        year_prefix = f"figures/{record.venue_year}"
        thumb_url = self._upload_webp(thumb_file, f"{year_prefix}/{thumb_file.name}")
        hd_url: str | None = None
        if hd_file is not None and record.access_tier == "open_hd":
            hd_url = self._upload_webp(hd_file, f"{year_prefix}/{hd_file.name}")

        record.thumb_url = thumb_url
        record.hd_url = hd_url

        headers = {
            "apikey": self.supabase_key,
            "Authorization": f"Bearer {self.supabase_key}",
            "Content-Type": "application/json",
            "Prefer": "resolution=merge-duplicates,return=representation",
        }

        paper_payload = {
            "source_category": record.source_category,
            "venue": record.venue,
            "venue_year": record.venue_year,
            "award_or_track": record.award_or_track,
            "title": record.paper_title,
            "authors": record.paper_authors,
            "external_id": record.external_id,
            "paper_url": record.paper_url,
            "license_code": record.license_code,
            "access_tier": record.access_tier,
            "domains": record.domains,
        }

        paper_rows = http_post_json(
            f"{self.supabase_url}/rest/v1/papers?on_conflict=external_id",
            body=paper_payload,
            headers=headers,
            timeout=30.0,
        )
        paper_uuid = paper_rows[0]["id"]

        fig_payload = {
            "paper_id": paper_uuid,
            "figure_label": record.figure_label,
            "figure_type": record.figure_type,
            "layout_topology": record.layout_topology,
            "visual_styles": record.visual_styles,
            "color_palette": record.color_palette,
            "color_family": record.color_family,
            "thumb_url": record.thumb_url,
            "hd_url": record.hd_url,
            "width": record.width,
            "height": record.height,
            "caption": record.caption,
            "summary_zh": record.summary_zh,
            "summary_en": record.summary_en,
            "design_takeaways": record.design_takeaways,
            "quality_score": record.quality_score,
            "status": "published",
        }
        http_post_json(
            f"{self.supabase_url}/rest/v1/figures?on_conflict=paper_id,figure_label",
            body=fig_payload,
            headers=headers,
            timeout=30.0,
        )

        return record
