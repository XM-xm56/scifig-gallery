"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { CheckCircle2, ChevronDown, RotateCcw, ShieldCheck } from "lucide-react";
import type { FigureItem, GalleryFilterState, SourceCategory } from "@/lib/types";
import { sortFiguresBySeededDiscovery } from "@/lib/shuffle-discovery";
import { FilterBar, type DirectoryColumnsData } from "./FilterBar";
import { FeaturedMarquee } from "./FeaturedMarquee";
import { BalancedMasonryGrid } from "./BalancedMasonryGrid";
import { FigureCard } from "./FigureCard";
import { FigureInspectorModal } from "./FigureInspectorModal";
import { useMoodboard } from "@/lib/moodboard-store";
import { useLocale } from "@/lib/i18n";

interface GalleryClientProps {
  initialFigures: FigureItem[];
  initialTotalCount: number;
  initialDirectory: DirectoryColumnsData;
  dataMode: "supabase" | "local_seed";
  initialShuffleSeed?: number;
}

const PAGE_SIZE = 60;

const INITIAL_FILTERS: GalleryFilterState = {
  q: "",
  category: "all",
  venue: "all",
  year: "all",
  figureType: "all",
  topology: "all",
  colorFamily: "all",
  sortBy: "random",
};

const APPROVED_STORAGE_KEY = "scifig_human_review_approved_v1";

function isLowChromaSuspect(item: FigureItem): boolean {
  const palette = item.color_palette || [];
  if (palette.length === 0) return true;
  let maxSpread = 0;
  for (const sw of palette) {
    const [r, g, b] = sw.rgb || [128, 128, 128];
    const spread = Math.max(r, g, b) - Math.min(r, g, b);
    if (spread > maxSpread) maxSpread = spread;
  }
  return maxSpread < 30 || item.color_family === "monochrome";
}

export function GalleryClient({
  initialFigures,
  initialTotalCount,
  initialDirectory,
  dataMode,
  initialShuffleSeed = 42,
}: GalleryClientProps) {
  const [figures, setFigures] = useState<FigureItem[]>(initialFigures);
  const [shuffleSeed, setShuffleSeed] = useState<number>(initialShuffleSeed);
  const [fullCatalogReady, setFullCatalogReady] = useState(
    initialFigures.length >= initialTotalCount
  );
  const [filters, setFilters] = useState<GalleryFilterState>(INITIAL_FILTERS);
  const [visibleCount, setVisibleCount] = useState<number>(PAGE_SIZE);
  const [activeFigure, setActiveFigure] = useState<FigureItem | null>(null);
  const [toast, setToast] = useState<string | null>(null);
  const [reviewMode, setReviewMode] = useState<boolean>(false);
  const [reviewFilter, setReviewFilter] = useState<"all" | "low_chroma" | "unreviewed">("all");
  const [approvedIds, setApprovedIds] = useState<Set<string>>(new Set());
  const [rejectedSessionCount, setRejectedSessionCount] = useState<number>(0);
  const [lastRejected, setLastRejected] = useState<FigureItem | null>(null);
  const sentinelRef = useRef<HTMLDivElement | null>(null);
  const heroRef = useRef<HTMLElement | null>(null);
  const [animatedTotal, setAnimatedTotal] = useState<number>(initialTotalCount);
  const { isSavedAnywhere, toggleFigureInBoard } = useMoodboard();
  const { locale } = useLocale();
  const isEn = locale === "en";

  useEffect(() => {
    try {
      const raw = window.localStorage.getItem(APPROVED_STORAGE_KEY);
      if (raw) {
        const arr = JSON.parse(raw);
        if (Array.isArray(arr)) setApprovedIds(new Set(arr.map(String)));
      }
    } catch {
      // ignore
    }
  }, []);

  // Hydrate full fresh catalog via /api/figures (ETag-validated: 304 instant cache hit unless catalog.json changed)
  useEffect(() => {
    if (dataMode !== "local_seed") {
      return;
    }
    let cancelled = false;
    const timer = window.setTimeout(() => {
      fetch("/api/figures", { cache: "no-cache" })
        .then((res) => (res.ok ? res.json() : null))
        .then((payload: { figures?: FigureItem[] } | null) => {
          const rows = payload?.figures;
          if (!cancelled && Array.isArray(rows) && rows.length > 0) {
            setFigures(rows);
            setFullCatalogReady(true);
          }
        })
        .catch((err) => {
          console.error("[SciFig] Failed to hydrate full catalog:", err);
        });
    }, 180);
    return () => {
      cancelled = true;
      window.clearTimeout(timer);
    };
  }, [dataMode]);

  // Allow BackgroundTaskDock "Inspect" button (or /?inspect=id) to open the figure modal
  useEffect(() => {
    const openById = (figureId: string) => {
      const found = figures.find((f) => f.id === figureId);
      if (found) {
        setActiveFigure(found);
      }
    };
    const onOpenFigure = (ev: Event) => {
      const detail = (ev as CustomEvent<{ figureId?: string }>).detail;
      if (detail?.figureId) openById(detail.figureId);
    };
    window.addEventListener("scifig:open-figure", onOpenFigure);

    try {
      const url = new URL(window.location.href);
      const inspectId = url.searchParams.get("inspect");
      if (inspectId) {
        const found = figures.find((f) => f.id === inspectId);
        if (found) {
          setActiveFigure(found);
          url.searchParams.delete("inspect");
          window.history.replaceState({}, "", url.pathname + url.search + url.hash);
        }
      }
    } catch {
      // ignore
    }

    return () => {
      window.removeEventListener("scifig:open-figure", onOpenFigure);
    };
  }, [figures]);

  const notify = useCallback((msg: string) => {
    setToast(msg);
    setTimeout(() => {
      setToast((prev) => (prev === msg ? null : prev));
    }, 2600);
  }, []);

  const handleApproveFigure = useCallback(
    (figureId: string) => {
      setApprovedIds((prev) => {
        const next = new Set(prev);
        if (next.has(figureId)) next.delete(figureId);
        else next.add(figureId);
        try {
          window.localStorage.setItem(
            APPROVED_STORAGE_KEY,
            JSON.stringify(Array.from(next))
          );
        } catch {
          // ignore
        }
        return next;
      });
    },
    []
  );

  const handleRejectFigure = useCallback(
    async (item: FigureItem) => {
      setFigures((prev) => prev.filter((f) => f.id !== item.id));
      setLastRejected(item);
      setRejectedSessionCount((c) => c + 1);
      try {
        const res = await fetch("/api/figures/review", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ action: "reject", figureId: item.id }),
        });
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        notify(
          isEn
            ? `Removed "${item.paper_title.slice(0, 32)}..."`
            : `已永久剔除：${item.paper_title.slice(0, 28)}...`
        );
      } catch (err) {
        // Restore on failure
        setFigures((prev) => [item, ...prev]);
        setRejectedSessionCount((c) => Math.max(0, c - 1));
        notify(
          isEn
            ? `Failed to remove: ${err instanceof Error ? err.message : String(err)}`
            : `剔除失败：${err instanceof Error ? err.message : String(err)}`
        );
      }
    },
    [isEn, notify]
  );

  const handleUndoReject = useCallback(async () => {
    if (!lastRejected) return;
    const target = lastRejected;
    setLastRejected(null);
    setFigures((prev) => (prev.some((f) => f.id === target.id) ? prev : [target, ...prev]));
    setRejectedSessionCount((c) => Math.max(0, c - 1));
    try {
      await fetch("/api/figures/review", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ action: "undo", figure: target }),
      });
      notify(isEn ? "Restored removed figure" : "已撤销上次剔除");
    } catch {
      notify(isEn ? "Undo failed" : "撤销失败");
    }
  }, [isEn, lastRejected, notify]);

  const handleFilterChange = (patch: Partial<GalleryFilterState>) => {
    setFilters((prev) => ({ ...prev, ...patch }));
    setVisibleCount(PAGE_SIZE);
  };

  const handleResetFilters = () => {
    setFilters(INITIAL_FILTERS);
    setShuffleSeed(Math.floor(Math.random() * 1_000_000_000));
    setVisibleCount(PAGE_SIZE);
  };

  const handleReshuffleGallery = () => {
    setFilters((prev) => ({ ...prev, sortBy: "random" }));
    setShuffleSeed(Math.floor(Math.random() * 1_000_000_000));
    setVisibleCount(PAGE_SIZE);
  };

  const isDefaultUnfiltered =
    filters.q.trim() === "" &&
    filters.category === "all" &&
    filters.venue === "all" &&
    filters.year === "all" &&
    filters.figureType === "all" &&
    filters.topology === "all" &&
    filters.colorFamily === "all";

  const directory = useMemo<DirectoryColumnsData>(() => {
    if (!fullCatalogReady) {
      return initialDirectory;
    }

    const buildColumn = (cat: SourceCategory) => {
      const items = figures.filter((f) => {
        if (f.source_category !== cat) return false;
        if (filters.year !== "all" && f.venue_year !== filters.year) return false;
        return true;
      });
      const venueMap = new Map<string, number>();
      for (const it of items) {
        venueMap.set(it.venue, (venueMap.get(it.venue) || 0) + 1);
      }
      for (const f of figures) {
        if (f.source_category === cat && !venueMap.has(f.venue)) {
          venueMap.set(f.venue, 0);
        }
      }
      const venues = Array.from(venueMap.entries())
        .map(([venue, count]) => ({ venue, count }))
        .sort((a, b) => b.count - a.count || a.venue.localeCompare(b.venue));

      return { total: items.length, venues };
    };

    const allYears = Array.from(
      new Set(figures.map((f) => f.venue_year))
    ).sort((a, b) => b - a);

    const years = allYears.map((yr) => {
      const count = figures.filter((f) => {
        if (f.venue_year !== yr) return false;
        if (filters.category !== "all" && f.source_category !== filters.category) {
          return false;
        }
        if (filters.venue !== "all" && f.venue !== filters.venue) {
          return false;
        }
        return true;
      }).length;
      return { year: yr, count };
    });

    return {
      journal: buildColumn("journal"),
      conference: buildColumn("conference"),
      math_modeling: buildColumn("math_modeling"),
      years,
    };
  }, [figures, fullCatalogReady, isDefaultUnfiltered, initialDirectory, filters.year, filters.category, filters.venue]);

  const filteredFigures = useMemo(() => {
    const query = filters.q.trim().toLowerCase();
    const tokens = query ? query.split(/\s+/).filter(Boolean) : [];

    const list = figures.filter((item) => {
      if (filters.category !== "all" && item.source_category !== filters.category) {
        return false;
      }
      if (filters.year !== "all" && item.venue_year !== filters.year) {
        return false;
      }
      if (filters.venue !== "all" && item.venue !== filters.venue) {
        return false;
      }
      if (filters.figureType !== "all" && item.figure_type !== filters.figureType) {
        return false;
      }
      if (filters.topology !== "all" && item.layout_topology !== filters.topology) {
        return false;
      }
      if (filters.colorFamily !== "all" && item.color_family !== filters.colorFamily) {
        return false;
      }
      if (tokens.length > 0) {
        const haystack = [
          item.paper_title,
          item.venue,
          String(item.venue_year),
          item.award_or_track ?? "",
          item.summary_zh,
          item.summary_en,
          item.caption,
          ...item.paper_authors,
          ...item.design_takeaways,
          ...item.domains,
        ]
          .join(" ")
          .toLowerCase();
        if (!tokens.every((tok) => haystack.includes(tok))) return false;
      }
      if (reviewMode && reviewFilter === "low_chroma" && !isLowChromaSuspect(item)) {
        return false;
      }
      if (reviewMode && reviewFilter === "unreviewed" && approvedIds.has(item.id)) {
        return false;
      }
      return true;
    });

    if (filters.sortBy === "random") {
      return sortFiguresBySeededDiscovery(list, shuffleSeed);
    }

    return [...list].sort((a, b) => {
      if (filters.sortBy === "quality" && b.quality_score !== a.quality_score) {
        return b.quality_score - a.quality_score;
      }
      return b.created_at.localeCompare(a.created_at);
    });
  }, [figures, filters, shuffleSeed, reviewMode, reviewFilter, approvedIds]);

  const hasMore = visibleCount < filteredFigures.length;

  useEffect(() => {
    const el = sentinelRef.current;
    if (!el || !hasMore) return;
    const obs = new IntersectionObserver(
      (entries) => {
        if (entries.some((e) => e.isIntersecting)) {
          setVisibleCount((prev) => Math.min(prev + PAGE_SIZE, filteredFigures.length));
        }
      },
      { rootMargin: "700px 0px" }
    );
    obs.observe(el);
    return () => obs.disconnect();
  }, [hasMore, filteredFigures.length]);

  const visibleFigures = useMemo(
    () => filteredFigures.slice(0, visibleCount),
    [filteredFigures, visibleCount]
  );

  const displayTotalCount = fullCatalogReady ? figures.length : initialTotalCount;
  const displayFilteredCount =
    !fullCatalogReady && isDefaultUnfiltered ? initialTotalCount : filteredFigures.length;

  // Smooth animated counter roll-up for the Hero figure count
  useEffect(() => {
    let rafId = 0;
    const target = displayTotalCount;
    const startVal = Math.max(0, Math.round(target * 0.72));
    const startTs = performance.now();
    const duration = 750;
    const step = (now: number) => {
      const t = Math.min(1, (now - startTs) / duration);
      const eased = 1 - Math.pow(1 - t, 3);
      setAnimatedTotal(Math.round(startVal + (target - startVal) * eased));
      if (t < 1) rafId = requestAnimationFrame(step);
    };
    rafId = requestAnimationFrame(step);
    return () => cancelAnimationFrame(rafId);
  }, [displayTotalCount]);

  const handleHeroMouseMove = (e: React.MouseEvent<HTMLElement>) => {
    const el = heroRef.current;
    if (!el) return;
    const rect = el.getBoundingClientRect();
    const px = (e.clientX - rect.left) / Math.max(1, rect.width);
    const py = (e.clientY - rect.top) / Math.max(1, rect.height);
    const ry = (px - 0.5) * 4.2;
    const rx = (0.5 - py) * 3.4;
    el.style.setProperty("--hrx", `${rx.toFixed(2)}deg`);
    el.style.setProperty("--hry", `${ry.toFixed(2)}deg`);
    el.style.setProperty("--hmx", `${(px * 100).toFixed(1)}%`);
    el.style.setProperty("--hmy", `${(py * 100).toFixed(1)}%`);
    el.style.setProperty("--hglare", "1");
  };

  const handleHeroMouseLeave = () => {
    const el = heroRef.current;
    if (!el) return;
    el.style.setProperty("--hrx", "0deg");
    el.style.setProperty("--hry", "0deg");
    el.style.setProperty("--hglare", "0");
  };

  const filterAnimKey = `${filters.category}|${filters.venue}|${filters.year}|${filters.figureType}|${filters.topology}|${filters.colorFamily}|${filters.sortBy}|${shuffleSeed}|${filters.q.trim()}|${reviewMode}|${reviewFilter}`;

  return (
    <div className="w-full max-w-[1920px] mx-auto px-3 sm:px-5 lg:px-6 py-4 sm:py-6 space-y-5">
      {/* Whole-Page Unified 3D Sculptural Ceramic Hero Stage */}
      <div style={{ perspective: "1350px" }}>
        <section
          ref={heroRef}
          onMouseMove={handleHeroMouseMove}
          onMouseLeave={handleHeroMouseLeave}
          style={{
            transform:
              "rotateX(var(--hrx, 0deg)) rotateY(var(--hry, 0deg)) translateZ(0)",
            transition: "transform 0.2s cubic-bezier(0.22, 1, 0.36, 1)",
          }}
          className="relative overflow-hidden rounded-3xl spatial-dark-stage text-[#1f2530] px-6 py-7 sm:px-9 sm:py-8 animate-spatial-in"
        >
          {/* Soft Ceramic Specular Studio Light Beam Following Cursor */}
          <div
            aria-hidden="true"
            className="pointer-events-none absolute inset-0 transition-opacity duration-300"
            style={{
              opacity: "var(--hglare, 0)",
              background:
                "radial-gradient(540px circle at var(--hmx, 50%) var(--hmy, 50%), rgba(255, 255, 255, 0.85), rgba(203, 213, 225, 0.22) 42%, transparent 72%)",
            }}
          />
          {/* Subtle Brushed-Silver 3D Perspective Floor Grid */}
          <div
            aria-hidden="true"
            className="pointer-events-none absolute inset-x-0 -bottom-8 h-32 bg-perspective-floor opacity-50"
          />

          <div className="relative flex flex-col lg:flex-row lg:items-end justify-between gap-6">
            <div className="space-y-2 max-w-2xl">
              <h1 className="text-2xl sm:text-3xl font-extrabold tracking-tight text-[#1e2430]">
                {isEn
                  ? "Academic & Math Modeling Figure Gallery"
                  : "顶会 · 顶刊 · 数学建模 科研图表画廊"}
              </h1>
              <p className="text-xs sm:text-sm text-slate-500 leading-relaxed">
                {isEn
                  ? "Curated motivation teasers, model architectures & O-Prize flowcharts — click any figure to inspect layout topology and 5-color palettes."
                  : "精选开篇动机图、模型架构图与美赛 O 奖流程图，点击任意作品即可拆解构图与五色科研色卡。"}
              </p>
            </div>

            {/* 3D Sculpted Ceramic Metric Blocks */}
            <div className="flex items-center gap-3 sm:gap-3.5 text-left shrink-0">
              <div className="px-4 py-2.5 rounded-2xl bg-white/80 border border-white/95 backdrop-blur-md shadow-[0_10px_24px_-14px_rgba(15,23,42,0.18),inset_0_1px_0_rgba(255,255,255,1)] hover:-translate-y-0.5 transition-transform">
                <div className="text-xl sm:text-2xl font-extrabold tracking-tight tabular-nums text-[#1e2430]">
                  {animatedTotal.toLocaleString()}
                </div>
                <div className="text-[11px] text-slate-500">
                  {isEn ? "Curated Figures" : "收录图表"}
                </div>
              </div>
              <div className="px-4 py-2.5 rounded-2xl bg-white/80 border border-white/95 backdrop-blur-md shadow-[0_10px_24px_-14px_rgba(15,23,42,0.18),inset_0_1px_0_rgba(255,255,255,1)] hover:-translate-y-0.5 transition-transform">
                <div className="text-xl sm:text-2xl font-extrabold tracking-tight tabular-nums text-[#1e2430]">
                  {directory.journal.venues.length +
                    directory.conference.venues.length +
                    directory.math_modeling.venues.length}
                </div>
                <div className="text-[11px] text-slate-500">
                  {isEn ? "Top Venues" : "顶刊顶会赛事"}
                </div>
              </div>
              <div className="px-4 py-2.5 rounded-2xl bg-[#dfe5ee]/75 border border-white/90 backdrop-blur-md shadow-[0_10px_24px_-14px_rgba(15,23,42,0.18),inset_0_1px_0_rgba(255,255,255,0.95)] hover:-translate-y-0.5 transition-transform">
                <div className="text-xl sm:text-2xl font-extrabold tracking-tight text-[#334054]">
                  {isEn ? "5-Color" : "5 色"}
                </div>
                <div className="text-[11px] text-slate-500">
                  {isEn ? "LaTeX / PPT Palettes" : "LaTeX / PPT 色卡"}
                </div>
              </div>
            </div>
          </div>
        </section>
      </div>

      {/* Full-Pool Random Flowing Showcase Window */}
      <FeaturedMarquee
        allFigures={figures}
        onSelectFigure={(fig) => setActiveFigure(fig)}
      />

      {/* Multi-Faceted Filter Bar */}
      <FilterBar
        filters={filters}
        onChange={handleFilterChange}
        onReset={handleResetFilters}
        onReshuffle={handleReshuffleGallery}
        directory={directory}
        totalCount={displayTotalCount}
        filteredCount={displayFilteredCount}
      />

      {/* Human Review Mode Bar */}
      <div
        className={`rounded-2xl px-4 py-3 flex flex-wrap items-center justify-between gap-3 transition-all animate-spatial-in ${
          reviewMode
            ? "bg-rose-50/85 backdrop-blur-xl border border-rose-200 shadow-sm"
            : "spatial-glass-card"
        }`}
        style={{ animationDelay: "180ms" }}
      >
        <div className="flex flex-wrap items-center gap-2.5">
          <button
            type="button"
            onClick={() => {
              setReviewMode((v) => !v);
              setReviewFilter("all");
            }}
            className={`inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-xl text-xs font-bold transition-all whitespace-nowrap shrink-0 ${
              reviewMode
                ? "bg-rose-600 hover:bg-rose-700 text-white shadow-sm"
                : "bg-slate-900 hover:bg-slate-800 text-white"
            }`}
          >
            <ShieldCheck className="w-3.5 h-3.5 shrink-0" />
            <span>
              {reviewMode
                ? isEn
                  ? "Exit Review Mode"
                  : "退出人工审查"
                : isEn
                  ? "Human Review Mode"
                  : "开启人工审查"}
            </span>
          </button>

          {reviewMode && (
            <div className="inline-flex items-center gap-1 p-1 rounded-xl bg-white border border-rose-200/80 text-xs font-semibold">
              {(
                [
                  { id: "all", zh: "全部图表", en: "All" },
                  { id: "low_chroma", zh: "优先查黑白/疑似纯文字", en: "Low-Chroma / Text Suspects" },
                  { id: "unreviewed", zh: "仅看未审查", en: "Unreviewed" },
                ] as const
              ).map((tab) => (
                <button
                  key={tab.id}
                  type="button"
                  onClick={() => {
                    setReviewFilter(tab.id);
                    setVisibleCount(PAGE_SIZE);
                  }}
                  className={`px-2.5 py-1 rounded-lg transition-all whitespace-nowrap ${
                    reviewFilter === tab.id
                      ? "bg-rose-600 text-white shadow-sm"
                      : "text-slate-600 hover:text-slate-900"
                  }`}
                >
                  {isEn ? tab.en : tab.zh}
                </button>
              ))}
            </div>
          )}
        </div>

        {reviewMode && (
          <div className="flex items-center gap-3 text-xs font-semibold">
            <span className="inline-flex items-center gap-1 text-emerald-700 whitespace-nowrap">
              <CheckCircle2 className="w-3.5 h-3.5" />
              {isEn ? `Kept ${approvedIds.size}` : `已保留 ${approvedIds.size}`}
            </span>
            <span className="text-rose-700 whitespace-nowrap">
              {isEn ? `Removed ${rejectedSessionCount}` : `本次剔除 ${rejectedSessionCount}`}
            </span>
            {lastRejected && (
              <button
                type="button"
                onClick={handleUndoReject}
                className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-white hover:bg-slate-50 text-slate-800 border border-slate-300 shadow-xs whitespace-nowrap"
              >
                <RotateCcw className="w-3 h-3" />
                <span>{isEn ? "Undo" : "撤销上次剔除"}</span>
              </button>
            )}
          </div>
        )}
      </div>

      {/* Chunked Masonry Grid */}
      {filteredFigures.length === 0 ? (
        <div className="bg-white border border-slate-200/80 rounded-2xl p-14 text-center space-y-3">
          <p className="text-base font-semibold text-slate-700">
            {isEn
              ? "No figures match the current filters"
              : "暂无匹配当前筛选条件的图表"}
          </p>
          <button
            type="button"
            onClick={handleResetFilters}
            className="px-4 py-2 rounded-xl bg-indigo-600 text-white text-xs font-semibold hover:bg-indigo-700 transition-colors"
          >
            {isEn ? "Reset Filters" : "重置筛选"}
          </button>
        </div>
      ) : (
        <div key={filterAnimKey} className="space-y-4">
          <BalancedMasonryGrid
            items={visibleFigures}
            renderItem={(item, idx) => (
              <FigureCard
                key={item.id}
                item={item}
                revealIndex={idx}
                saved={isSavedAnywhere(item.id)}
                onToggleSave={(id) => toggleFigureInBoard(id)}
                onOpenDetail={(fig) => setActiveFigure(fig)}
                onNotify={notify}
                reviewMode={reviewMode}
                approved={approvedIds.has(item.id)}
                onApprove={handleApproveFigure}
                onReject={handleRejectFigure}
              />
            )}
          />

          {/* Sentinel & Load More */}
          <div ref={sentinelRef} className="pt-4 pb-2 flex flex-col items-center justify-center">
            {hasMore && (
              <button
                type="button"
                onClick={() =>
                  setVisibleCount((prev) =>
                    Math.min(prev + PAGE_SIZE, filteredFigures.length)
                  )
                }
                className="inline-flex items-center gap-1.5 px-5 py-2.5 rounded-xl bg-white hover:bg-slate-50 text-slate-700 border border-slate-200/80 shadow-sm text-xs font-semibold transition-all"
              >
                <ChevronDown className="w-4 h-4 text-indigo-600" />
                <span>
                  {isEn ? "Load More" : "加载更多"}（{visibleFigures.length.toLocaleString()} /{" "}
                  {filteredFigures.length.toLocaleString()}）
                </span>
              </button>
            )}
          </div>
        </div>
      )}

      {/* Inspector Modal */}
      <FigureInspectorModal
        item={activeFigure}
        onClose={() => setActiveFigure(null)}
        onNotify={notify}
        onRejectFigure={handleRejectFigure}
      />

      {/* Floating Toast */}
      {toast && (
        <div className="fixed bottom-6 left-1/2 -translate-x-1/2 z-[55] px-4 py-2.5 rounded-xl bg-slate-900 text-white text-xs font-medium shadow-xl border border-slate-700 max-w-[90vw] truncate">
          {toast}
        </div>
      )}
    </div>
  );
}
