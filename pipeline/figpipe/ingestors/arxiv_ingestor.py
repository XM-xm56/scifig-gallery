from __future__ import annotations

import io
import re
import tarfile
import xml.etree.ElementTree as ET
from pathlib import Path

try:
    import pymupdf as fitz
except ImportError:
    import fitz  # type: ignore[no-redef]

from figpipe.http_utils import http_get_bytes
from figpipe.ingestors.pdf_ingestor import extract_figures_from_pdf
from figpipe.models import AccessTier, ExtractedCandidate, PaperMetadata

ATOM_NS = {"atom": "http://www.w3.org/2005/Atom", "arxiv": "http://arxiv.org/schemas/atom"}
CC_OPEN_RE = re.compile(
    r"creativecommons\.org/(?:licenses/(?:by|by-sa)/|publicdomain/zero/)",
    re.IGNORECASE,
)

FIGURE_ENV_RE = re.compile(r"\\begin\{figure\*?\}(.*?)\\end\{figure\*?\}", re.DOTALL)
INCLUDE_GFX_RE = re.compile(r"\\includegraphics(?:\[[^\]]*\])?\{([^}]+)\}")


def _extract_braced_command(tex_block: str, cmd_name: str = "caption") -> str:
    r"""Extracts nested `{...}` argument of `\caption{...}` cleanly."""
    m = re.search(rf"\\{cmd_name}(?:\[[^\]]*\])?\s*\{{", tex_block)
    if not m:
        return ""
    idx = m.end()
    depth = 1
    chars: list[str] = []
    while idx < len(tex_block) and depth > 0:
        ch = tex_block[idx]
        if ch == "{" and (idx == 0 or tex_block[idx - 1] != "\\"):
            depth += 1
            chars.append(ch)
        elif ch == "}" and (idx == 0 or tex_block[idx - 1] != "\\"):
            depth -= 1
            if depth > 0:
                chars.append(ch)
        else:
            chars.append(ch)
        idx += 1
    raw = "".join(chars)
    # Strip lightweight LaTeX formatting macros for readable caption display
    raw = re.sub(r"\\(?:textbf|textit|emph|underline|small)\{([^{}]*)\}", r"\1", raw)
    raw = re.sub(r"\\label\{[^}]*\}", "", raw)
    return " ".join(raw.split()).strip()


def resolve_arxiv_license(abs_html_or_license_url: str) -> tuple[str, AccessTier]:
    """
    Strictly distinguishes true Creative Commons Open Access papers (`CC-BY`, `CC-BY-SA`, `CC0`)
    from arXiv's default `non-exclusive license to distribute` (which does NOT grant
    third-party public websites permission to host full-res original images).
    """
    if CC_OPEN_RE.search(abs_html_or_license_url):
        if "by-sa" in abs_html_or_license_url.lower():
            return "CC-BY-SA-4.0", "open_hd"
        if "zero" in abs_html_or_license_url.lower():
            return "CC0-1.0", "open_hd"
        return "CC-BY-4.0", "open_hd"
    if "by-nc" in abs_html_or_license_url.lower():
        return "CC-BY-NC-4.0", "restricted_preview"
    return "arxiv-nonexclusive", "restricted_preview"


def _infer_venue_from_comment(comment: str, primary_cat: str) -> str:
    upper = comment.upper()
    for conf in ["CVPR", "ICCV", "ECCV", "NEURIPS", "ICML", "ICLR", "ACL", "EMNLP", "NAACL", "KDD", "AAAI", "IJCAI", "SIGGRAPH"]:
        if conf in upper:
            return "NeurIPS" if conf == "NEURIPS" else conf
    return f"arXiv ({primary_cat})" if primary_cat else "arXiv"


def fetch_arxiv_papers(query: str, max_results: int = 5) -> list[PaperMetadata]:
    api_url = "https://export.arxiv.org/api/query"
    params = {
        "search_query": query,
        "start": 0,
        "max_results": max_results,
        "sortBy": "submittedDate",
        "sortOrder": "descending",
    }
    headers = {"User-Agent": "SciFigGalleryIngestor/0.1 (Academic Figure Inspiration Index)"}
    xml_bytes = http_get_bytes(api_url, params=params, headers=headers, timeout=45.0)
    root = ET.fromstring(xml_bytes.decode("utf-8"))

    papers: list[PaperMetadata] = []
    for entry in root.findall("atom:entry", ATOM_NS):
        id_url = (entry.findtext("atom:id", default="", namespaces=ATOM_NS) or "").strip()
        arxiv_id = id_url.rsplit("/abs/", 1)[-1].split("v")[0]
        title = " ".join((entry.findtext("atom:title", default="", namespaces=ATOM_NS) or "").split())
        published = (entry.findtext("atom:published", default="2025", namespaces=ATOM_NS) or "2025")[:4]
        authors = [
            (a.findtext("atom:name", default="", namespaces=ATOM_NS) or "").strip()
            for a in entry.findall("atom:author", ATOM_NS)
        ]
        comment = entry.findtext("arxiv:comment", default="", namespaces=ATOM_NS) or ""
        prim_cat_el = entry.find("arxiv:primary_category", ATOM_NS)
        prim_cat = prim_cat_el.attrib.get("term", "") if prim_cat_el is not None else ""

        abs_url = f"https://arxiv.org/abs/{arxiv_id}"
        try:
            abs_html = http_get_bytes(abs_url, headers=headers, timeout=30.0).decode("utf-8", errors="ignore")
            license_code, access_tier = resolve_arxiv_license(abs_html)
        except Exception:  # noqa: BLE001
            license_code, access_tier = "arxiv-nonexclusive", "restricted_preview"

        venue = _infer_venue_from_comment(comment, prim_cat)
        award = "Oral" if "oral" in comment.lower() else ("Spotlight" if "spotlight" in comment.lower() else None)

        papers.append(
            PaperMetadata(
                source_category="conference",
                venue=venue,
                venue_year=int(published) if published.isdigit() else 2025,
                award_or_track=award,
                title=title,
                authors=authors[:8],
                external_id=f"arxiv:{arxiv_id}",
                paper_url=abs_url,
                license_code=license_code,
                access_tier=access_tier,
                domains=[prim_cat] if prim_cat else [],
            )
        )
    return papers


def _resolve_graphic_file(src_root: Path, rel_ref: str, out_dir: Path, fig_idx: int) -> Path | None:
    ref_clean = rel_ref.strip().strip('"').strip("'")
    exts = ["", ".pdf", ".png", ".jpg", ".jpeg"]
    found: Path | None = None
    for ext in exts:
        candidate = src_root / f"{ref_clean}{ext}"
        if candidate.is_file():
            found = candidate
            break
    if found is None:
        # Fallback filename search inside tarball
        stem = Path(ref_clean).name
        matches = [p for p in src_root.rglob(f"{stem}*") if p.suffix.lower() in {".pdf", ".png", ".jpg", ".jpeg"}]
        if matches:
            found = matches[0]
    if found is None:
        return None

    if found.suffix.lower() == ".pdf":
        # Render vector figure PDF directly at 300 DPI lossless clarity!
        doc = fitz.open(str(found))
        try:
            page = doc[0]
            pix = page.get_pixmap(dpi=300, alpha=False)
            rendered = out_dir / f"latex_fig_{fig_idx}.png"
            pix.save(str(rendered))
            return rendered
        finally:
            doc.close()

    return found


def extract_arxiv_paper_figures(paper: PaperMetadata, cache_dir: Path, max_figures: int = 6) -> list[ExtractedCandidate]:
    """Downloads arXiv LaTeX source bundle (`.tar.gz`) to extract lossless original figures."""
    arxiv_id = paper.external_id.replace("arxiv:", "")
    paper_dir = cache_dir / f"arxiv_{arxiv_id.replace('/', '_')}"
    src_dir = paper_dir / "src"
    out_dir = paper_dir / "rendered"
    src_dir.mkdir(parents=True, exist_ok=True)
    out_dir.mkdir(parents=True, exist_ok=True)

    headers = {"User-Agent": "SciFigGalleryIngestor/0.1 (Academic Figure Inspiration Index)"}
    eprint_url = f"https://arxiv.org/e-print/{arxiv_id}"
    raw_bytes = http_get_bytes(eprint_url, headers=headers, timeout=90.0)

    candidates: list[ExtractedCandidate] = []
    try:
        with tarfile.open(fileobj=io.BytesIO(raw_bytes), mode="r:*") as tar:
            for member in tar.getmembers():
                # Prevent path traversal
                member_path = (src_dir / member.name).resolve()
                if str(member_path).startswith(str(src_dir.resolve())):
                    tar.extract(member, path=src_dir)
    except tarfile.ReadError:
        # Not a tarball (e.g. PDF-only submission) -> fallback to PDF extractor
        pdf_path = paper_dir / f"{arxiv_id}.pdf"
        pdf_path.write_bytes(raw_bytes)
        return extract_figures_from_pdf(pdf_path, paper, out_dir, max_figures=max_figures)

    tex_files = sorted(src_dir.rglob("*.tex"), key=lambda p: p.stat().st_size, reverse=True)
    fig_idx = 0
    for tex_file in tex_files:
        tex_content = tex_file.read_text(encoding="utf-8", errors="ignore")
        # Strip LaTeX line comments
        tex_content = re.sub(r"(?<!\\)%.*", "", tex_content)
        for env_match in FIGURE_ENV_RE.finditer(tex_content):
            block = env_match.group(1)
            gfx_matches = INCLUDE_GFX_RE.findall(block)
            if not gfx_matches:
                continue
            caption = _extract_braced_command(block, "caption")
            fig_idx += 1
            # Prefer first primary graphic in figure block (avoid tiny legend icons)
            img_path = _resolve_graphic_file(tex_file.parent, gfx_matches[0], out_dir, fig_idx)
            if img_path is None:
                img_path = _resolve_graphic_file(src_dir, gfx_matches[0], out_dir, fig_idx)
            if img_path is None:
                continue

            candidates.append(
                ExtractedCandidate(
                    paper=paper,
                    figure_label=f"Figure {fig_idx}",
                    caption=caption,
                    image_path=img_path,
                    figure_index=fig_idx,
                )
            )
            if len(candidates) >= max_figures:
                return candidates

    return candidates
