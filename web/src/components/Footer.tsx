"use client";

import { Star } from "lucide-react";
import { useLocale } from "@/lib/i18n";
import { GitHubMark } from "@/components/GitHubButtons";
import {
  GITHUB_OWNER,
  GITHUB_PROFILE_URL,
  GITHUB_REPO_URL,
} from "@/lib/site-links";

export function Footer() {
  const { locale } = useLocale();
  const isEn = locale === "en";

  return (
    <footer className="relative border-t border-white/85 bg-[#f2f1ed]/80 backdrop-blur-xl py-6 mt-14">
      <div
        aria-hidden="true"
        className="pointer-events-none absolute inset-x-0 top-0 h-px bg-gradient-to-r from-transparent via-stone-400/30 to-transparent"
      />
      <div className="w-full max-w-[1920px] mx-auto px-3 sm:px-5 lg:px-6 flex flex-col sm:flex-row items-center justify-between gap-3 text-xs text-slate-500">
        <span>
          {isEn
            ? "SciFig Gallery · Visual Composition & Scientific Palette Index"
            : "SciFig 科研画廊 · 学术论文与数学建模视觉构图索引"}
        </span>
        <div className="flex flex-wrap items-center justify-center gap-4">
          <a
            href={GITHUB_REPO_URL}
            target="_blank"
            rel="noopener noreferrer"
            className="inline-flex items-center gap-1 text-slate-600 hover:text-amber-700 font-medium transition-colors"
          >
            <Star className="w-3.5 h-3.5 text-amber-500" />
            <span>{isEn ? "Star on GitHub" : "给项目点 Star"}</span>
          </a>
          <a
            href={GITHUB_PROFILE_URL}
            target="_blank"
            rel="noopener noreferrer"
            className="inline-flex items-center gap-1.5 text-slate-600 hover:text-slate-900 font-medium transition-colors"
          >
            <GitHubMark className="w-3.5 h-3.5" />
            <span>@{GITHUB_OWNER}</span>
          </a>
          <a
            href="/copyright"
            className="text-slate-600 hover:text-slate-900 font-medium transition-colors"
          >
            {isEn ? "Copyright & Takedown Policy →" : "版权说明与下架通道 →"}
          </a>
        </div>
      </div>
    </footer>
  );
}
