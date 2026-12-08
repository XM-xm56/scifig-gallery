"use client";

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useState,
} from "react";
import type { ColorFamily, FigureType, LayoutTopology } from "./types";

export type Locale = "zh" | "en";

interface LocaleContextValue {
  locale: Locale;
  setLocale: (next: Locale) => void;
  toggleLocale: () => void;
}

const STORAGE_KEY = "scifig_locale";

const LocaleContext = createContext<LocaleContextValue>({
  locale: "zh",
  setLocale: () => {},
  toggleLocale: () => {},
});

export function LocaleProvider({ children }: { children: React.ReactNode }) {
  const [locale, setLocaleState] = useState<Locale>("zh");

  useEffect(() => {
    try {
      const saved = window.localStorage.getItem(STORAGE_KEY);
      if (saved === "en" || saved === "zh") {
        setLocaleState(saved);
        document.documentElement.lang = saved === "en" ? "en" : "zh-CN";
      }
    } catch {
      // ignore storage errors
    }
  }, []);

  const setLocale = useCallback((next: Locale) => {
    setLocaleState(next);
    try {
      window.localStorage.setItem(STORAGE_KEY, next);
      document.documentElement.lang = next === "en" ? "en" : "zh-CN";
    } catch {
      // ignore storage errors
    }
  }, []);

  const toggleLocale = useCallback(() => {
    setLocaleState((prev) => {
      const next: Locale = prev === "zh" ? "en" : "zh";
      try {
        window.localStorage.setItem(STORAGE_KEY, next);
        document.documentElement.lang = next === "en" ? "en" : "zh-CN";
      } catch {
        // ignore storage errors
      }
      return next;
    });
  }, []);

  return (
    <LocaleContext.Provider value={{ locale, setLocale, toggleLocale }}>
      {children}
    </LocaleContext.Provider>
  );
}

export function useLocale() {
  return useContext(LocaleContext);
}

export function formatVenue(venue: string, locale: Locale): string {
  if (locale === "zh") return venue;
  if (venue === "MCM/ICM (美赛)") return "MCM/ICM";
  return venue;
}

export function formatAward(award: string | null, locale: Locale): string | null {
  if (!award) return null;
  return award;
}

export function formatBoardName(name: string, locale: Locale): string {
  if (locale === "zh") {
    if (name === "数模竞赛备选 (美赛 / 国赛)") return "数模竞赛备选 (美赛)";
    return name;
  }
  if (name === "数模竞赛备选 (美赛)" || name === "数模竞赛备选 (美赛 / 国赛)") {
    return "Math Modeling (MCM/ICM)";
  }
  if (name === "小论文 Figure 1 动机图灵感") return "Paper Figure 1 Teasers";
  return name;
}

export const FIGURE_ROLE_I18N: Record<
  FigureType,
  { zh: string; en: string; descZh: string; descEn: string }
> = {
  motivation: {
    zh: "动机图",
    en: "Motivation",
    descZh: "开篇立意、揭示传统方法瓶颈与本文核心突破",
    descEn: "Problem setup, baseline bottlenecks, and core conceptual teaser",
  },
  architecture: {
    zh: "模型框架图",
    en: "Architecture",
    descZh: "端到端系统全局 Overview、多分支网络结构",
    descEn: "End-to-end model overview and multi-branch neural architecture",
  },
  flowchart: {
    zh: "流程图 / 技术路线",
    en: "Flowchart",
    descZh: "数模全文求解总路线（Our Work）、多阶段算法流程",
    descEn: "Multi-stage pipeline, workflow, or MCM Our-Work roadmap",
  },
  module: {
    zh: "子模块细节图",
    en: "Sub-module",
    descZh: "注意力算子、路由门控、残差块内部张量运算",
    descEn: "Attention operator, gating router, or block micro-architecture",
  },
};

export const TOPOLOGY_I18N: Record<LayoutTopology, { zh: string; en: string }> = {
  left_to_right: { zh: "左→右流水线", en: "Left-to-Right" },
  top_to_bottom: { zh: "上→下分层", en: "Top-to-Bottom" },
  dual_branch_compare: { zh: "正反/双路对比", en: "A vs. B Compare" },
  center_radial: { zh: "中心辐射环绕", en: "Center-Radial" },
  cyclic_iterative: { zh: "闭环反馈迭代", en: "Cyclic Loop" },
  multi_panel_grid: { zh: "多子图并列", en: "Multi-Panel" },
};

export const COLOR_FAMILY_I18N: Record<ColorFamily, { zh: string; en: string }> = {
  blue_orange: { zh: "经典蓝橙对比", en: "Blue-Orange" },
  academic_blue: { zh: "沉稳学术深蓝", en: "Academic Blue" },
  morandi: { zh: "莫兰迪低饱和", en: "Morandi" },
  teal_purple: { zh: "青紫科技感", en: "Teal-Purple" },
  pastel: { zh: "柔和马卡龙", en: "Soft Pastel" },
  warm_earth: { zh: "Nature 暖大地", en: "Warm Earth" },
  monochrome: { zh: "极简黑白灰", en: "Monochrome" },
};

export const VISUAL_STYLE_I18N: Record<string, { zh: string; en: string }> = {
  flat_card: { zh: "现代扁平卡片", en: "Flat Cards" },
  isometric_3d: { zh: "2.5D 立体块", en: "2.5D Isometric" },
  minimal_line: { zh: "极简几何线条", en: "Minimal Line" },
  tensor_math: { zh: "含张量维度/公式", en: "Tensor / Math" },
  real_sample_embedded: { zh: "内嵌真实样本", en: "Embedded Samples" },
  icon_rich: { zh: "图标叙事增强", en: "Icon-Enriched" },
};
