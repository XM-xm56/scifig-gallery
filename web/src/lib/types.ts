export type SourceCategory = "conference" | "journal" | "math_modeling";
export type AccessTier = "open_hd" | "restricted_preview";
export type FigureType = "motivation" | "architecture" | "flowchart" | "module";
export type LayoutTopology =
  | "left_to_right"
  | "top_to_bottom"
  | "dual_branch_compare"
  | "center_radial"
  | "cyclic_iterative"
  | "multi_panel_grid";
export type ColorFamily =
  | "blue_orange"
  | "academic_blue"
  | "morandi"
  | "teal_purple"
  | "pastel"
  | "warm_earth"
  | "monochrome";

export interface ColorSwatch {
  hex: string;
  rgb: [number, number, number] | number[];
  ratio: number;
}

export interface FigureItem {
  id: string;
  paper_id: string;
  figure_label: string;
  figure_type: FigureType;
  layout_topology: LayoutTopology;
  visual_styles: string[];
  color_palette: ColorSwatch[];
  color_family: ColorFamily;
  thumb_url: string;
  hd_url: string | null;
  width: number;
  height: number;
  caption: string;
  summary_zh: string;
  summary_en: string;
  design_takeaways: string[];
  quality_score: number;
  source_category: SourceCategory;
  venue: string;
  venue_year: number;
  award_or_track: string | null;
  paper_title: string;
  paper_authors: string[];
  external_id: string;
  paper_url: string;
  github_url?: string | null;
  license_code: string;
  access_tier: AccessTier;
  domains: string[];
  created_at: string;
}

export interface GalleryFilterState {
  q: string;
  category: SourceCategory | "all";
  venue: string | "all";
  year: number | "all";
  figureType: FigureType | "all";
  topology: LayoutTopology | "all";
  colorFamily: ColorFamily | "all";
  sortBy: "random" | "quality" | "latest";
}

export interface MoodboardCollection {
  id: string;
  name: string;
  description: string;
  figureIds: string[];
  createdAt: string;
}

export const CATEGORY_OPTIONS: {
  value: SourceCategory | "all";
  label: string;
  sublabel: string;
}[] = [
  { value: "all", label: "全部", sublabel: "All" },
  { value: "journal", label: "顶刊", sublabel: "Nature 子刊 / IEEE" },
  { value: "conference", label: "顶会", sublabel: "CVPR / NeurIPS / ICLR / ACL" },
  { value: "math_modeling", label: "数学建模", sublabel: "MCM/ICM (美赛)" },
];

export const FIGURE_TYPE_META: Record<
  FigureType,
  { label: string; en: string; badgeClass: string; desc: string }
> = {
  motivation: {
    label: "动机图",
    en: "Motivation / Teaser",
    badgeClass: "bg-[#f4f1ea] text-[#5c5447] border-[#e4dfd3]",
    desc: "开篇立意、揭示传统方法瓶颈与本文核心突破",
  },
  architecture: {
    label: "模型框架图",
    en: "Architecture",
    badgeClass: "bg-[#eff1f4] text-[#4c5563] border-[#dfe3e8]",
    desc: "端到端系统全局 Overview、多分支网络结构",
  },
  flowchart: {
    label: "流程图 / 技术路线",
    en: "Flowchart / Workflow",
    badgeClass: "bg-[#eff3f0] text-[#4b5b51] border-[#dde5df]",
    desc: "数模全文求解总路线（Our Work）、多阶段算法流程",
  },
  module: {
    label: "子模块细节图",
    en: "Module Micro-Design",
    badgeClass: "bg-[#f2f0f4] text-[#575261] border-[#e2dfe7]",
    desc: "注意力算子、路由门控、残差块内部张量运算",
  },
};

export const TOPOLOGY_META: Record<
  LayoutTopology,
  { label: string; symbol: string; en: string }
> = {
  left_to_right: { label: "左→右流水线", symbol: "→", en: "Left-to-Right" },
  top_to_bottom: { label: "上→下分层", symbol: "↓", en: "Top-to-Bottom" },
  dual_branch_compare: { label: "正反/双路对比", symbol: "⇄", en: "A vs. B Compare" },
  center_radial: { label: "中心辐射环绕", symbol: "◎", en: "Center-Radial" },
  cyclic_iterative: { label: "闭环反馈迭代", symbol: "↻", en: "Cyclic Loop" },
  multi_panel_grid: { label: "多子图并列", symbol: "⊞", en: "Multi-Panel" },
};

export const COLOR_FAMILY_META: Record<
  ColorFamily,
  { label: string; swatches: [string, string] }
> = {
  blue_orange: { label: "经典蓝橙对比", swatches: ["#1D4ED8", "#EA580C"] },
  academic_blue: { label: "沉稳学术深蓝", swatches: ["#1E3A5F", "#0284C7"] },
  morandi: { label: "莫兰迪低饱和", swatches: ["#52796F", "#B08968"] },
  teal_purple: { label: "青紫科技感", swatches: ["#0F766E", "#7E22CE"] },
  pastel: { label: "柔和马卡龙", swatches: ["#93C5FD", "#F9A8D4"] },
  warm_earth: { label: "Nature 暖大地", swatches: ["#9B2226", "#DDA15E"] },
  monochrome: { label: "极简黑白灰", swatches: ["#0F172A", "#94A3B8"] },
};

export const VISUAL_STYLE_LABELS: Record<string, string> = {
  flat_card: "现代扁平卡片",
  isometric_3d: "2.5D 立体块",
  minimal_line: "极简几何线条",
  tensor_math: "含张量维度/公式",
  real_sample_embedded: "内嵌真实样本",
  icon_rich: "图标叙事增强",
};
