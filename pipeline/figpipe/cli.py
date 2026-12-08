from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from figpipe.http_utils import load_env_file
from figpipe.ingestors.arxiv_ingestor import extract_arxiv_paper_figures, fetch_arxiv_papers
from figpipe.ingestors.github_ingestor import fetch_github_repo_candidates
from figpipe.ingestors.pdf_ingestor import scan_pdf_directory
from figpipe.models import ExtractedCandidate, ProcessedFigureRecord
from figpipe.processors.image_resizer import create_tiered_derivatives
from figpipe.processors.palette import extract_palette_and_family
from figpipe.processors.rule_filter import should_keep_candidate
from figpipe.processors.vlm_tagger import CloudVLMTagger
from figpipe.storage.exporter import CloudStorageUploader, LocalSeedExporter

ROOT_DIR = Path(__file__).resolve().parents[2]
DEFAULT_SEED_DIR = ROOT_DIR / "web" / "public" / "seed"
DEFAULT_CACHE_DIR = ROOT_DIR / "pipeline" / ".cache"


def _stable_uuid(seed: str) -> str:
    digest = hashlib.sha256(seed.encode("utf-8")).hexdigest()[:32]
    return str(uuid.UUID(digest))


def process_candidates(
    candidates: list[ExtractedCandidate],
    output_mode: str,
    seed_dir: Path,
    cache_dir: Path,
    mock_vlm: bool = False,
) -> int:
    min_score = int(os.getenv("MIN_QUALITY_SCORE", "6"))
    tagger = CloudVLMTagger(mock_mode=mock_vlm)
    local_exporter = LocalSeedExporter(seed_dir) if output_mode in ("local", "both") else None
    cloud_uploader = CloudStorageUploader() if output_mode in ("cloud", "both") else None
    derivatives_dir = cache_dir / "derivatives"

    accepted = 0
    for cand in candidates:
        keep, reason = should_keep_candidate(cand.figure_label, cand.caption, cand.figure_index)
        if not keep:
            print(f"  [SKIP-STAGE1] {cand.paper.external_id} {cand.figure_label} -> {reason}")
            continue

        analysis = tagger.analyze_figure(
            image_path=cand.image_path,
            paper=cand.paper,
            figure_label=cand.figure_label,
            caption=cand.caption,
            figure_index=cand.figure_index,
        )
        if not analysis.is_target_figure:
            print(f"  [SKIP-VLM] {cand.paper.external_id} {cand.figure_label} -> non-target experimental plot")
            continue
        if analysis.quality_score < min_score:
            print(
                f"  [SKIP-SCORE] {cand.paper.external_id} {cand.figure_label} "
                f"-> score {analysis.quality_score} < {min_score}"
            )
            continue

        swatches, color_family = extract_palette_and_family(cand.image_path, top_k=5)
        fig_uuid = _stable_uuid(f"{cand.paper.external_id}::{cand.figure_label}")
        paper_uuid = _stable_uuid(cand.paper.external_id)

        thumb_file, hd_file, width, height = create_tiered_derivatives(
            src_image=cand.image_path,
            out_dir=derivatives_dir,
            file_stem=fig_uuid[:12],
            access_tier=cand.paper.access_tier,
        )

        merged_domains = list(dict.fromkeys([*cand.paper.domains, *analysis.suggested_domains]))
        record = ProcessedFigureRecord(
            id=fig_uuid,
            paper_id=paper_uuid,
            figure_label=cand.figure_label,
            figure_type=analysis.figure_type,
            layout_topology=analysis.layout_topology,
            visual_styles=analysis.visual_styles,
            color_palette=[s.to_dict() for s in swatches],
            color_family=color_family,
            thumb_url="",
            hd_url=None,
            width=width,
            height=height,
            caption=cand.caption,
            summary_zh=analysis.summary_zh,
            summary_en=analysis.summary_en,
            design_takeaways=analysis.design_takeaways,
            quality_score=analysis.quality_score,
            source_category=cand.paper.source_category,
            venue=cand.paper.venue,
            venue_year=cand.paper.venue_year,
            award_or_track=cand.paper.award_or_track,
            paper_title=cand.paper.title,
            paper_authors=cand.paper.authors,
            external_id=cand.paper.external_id,
            paper_url=cand.paper.paper_url,
            github_url=cand.paper.github_url,
            license_code=cand.paper.license_code,
            access_tier=cand.paper.access_tier,
            domains=merged_domains,
            created_at=datetime.now(timezone.utc).isoformat(),
        )

        if local_exporter is not None:
            local_exporter.save_record(record, thumb_file, hd_file)
        if cloud_uploader is not None:
            cloud_uploader.upload_and_upsert(record, thumb_file, hd_file)

        accepted += 1
        print(
            f"  [SAVED] {cand.paper.venue} | {cand.figure_label} | "
            f"type={record.figure_type} | layout={record.layout_topology} | "
            f"palette={record.color_family} | tier={record.access_tier}"
        )

    return accepted


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="figpipe",
        description="SciFig 科研画廊 — 离线文献切图、云端多模态打标与图床同步工具",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    # 1. ingest-arxiv
    p_arxiv = sub.add_parser("ingest-arxiv", help="从 arXiv 自动拉取 LaTeX 源码无损原图并打标入库")
    p_arxiv.add_argument(
        "--query",
        default='cat:cs.CV AND (ti:framework OR ti:architecture)',
        help="arXiv API 检索表达式",
    )
    p_arxiv.add_argument("--max-papers", type=int, default=3, help="拉取论文数量上限")
    p_arxiv.add_argument("--output", choices=["local", "cloud", "both"], default="local")
    p_arxiv.add_argument("--seed-dir", type=Path, default=DEFAULT_SEED_DIR)
    p_arxiv.add_argument("--mock-vlm", action="store_true", help="离线调试模式（不消耗云端 API Token）")

    # 2. ingest-pdf
    p_pdf = sub.add_parser("ingest-pdf", help="批量扫描本地 PDF 文件夹（美赛/国赛/研赛/期刊）提取图表")
    p_pdf.add_argument("--input", type=Path, required=True, help="PDF 所在目录")
    p_pdf.add_argument("--category", choices=["math_modeling", "journal", "conference"], default="math_modeling")
    p_pdf.add_argument("--venue", required=True, help="来源名称，如 'MCM/ICM (美赛)' 或 'CUMCM (国赛)'")
    p_pdf.add_argument("--year", type=int, default=2025, help="年份")
    p_pdf.add_argument("--award", default=None, help="奖项或 Track，如 'O-Prize' / '国一' / 'Oral'")
    p_pdf.add_argument("--access-tier", choices=["restricted_preview", "open_hd"], default="restricted_preview")
    p_pdf.add_argument("--license", default="copyrighted", help="版权标识，如 copyrighted 或 CC-BY-4.0")
    p_pdf.add_argument("--paper-url", default="https://www.comap.com/contests/mcm-icm", help="出处默认跳转链接")
    p_pdf.add_argument("--output", choices=["local", "cloud", "both"], default="local")
    p_pdf.add_argument("--seed-dir", type=Path, default=DEFAULT_SEED_DIR)
    p_pdf.add_argument("--mock-vlm", action="store_true", help="离线调试模式（不消耗云端 API Token）")

    # 3. ingest-github
    p_gh = sub.add_parser("ingest-github", help="从 GitHub 顶会/顶刊开源仓库自动抓取架构图与对应的论文链接")
    p_gh.add_argument("--repo", required=True, help="GitHub 仓库名，格式 owner/repo（如 thuml/iTransformer）")
    p_gh.add_argument("--category", choices=["conference", "journal", "math_modeling"], default="conference")
    p_gh.add_argument("--venue", required=True, help="发表会议或期刊，如 'ICLR' 或 'Nature Methods'")
    p_gh.add_argument("--year", type=int, default=2024, help="发表年份")
    p_gh.add_argument("--award", default=None, help="奖项，如 'Oral' / 'Spotlight' / 'Best Paper'")
    p_gh.add_argument("--max-figures", type=int, default=2)
    p_gh.add_argument("--output", choices=["local", "cloud", "both"], default="local")
    p_gh.add_argument("--seed-dir", type=Path, default=DEFAULT_SEED_DIR)
    p_gh.add_argument("--mock-vlm", action="store_true")

    # 4. sync-cloud
    p_sync = sub.add_parser("sync-cloud", help="将本地 seed catalog.json 与图片一键批量同步至 Cloudflare R2 + Supabase")
    p_sync.add_argument("--seed-dir", type=Path, default=DEFAULT_SEED_DIR)

    return parser


def main(argv: list[str] | None = None) -> int:
    load_env_file(ROOT_DIR / "pipeline" / ".env")
    args = build_parser().parse_args(argv)

    if args.command == "ingest-arxiv":
        print(f"[arXiv] Querying: {args.query} (max_papers={args.max_papers})...")
        papers = fetch_arxiv_papers(args.query, max_results=args.max_papers)
        total_saved = 0
        for paper in papers:
            print(f"\n==> Paper: {paper.title} [{paper.license_code} -> {paper.access_tier}]")
            cands = extract_arxiv_paper_figures(paper, DEFAULT_CACHE_DIR)
            total_saved += process_candidates(
                cands,
                output_mode=args.output,
                seed_dir=args.seed_dir,
                cache_dir=DEFAULT_CACHE_DIR,
                mock_vlm=args.mock_vlm,
            )
        print(f"\nDone! Saved {total_saved} curated inspiration figures.")
        return 0

    if args.command == "ingest-pdf":
        if not args.input.exists():
            print(f"Error: Input directory not found: {args.input}", file=sys.stderr)
            return 1
        print(f"[PDF] Scanning {args.input} for {args.venue} ({args.year})...")
        cands = scan_pdf_directory(
            input_dir=args.input,
            source_category=args.category,
            venue=args.venue,
            venue_year=args.year,
            work_dir=DEFAULT_CACHE_DIR / "pdf_work",
            award_or_track=args.award,
            access_tier=args.access_tier,
            license_code=args.license,
            default_paper_url=args.paper_url,
        )
        saved = process_candidates(
            cands,
            output_mode=args.output,
            seed_dir=args.seed_dir,
            cache_dir=DEFAULT_CACHE_DIR,
            mock_vlm=args.mock_vlm,
        )
        print(f"\nDone! Saved {saved} curated inspiration figures from {len(cands)} extracted candidates.")
        return 0

    if args.command == "ingest-github":
        print(f"[GitHub] Fetching {args.repo} ({args.venue} {args.year})...")
        cands = fetch_github_repo_candidates(
            repo_full_name=args.repo,
            source_category=args.category,
            venue=args.venue,
            venue_year=args.year,
            cache_dir=DEFAULT_CACHE_DIR / "github_work",
            award_or_track=args.award,
            max_figures=args.max_figures,
        )
        saved = process_candidates(
            cands,
            output_mode=args.output,
            seed_dir=args.seed_dir,
            cache_dir=DEFAULT_CACHE_DIR,
            mock_vlm=args.mock_vlm,
        )
        print(f"\nDone! Saved {saved} figures from {args.repo}.")
        return 0

    if args.command == "sync-cloud":
        catalog_file = args.seed_dir / "catalog.json"
        if not catalog_file.is_file():
            print(f"Error: Seed catalog not found at {catalog_file}", file=sys.stderr)
            return 1
        items = json.loads(catalog_file.read_text(encoding="utf-8"))
        uploader = CloudStorageUploader()
        web_public = args.seed_dir.parent
        synced = 0
        for raw in items:
            rec = ProcessedFigureRecord(**raw)
            thumb_local = web_public / rec.thumb_url.lstrip("/")
            hd_local = (web_public / rec.hd_url.lstrip("/")) if rec.hd_url else None
            uploader.upload_and_upsert(rec, thumb_local, hd_local)
            synced += 1
            print(f"  [SYNCED] {rec.venue} - {rec.figure_label}: {rec.paper_title[:45]}")
        print(f"\nSuccessfully synced {synced} figures to Cloudflare R2 + Supabase!")
        return 0

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
