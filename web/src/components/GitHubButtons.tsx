"use client";

import { useEffect, useState } from "react";
import { Star } from "lucide-react";
import { useLocale } from "@/lib/i18n";
import { UpdateButton } from "@/components/UpdateButton";
import {
  GITHUB_OWNER,
  GITHUB_PROFILE_URL,
  GITHUB_REPO,
  GITHUB_REPO_URL,
} from "@/lib/site-links";

function formatStarCount(count: number): string {
  if (count >= 10000) return `${(count / 1000).toFixed(0)}k`;
  if (count >= 1000) return `${(count / 1000).toFixed(1)}k`;
  return String(count);
}

export function GitHubMark({ className = "w-4 h-4" }: { className?: string }) {
  return (
    <svg
      viewBox="0 0 24 24"
      fill="currentColor"
      aria-hidden="true"
      className={className}
    >
      <path
        fillRule="evenodd"
        clipRule="evenodd"
        d="M12 2C6.477 2 2 6.484 2 12.017c0 4.425 2.865 8.18 6.839 9.504.5.092.682-.217.682-.483 0-.237-.008-.868-.013-1.703-2.782.605-3.369-1.343-3.369-1.343-.454-1.158-1.11-1.466-1.11-1.466-.908-.62.069-.608.069-.608 1.003.07 1.53 1.032 1.53 1.032.892 1.53 2.341 1.088 2.91.832.092-.647.35-1.088.636-1.338-2.22-.253-4.555-1.113-4.555-4.951 0-1.093.39-1.988 1.029-2.688-.103-.253-.446-1.272.098-2.65 0 0 .84-.27 2.75 1.026A9.564 9.564 0 0 1 12 6.844a9.59 9.59 0 0 1 2.504.337c1.909-1.296 2.747-1.027 2.747-1.027.546 1.379.202 2.398.1 2.651.64.7 1.028 1.595 1.028 2.688 0 3.848-2.339 4.695-4.566 4.943.359.309.678.92.678 1.855 0 1.338-.012 2.419-.012 2.747 0 .268.18.58.688.482A10.02 10.02 0 0 0 22 12.017C22 6.484 17.522 2 12 2Z"
      />
    </svg>
  );
}

export function GitHubButtons() {
  const { locale } = useLocale();
  const isEn = locale === "en";
  const [stars, setStars] = useState<number | null>(null);

  useEffect(() => {
    let active = true;
    const cacheKey = "scifig_gh_stars_v1";
    try {
      const raw = window.sessionStorage.getItem(cacheKey);
      if (raw) {
        const parsed = JSON.parse(raw) as { stars?: number | null; ts?: number };
        if (typeof parsed.ts === "number" && Date.now() - parsed.ts < 10 * 60 * 1000) {
          if (typeof parsed.stars === "number") setStars(parsed.stars);
          return;
        }
      }
    } catch {
      // ignore storage errors
    }

    fetch("/api/github-stars")
      .then((res) => (res.ok ? res.json() : null))
      .then((data: { stars?: number | null } | null) => {
        if (!active) return;
        const val = typeof data?.stars === "number" ? data.stars : null;
        if (val !== null) setStars(val);
        try {
          window.sessionStorage.setItem(
            cacheKey,
            JSON.stringify({ stars: val, ts: Date.now() })
          );
        } catch {
          // ignore
        }
      })
      .catch(() => {
        // Silent fallback: keep showing the Star button without count
      });
    return () => {
      active = false;
    };
  }, []);

  return (
    <div className="inline-flex items-center gap-1.5 shrink-0">
      {/* One-Click Local Self-Update Button (auto-hides on public remote hosts) */}
      <UpdateButton />

      {/* Star Repository Button */}
      <a
        href={GITHUB_REPO_URL}
        target="_blank"
        rel="noopener noreferrer"
        title={
          isEn
            ? `Star ${GITHUB_OWNER}/${GITHUB_REPO} on GitHub`
            : `去 GitHub 给 ${GITHUB_OWNER}/${GITHUB_REPO} 点个 Star`
        }
        aria-label={
          isEn
            ? `Star ${GITHUB_OWNER}/${GITHUB_REPO} on GitHub`
            : `给本项目点 Star`
        }
        className="group inline-flex items-center gap-1.5 px-2.5 sm:px-3 py-1.5 rounded-2xl bg-gradient-to-b from-white to-[#f4f1ea] hover:from-[#fffdf7] hover:to-[#f8f1df] border border-white/90 hover:border-amber-300/80 text-[#262729] text-xs sm:text-[13px] font-semibold whitespace-nowrap shadow-[0_6px_14px_-8px_rgba(34,32,28,0.24),inset_0_1px_0_rgba(255,255,255,1)] hover:-translate-y-[1px] hover:shadow-[0_10px_18px_-8px_rgba(217,119,6,0.28),inset_0_1px_0_rgba(255,255,255,1)] transition-all duration-200"
      >
        <Star className="w-3.5 h-3.5 text-amber-500 fill-amber-400/30 group-hover:fill-amber-400 group-hover:scale-110 transition-all duration-200 shrink-0" />
        <span>Star</span>
        {stars !== null && (
          <span className="ml-0.5 px-1.5 py-0.5 rounded-full bg-[#e8e5de]/90 group-hover:bg-amber-100/90 text-[#33363b] group-hover:text-amber-800 text-[11px] leading-none font-bold tabular-nums transition-colors">
            {formatStarCount(stars)}
          </span>
        )}
      </a>

      {/* Personal GitHub Profile Link Button */}
      <a
        href={GITHUB_PROFILE_URL}
        target="_blank"
        rel="noopener noreferrer"
        title={
          isEn
            ? `Visit GitHub (@${GITHUB_OWNER})`
            : `访问我的 GitHub 主页（@${GITHUB_OWNER}）`
        }
        aria-label={isEn ? `GitHub profile ${GITHUB_OWNER}` : `我的 GitHub 主页`}
        className="group inline-flex items-center gap-1.5 px-2.5 sm:px-3 py-1.5 rounded-2xl bg-gradient-to-b from-[#3d4047] to-[#26282d] hover:from-[#494d55] hover:to-[#1f2125] border border-white/20 text-[#faf9f6] text-xs sm:text-[13px] font-semibold whitespace-nowrap shadow-[0_8px_16px_-8px_rgba(24,24,27,0.5),inset_0_1px_0_rgba(255,255,255,0.22)] hover:-translate-y-[1px] transition-all duration-200"
      >
        <GitHubMark className="w-3.5 h-3.5 shrink-0 group-hover:scale-105 transition-transform" />
        <span className="hidden sm:inline">GitHub</span>
      </a>
    </div>
  );
}
