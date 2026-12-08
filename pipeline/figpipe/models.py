from __future__ import annotations

from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Literal

SourceCategory = Literal["conference", "journal", "math_modeling"]
AccessTier = Literal["open_hd", "restricted_preview"]
FigureType = Literal["motivation", "architecture", "flowchart", "module"]
LayoutTopology = Literal[
    "left_to_right",
    "top_to_bottom",
    "dual_branch_compare",
    "center_radial",
    "cyclic_iterative",
    "multi_panel_grid",
]
ColorFamily = Literal[
    "blue_orange",
    "academic_blue",
    "morandi",
    "teal_purple",
    "pastel",
    "warm_earth",
    "monochrome",
]

FIGURE_TYPES: set[str] = {"motivation", "architecture", "flowchart", "module"}
LAYOUT_TOPOLOGIES: set[str] = {
    "left_to_right",
    "top_to_bottom",
    "dual_branch_compare",
    "center_radial",
    "cyclic_iterative",
    "multi_panel_grid",
}
VISUAL_STYLES: set[str] = {
    "flat_card",
    "isometric_3d",
    "minimal_line",
    "tensor_math",
    "real_sample_embedded",
    "icon_rich",
}
COLOR_FAMILIES: set[str] = {
    "blue_orange",
    "academic_blue",
    "morandi",
    "teal_purple",
    "pastel",
    "warm_earth",
    "monochrome",
}


@dataclass
class PaperMetadata:
    source_category: SourceCategory
    venue: str
    venue_year: int
    title: str
    external_id: str
    paper_url: str
    github_url: str | None = None
    license_code: str = "copyrighted"
    access_tier: AccessTier = "restricted_preview"
    award_or_track: str | None = None
    authors: list[str] = field(default_factory=list)
    domains: list[str] = field(default_factory=list)


@dataclass
class ExtractedCandidate:
    paper: PaperMetadata
    figure_label: str
    caption: str
    image_path: Path
    figure_index: int = 1


@dataclass
class ColorSwatch:
    hex: str
    rgb: list[int]
    ratio: float

    def to_dict(self) -> dict[str, Any]:
        return {"hex": self.hex, "rgb": self.rgb, "ratio": round(self.ratio, 4)}


@dataclass
class VLMAnalysisResult:
    is_target_figure: bool
    figure_type: FigureType
    layout_topology: LayoutTopology
    visual_styles: list[str]
    summary_zh: str
    summary_en: str
    design_takeaways: list[str]
    quality_score: int
    suggested_domains: list[str] = field(default_factory=list)


@dataclass
class ProcessedFigureRecord:
    id: str
    paper_id: str
    figure_label: str
    figure_type: FigureType
    layout_topology: LayoutTopology
    visual_styles: list[str]
    color_palette: list[dict[str, Any]]
    color_family: ColorFamily
    thumb_url: str
    hd_url: str | None
    width: int
    height: int
    caption: str
    summary_zh: str
    summary_en: str
    design_takeaways: list[str]
    quality_score: int
    source_category: SourceCategory
    venue: str
    venue_year: int
    award_or_track: str | None
    paper_title: str
    paper_authors: list[str]
    external_id: str
    paper_url: str
    github_url: str | None
    license_code: str
    access_tier: AccessTier
    domains: list[str]
    created_at: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
