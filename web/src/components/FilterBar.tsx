"use client";

import {
  Award,
  BookOpen,
  Calendar,
  Cpu,
  RotateCcw,
  Search,
  Shuffle,
  Sparkles,
} from "lucide-react";
import {
  COLOR_FAMILY_META,
  FIGURE_TYPE_META,
  TOPOLOGY_META,
  type ColorFamily,
  type FigureType,
  type GalleryFilterState,
  type LayoutTopology,
  type SourceCategory,
} from "@/lib/types";
import {
  COLOR_FAMILY_I18N,
  FIGURE_ROLE_I18N,
  TOPOLOGY_I18N,
  formatVenue,
  useLocale,
} from "@/lib/i18n";

export interface VenueCountItem {
  venue: string;
  count: number;
}

export interface YearCountItem {
  year: number;
  count: number;
}

export interface DirectoryColumnsData {
  journal: { total: number; venues: VenueCountItem[] };
  conference: { total: number; venues: VenueCountItem[] };
  math_modeling: { total: number; venues: VenueCountItem[] };
  years: YearCountItem[];
}

interface FilterBarProps {
  filters: GalleryFilterState;
  onChange: (patch: Partial<GalleryFilterState>) => void;
  onReset: () => void;
  onReshuffle?: () => void;
  directory: DirectoryColumnsData;
  totalCount: number;
  filteredCount: number;
}

export function FilterBar({
  filters,
  onChange,
  onReset,
  onReshuffle,
  directory,
  totalCount,
  filteredCount,
}: FilterBarProps) {
  const { locale } = useLocale();
  const isEn = locale === "en";
  const allWord = isEn ? "All" : "全部";

  const hasActiveFilter =
    filters.q.trim() !== "" ||
    filters.category !== "all" ||
    filters.venue !== "all" ||
    filters.year !== "all" ||
    filters.figureType !== "all" ||
    filters.topology !== "all" ||
    filters.colorFamily !== "all";

  const sourceRows: {
    key: SourceCategory;
    title: string;
    icon: typeof BookOpen;
    data: { total: number; venues: VenueCountItem[] };
  }[] = [
    {
      key: "journal",
      title: isEn ? "Journals" : "顶刊",
      icon: BookOpen,
      data: directory.journal,
    },
    {
      key: "conference",
      title: isEn ? "Conferences" : "顶会",
      icon: Cpu,
      data: directory.conference,
    },
    {
      key: "math_modeling",
      title: isEn ? "Modeling" : "数学建模",
      icon: Award,
      data: directory.math_modeling,
    },
  ];

  const labelColClass = isEn
    ? "py-2.5 grid grid-cols-1 sm:grid-cols-[110px_1fr] items-start gap-2 sm:gap-3"
    : "py-2.5 grid grid-cols-1 sm:grid-cols-[88px_1fr] items-start gap-2 sm:gap-3";

  return (
    <section
      className="spatial-glass-card rounded-3xl p-4 sm:p-5 space-y-3 animate-spatial-in"
      style={{ animationDelay: "140ms" }}
    >
      {/* Search + Sort + Count */}
      <div className="flex flex-col md:flex-row gap-3 items-stretch md:items-center justify-between pb-3 border-b border-slate-100">
        <div className="relative flex-1">
          <Search className="w-4 h-4 text-slate-400 absolute left-3.5 top-1/2 -translate-y-1/2" />
          <input
            type="text"
            value={filters.q}
            onChange={(e) => onChange({ q: e.target.value })}
            placeholder={
              isEn
                ? "Search paper titles, methods, venues, or contests..."
                : "搜索论文标题、方法关键词、会议或赛题..."
            }
            className="w-full pl-10 pr-4 py-2 text-sm rounded-xl border border-slate-200/90 bg-white/75 focus:bg-white focus:outline-none focus:ring-2 focus:ring-slate-400/20 focus:border-slate-400 shadow-[inset_0_1px_2px_rgba(15,23,42,0.05)] transition-all"
          />
        </div>

        <div className="flex items-center justify-between md:justify-end gap-3">
          <div className="inline-flex items-center rounded-xl border border-white/85 p-0.5 bg-[#e5e3dd]/85 shadow-[inset_0_1px_3px_rgba(34,32,28,0.07)] text-xs">
            <button
              type="button"
              onClick={() => {
                if (onReshuffle) {
                  onReshuffle();
                } else {
                  onChange({ sortBy: "random" });
                }
              }}
              title={
                isEn
                  ? "Fresh random discovery mix — click again to reshuffle"
                  : "每次进入随机混排全库高分图，再次点击立即换一批"
              }
              className={`inline-flex items-center gap-1 px-3 py-1.5 rounded-lg font-semibold transition-all whitespace-nowrap ${
                filters.sortBy === "random"
                  ? "bg-white text-[#1f2530] shadow-sm"
                  : "text-slate-500 hover:text-slate-900"
              }`}
            >
              <Shuffle className="w-3.5 h-3.5 text-slate-500" />
              {isEn ? "Discover" : "随机发现"}
            </button>
            <button
              type="button"
              onClick={() => onChange({ sortBy: "quality" })}
              className={`inline-flex items-center gap-1 px-3 py-1.5 rounded-lg font-semibold transition-all whitespace-nowrap ${
                filters.sortBy === "quality"
                  ? "bg-white text-[#1f2530] shadow-sm"
                  : "text-slate-500 hover:text-slate-900"
              }`}
            >
              <Sparkles className="w-3.5 h-3.5 text-slate-500" />
              {isEn ? "Featured" : "精选优先"}
            </button>
            <button
              type="button"
              onClick={() => onChange({ sortBy: "latest" })}
              className={`px-3 py-1.5 rounded-lg font-semibold transition-all whitespace-nowrap ${
                filters.sortBy === "latest"
                  ? "bg-white text-[#1f2530] shadow-sm"
                  : "text-slate-500 hover:text-slate-900"
              }`}
            >
              {isEn ? "Latest" : "最新年份"}
            </button>
          </div>

          <span className="text-xs text-slate-400 whitespace-nowrap tabular-nums">
            <strong className="text-slate-700 font-bold">{filteredCount.toLocaleString()}</strong> /{" "}
            {totalCount.toLocaleString()}
          </span>

          {hasActiveFilter && (
            <button
              type="button"
              onClick={onReset}
              className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg text-xs font-semibold text-slate-600 bg-slate-200/75 hover:bg-slate-300/70 hover:text-slate-900 transition-colors"
            >
              <RotateCcw className="w-3.5 h-3.5" />
              {isEn ? "Reset" : "重置"}
            </button>
          )}
        </div>
      </div>

      {/* Aligned Directory Stack (auto-hides empty source categories) */}
      <div className="divide-y divide-slate-200/55 text-xs">
        {sourceRows.filter((row) => row.data.total > 0).map((row) => {
          const Icon = row.icon;
          const isCategoryAllSelected =
            filters.category === row.key && filters.venue === "all";

          return (
            <div key={row.key} className={labelColClass}>
              <div className="inline-flex items-center gap-1.5 font-bold text-slate-600 pt-1">
                <Icon className="w-3.5 h-3.5 text-slate-400 shrink-0" />
                <span>{row.title}</span>
              </div>

              <div className="flex flex-wrap items-center gap-1.5">
                <button
                  type="button"
                  onClick={() =>
                    onChange(
                      isCategoryAllSelected
                        ? { category: "all", venue: "all" }
                        : { category: row.key, venue: "all" }
                    )
                  }
                  className={`inline-flex items-center gap-1 px-2.5 py-1 rounded-lg font-medium border transition-all ${
                    isCategoryAllSelected
                      ? "spatial-pill-active"
                      : "spatial-pill-idle"
                  }`}
                >
                  <span>{allWord}</span>
                  <span
                    className={`text-[10px] tabular-nums ${
                      isCategoryAllSelected ? "text-slate-300" : "text-slate-400"
                    }`}
                  >
                    {row.data.total}
                  </span>
                </button>

                {row.data.venues.map((vItem) => {
                  const activeVenue =
                    filters.category === row.key && filters.venue === vItem.venue;
                  return (
                    <button
                      key={vItem.venue}
                      type="button"
                      onClick={() =>
                        onChange(
                          activeVenue
                            ? { category: "all", venue: "all" }
                            : { category: row.key, venue: vItem.venue }
                        )
                      }
                      className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg font-medium border transition-all ${
                        activeVenue
                          ? "spatial-pill-active"
                          : "spatial-pill-idle"
                      }`}
                    >
                      <span>{formatVenue(vItem.venue, locale)}</span>
                      <span
                        className={`text-[10px] tabular-nums ${
                          activeVenue ? "text-slate-300" : "text-slate-400"
                        }`}
                      >
                        {vItem.count}
                      </span>
                    </button>
                  );
                })}
              </div>
            </div>
          );
        })}

        {/* Row 4: Year */}
        <div className={labelColClass}>
          <div className="inline-flex items-center gap-1.5 font-bold text-slate-600 pt-1">
            <Calendar className="w-3.5 h-3.5 text-slate-400 shrink-0" />
            <span>{isEn ? "Year" : "年份"}</span>
          </div>

          <div className="flex flex-wrap items-center gap-1.5">
            <button
              type="button"
              onClick={() => onChange({ year: "all" })}
              className={`px-2.5 py-1 rounded-lg font-medium border transition-all ${
                filters.year === "all"
                  ? "spatial-pill-active"
                  : "spatial-pill-idle"
              }`}
            >
              {allWord}
            </button>
            {directory.years.map((yItem) => {
              const activeYear = filters.year === yItem.year;
              return (
                <button
                  key={yItem.year}
                  type="button"
                  onClick={() =>
                    onChange({ year: activeYear ? "all" : yItem.year })
                  }
                  className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg font-semibold tabular-nums border transition-all ${
                    activeYear
                      ? "spatial-pill-active"
                      : "spatial-pill-idle"
                  }`}
                >
                  <span>{yItem.year}</span>
                  <span
                    className={`text-[10px] font-normal ${
                      activeYear ? "text-slate-300" : "text-slate-400"
                    }`}
                  >
                    {yItem.count}
                  </span>
                </button>
              );
            })}
          </div>
        </div>

        {/* Row 5: Role */}
        <div className={labelColClass}>
          <div className="font-bold text-slate-600 pt-1">
            {isEn ? "Role" : "图表角色"}
          </div>
          <div className="flex flex-wrap items-center gap-1.5">
            <button
              type="button"
              onClick={() => onChange({ figureType: "all" })}
              className={`px-2.5 py-1 rounded-lg font-medium border transition-all ${
                filters.figureType === "all"
                  ? "spatial-pill-active"
                  : "spatial-pill-idle"
              }`}
            >
              {allWord}
            </button>
            {(Object.keys(FIGURE_TYPE_META) as FigureType[]).map((ft) => {
              const roleI18n = FIGURE_ROLE_I18N[ft];
              const active = filters.figureType === ft;
              return (
                <button
                  key={ft}
                  type="button"
                  title={isEn ? roleI18n.descEn : roleI18n.descZh}
                  onClick={() => onChange({ figureType: active ? "all" : ft })}
                  className={`px-2.5 py-1 rounded-lg font-medium border transition-all ${
                    active
                      ? "spatial-pill-active"
                      : "spatial-pill-idle"
                  }`}
                >
                  {isEn ? roleI18n.en : roleI18n.zh}
                </button>
              );
            })}
          </div>
        </div>

        {/* Row 6: Topology */}
        <div className={labelColClass}>
          <div className="font-bold text-slate-600 pt-1">
            {isEn ? "Topology" : "构图拓扑"}
          </div>
          <div className="flex flex-wrap items-center gap-1.5">
            <button
              type="button"
              onClick={() => onChange({ topology: "all" })}
              className={`px-2.5 py-1 rounded-lg font-medium border transition-all ${
                filters.topology === "all"
                  ? "spatial-pill-active"
                  : "spatial-pill-idle"
              }`}
            >
              {allWord}
            </button>
            {(Object.keys(TOPOLOGY_META) as LayoutTopology[]).map((tp) => {
              const meta = TOPOLOGY_META[tp];
              const topoI18n = TOPOLOGY_I18N[tp];
              const active = filters.topology === tp;
              return (
                <button
                  key={tp}
                  type="button"
                  onClick={() => onChange({ topology: active ? "all" : tp })}
                  className={`inline-flex items-center gap-1 px-2.5 py-1 rounded-lg font-medium border transition-all ${
                    active
                      ? "spatial-pill-active"
                      : "spatial-pill-idle"
                  }`}
                >
                  <span className="opacity-70">{meta.symbol}</span>
                  <span>{isEn ? topoI18n.en : topoI18n.zh}</span>
                </button>
              );
            })}
          </div>
        </div>

        {/* Row 7: Palette */}
        <div
          className={
            isEn
              ? "pt-2.5 grid grid-cols-1 sm:grid-cols-[110px_1fr] items-start gap-2 sm:gap-3"
              : "pt-2.5 grid grid-cols-1 sm:grid-cols-[88px_1fr] items-start gap-2 sm:gap-3"
          }
        >
          <div className="font-bold text-slate-600 pt-1">
            {isEn ? "Palette" : "学术色系"}
          </div>
          <div className="flex flex-wrap items-center gap-1.5">
            <button
              type="button"
              onClick={() => onChange({ colorFamily: "all" })}
              className={`px-2.5 py-1 rounded-lg font-medium border transition-all ${
                filters.colorFamily === "all"
                  ? "spatial-pill-active"
                  : "spatial-pill-idle"
              }`}
            >
              {allWord}
            </button>
            {(Object.keys(COLOR_FAMILY_META) as ColorFamily[]).map((cf) => {
              const meta = COLOR_FAMILY_META[cf];
              const cfI18n = COLOR_FAMILY_I18N[cf];
              const active = filters.colorFamily === cf;
              return (
                <button
                  key={cf}
                  type="button"
                  onClick={() => onChange({ colorFamily: active ? "all" : cf })}
                  className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg font-medium border transition-all ${
                    active
                      ? "spatial-pill-active"
                      : "spatial-pill-idle"
                  }`}
                >
                  <span className="inline-flex -space-x-1">
                    <span
                      className="w-3 h-3 rounded-full border border-white"
                      style={{ backgroundColor: meta.swatches[0] }}
                    />
                    <span
                      className="w-3 h-3 rounded-full border border-white"
                      style={{ backgroundColor: meta.swatches[1] }}
                    />
                  </span>
                  <span>{isEn ? cfI18n.en : cfI18n.zh}</span>
                </button>
              );
            })}
          </div>
        </div>
      </div>
    </section>
  );
}
