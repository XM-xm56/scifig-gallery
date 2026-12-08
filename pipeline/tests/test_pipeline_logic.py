from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pymupdf as fitz

from figpipe.ingestors.arxiv_ingestor import _extract_braced_command, resolve_arxiv_license
from figpipe.ingestors.pdf_ingestor import extract_figures_from_pdf
from figpipe.models import ColorSwatch, PaperMetadata
from figpipe.processors.image_resizer import create_tiered_derivatives
from figpipe.processors.palette import classify_color_family, extract_palette_and_family
from figpipe.processors.rule_filter import should_keep_candidate


class PipelineLogicTests(unittest.TestCase):
    def test_stage1_rule_filter_keeps_frameworks_and_drops_ablations(self) -> None:
        keep_arch, _ = should_keep_candidate(
            "Figure 2",
            "Overview of the proposed multi-modal framework and cross-attention module.",
            figure_index=2,
        )
        self.assertTrue(keep_arch)

        keep_mcm, _ = should_keep_candidate(
            "图 1",
            "本文多目标规划模型的总体技术路线与求解流程图",
            figure_index=1,
        )
        self.assertTrue(keep_mcm)

        keep_ablation, _ = should_keep_candidate(
            "Figure 6",
            "Ablation study and hyperparameter sensitivity on ImageNet validation set.",
            figure_index=6,
        )
        self.assertFalse(keep_ablation)

    def test_arxiv_license_strict_tiering(self) -> None:
        lic1, tier1 = resolve_arxiv_license("https://creativecommons.org/licenses/by/4.0/")
        self.assertEqual((lic1, tier1), ("CC-BY-4.0", "open_hd"))

        lic2, tier2 = resolve_arxiv_license("http://arxiv.org/licenses/nonexclusive-distrib/1.0/")
        self.assertEqual((lic2, tier2), ("arxiv-nonexclusive", "restricted_preview"))

        lic3, tier3 = resolve_arxiv_license("https://creativecommons.org/licenses/by-nc-sa/4.0/")
        self.assertEqual((lic3, tier3), ("CC-BY-NC-4.0", "restricted_preview"))

    def test_latex_nested_caption_parser(self) -> None:
        tex = r"\centering \includegraphics[width=\textwidth]{figs/arch.pdf} \caption{Overall \textbf{framework} of our \emph{UniLatent} model.\label{fig:arch}}"
        parsed = _extract_braced_command(tex, "caption")
        self.assertEqual(parsed, "Overall framework of our UniLatent model.")

    def test_color_family_classification(self) -> None:
        swatches = [
            ColorSwatch(hex="#1E3A8A", rgb=[30, 58, 138], ratio=0.5),
            ColorSwatch(hex="#EA580C", rgb=[234, 88, 12], ratio=0.5),
        ]
        self.assertEqual(classify_color_family(swatches, chromatic_ratio=0.4), "blue_orange")

    def test_end_to_end_vector_pdf_crop_palette_and_copyright_tier(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            pdf_file = tmp_dir / "sample_mcm.pdf"

            doc = fitz.open()
            page = doc.new_page(width=595, height=842)
            # Draw vector boxes & arrows (no raster image! Pure PDF vector graphics)
            page.draw_rect(fitz.Rect(80, 120, 260, 230), color=(0.11, 0.30, 0.85), fill=(0.11, 0.30, 0.85))
            page.draw_rect(fitz.Rect(320, 120, 500, 230), color=(0.91, 0.35, 0.05), fill=(0.91, 0.35, 0.05))
            page.draw_line(fitz.Point(260, 175), fitz.Point(320, 175), color=(0.15, 0.2, 0.25), width=3)
            page.insert_text(
                fitz.Point(85, 260),
                "Figure 1: Overall architecture and workflow of our proposed dual-stage model.",
                fontsize=11,
            )
            doc.save(str(pdf_file))
            doc.close()

            paper = PaperMetadata(
                source_category="math_modeling",
                venue="MCM/ICM (美赛)",
                venue_year=2026,
                title="Test Vector Flowchart Extraction",
                external_id="mcm:test:001",
                paper_url="https://www.comap.com",
                access_tier="restricted_preview",
            )
            cands = extract_figures_from_pdf(pdf_file, paper, tmp_dir / "work")
            self.assertEqual(len(cands), 1)
            self.assertIn("Figure 1", cands[0].figure_label)

            swatches, family = extract_palette_and_family(cands[0].image_path, top_k=5)
            self.assertGreaterEqual(len(swatches), 2)
            self.assertEqual(family, "blue_orange")

            # Verify restricted_preview never outputs HD file
            thumb_p, hd_p, w, h = create_tiered_derivatives(
                cands[0].image_path,
                tmp_dir / "deriv",
                "test_restricted",
                access_tier="restricted_preview",
            )
            self.assertTrue(thumb_p.is_file())
            self.assertIsNone(hd_p)
            self.assertGreater(w, 200)
            self.assertGreater(h, 100)


if __name__ == "__main__":
    unittest.main()
