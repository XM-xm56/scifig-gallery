"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import {
  ArrowUpRight,
  Check,
  ChevronLeft,
  ChevronRight,
  Frame,
  Layers,
  Pause,
  Play,
  Shuffle,
  Sparkles,
} from "lucide-react";
import { FIGURE_TYPE_META, TOPOLOGY_META, type FigureItem } from "@/lib/types";
import { FIGURE_ROLE_I18N, TOPOLOGY_I18N, formatVenue, useLocale } from "@/lib/i18n";

interface FeaturedMarqueeProps {
  allFigures: FigureItem[];
  onSelectFigure: (item: FigureItem) => void;
}

const SAMPLE_COUNT = 20;
const RAIL_COUNT = 6;
const AUTO_ADVANCE_MS = 6500;
type ShowcaseMode = "exhibition" | "wall";

function pickRandomBatch(pool: FigureItem[], count: number): FigureItem[] {
  const eligible = pool.filter((f) => {
    const ratio = f.width / Math.max(1, f.height);
    return ratio >= 0.95 && ratio <= 3.2;
  });
  const source = eligible.length >= count ? eligible : pool;
  if (source.length <= count) return [...source];

  const arr = [...source];
  const n = arr.length;
  const take = Math.min(count, n);
  for (let i = 0; i < take; i++) {
    const j = i + Math.floor(Math.random() * (n - i));
    const tmp = arr[i];
    arr[i] = arr[j];
    arr[j] = tmp;
  }
  return arr.slice(0, take);
}

function cleanSnippet(item: FigureItem): string {
  const tip = (item.design_takeaways || [])
    .map((t) =>
      t
        .replace(/^原图设计拆解[:：]\s*/i, "")
        .replace(/^[^：:]{2,56}(?:顶刊严选|精选)[^：:]*[:：]\s*/i, "")
        .replace(/\s*Approximate pixel samples recorded in the source notes[\s\S]*$/i, "")
        .trim()
    )
    .find(Boolean);
  return tip || item.summary_zh || item.summary_en || "";
}

export function FeaturedMarquee({
  allFigures,
  onSelectFigure,
}: FeaturedMarqueeProps) {
  const { locale } = useLocale();
  const isEn = locale === "en";

  const [batch, setBatch] = useState<FigureItem[]>(() =>
    allFigures.slice(0, SAMPLE_COUNT)
  );
  const [batchSeed, setBatchSeed] = useState(0);
  const [mode, setMode] = useState<ShowcaseMode>("wall");
  const [activeIndex, setActiveIndex] = useState(0);
  const [manualPaused, setManualPaused] = useState(false);
  const [hovered, setHovered] = useState(false);
  const [isShuffling, setIsShuffling] = useState(false);
  const [copiedHex, setCopiedHex] = useState<string | null>(null);

  const initializedFullPoolRef = useRef(false);
  const frameRef = useRef<HTMLDivElement | null>(null);

  const reshuffle = useCallback(() => {
    if (allFigures.length === 0) return;
    setIsShuffling(true);
    setBatch(pickRandomBatch(allFigures, SAMPLE_COUNT));
    setBatchSeed((s) => s + 1);
    setActiveIndex(0);
    setTimeout(() => setIsShuffling(false), 320);
  }, [allFigures]);

  useEffect(() => {
    if (allFigures.length === 0) return;
    if (!initializedFullPoolRef.current) {
      setBatch(pickRandomBatch(allFigures, SAMPLE_COUNT));
      if (allFigures.length > 100) {
        initializedFullPoolRef.current = true;
      }
    }
  }, [allFigures]);

  // Gentle auto-advance in Exhibition mode (pauses on hover or manual pause)
  useEffect(() => {
    if (mode !== "exhibition" || manualPaused || hovered || batch.length <= 1) {
      return;
    }
    const reducedMotion =
      typeof window !== "undefined" &&
      window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
    if (reducedMotion) return;

    const timer = setInterval(() => {
      setActiveIndex((prev) => (prev + 1) % Math.min(RAIL_COUNT, batch.length));
    }, AUTO_ADVANCE_MS);
    return () => clearInterval(timer);
  }, [mode, manualPaused, hovered, batch.length, batchSeed]);

  const handleFrameMouseMove = (e: React.MouseEvent<HTMLDivElement>) => {
    const el = frameRef.current;
    if (!el) return;
    const rect = el.getBoundingClientRect();
    const px = (e.clientX - rect.left) / Math.max(1, rect.width);
    const py = (e.clientY - rect.top) / Math.max(1, rect.height);
    const ry = (px - 0.5) * 7.2;
    const rx = (0.5 - py) * 5.2;
    el.style.setProperty("--frx", `${rx.toFixed(2)}deg`);
    el.style.setProperty("--fry", `${ry.toFixed(2)}deg`);
    el.style.setProperty("--fgx", `${(px * 100).toFixed(1)}%`);
    el.style.setProperty("--fgy", `${(py * 100).toFixed(1)}%`);
    el.style.setProperty("--fglare", "1");
  };

  const handleFrameMouseLeave = () => {
    const el = frameRef.current;
    if (!el) return;
    el.style.setProperty("--frx", "0deg");
    el.style.setProperty("--fry", "0deg");
    el.style.setProperty("--fglare", "0");
  };

  const handleCopyHex = async (hex: string) => {
    try {
      await navigator.clipboard.writeText(hex);
      setCopiedHex(hex);
      setTimeout(() => setCopiedHex((cur) => (cur === hex ? null : cur)), 1400);
    } catch {
      // ignore
    }
  };

  if (batch.length === 0) return null;

  const railItems = batch.slice(0, Math.min(RAIL_COUNT, batch.length));
  const safeIdx = activeIndex % railItems.length;
  const activeItem = railItems[safeIdx] || batch[0];
  const roleI18n = FIGURE_ROLE_I18N[activeItem.figure_type];
  const typeMeta = FIGURE_TYPE_META[activeItem.figure_type];
  const topoMeta = TOPOLOGY_META[activeItem.layout_topology];
  const topoI18n = TOPOLOGY_I18N[activeItem.layout_topology];
  const editorialNote = cleanSnippet(activeItem);
  const isPaused = manualPaused || hovered;

  const stepActive = (delta: number) => {
    setActiveIndex((prev) => (prev + delta + railItems.length) % railItems.length);
  };

  // Dual unobstructed ribbons for 3D Spatial Wall mode
  const half = Math.ceil(batch.length / 2);
  const topTrack = batch.slice(0, half);
  const bottomTrack = batch.slice(half);
  const topDoubled = [...topTrack, ...topTrack];
  const bottomDoubled = [
    ...(bottomTrack.length > 0 ? bottomTrack : topTrack),
    ...(bottomTrack.length > 0 ? bottomTrack : topTrack),
  ];

  return (
    <section
      aria-label={isEn ? "Curated 3D Inspiration Showcase" : "灵感策展展台"}
      onMouseEnter={() => setHovered(true)}
      onMouseLeave={() => setHovered(false)}
      className="relative overflow-hidden spatial-glass-card rounded-3xl p-3.5 sm:p-4 text-[#262729] space-y-3 animate-spatial-in"
      style={{ animationDelay: "75ms" }}
    >
      {/* Top Minimalist Header Controls */}
      <div className="flex flex-wrap items-center justify-between gap-2 px-1">
        <div className="flex items-center gap-2.5 min-w-0">
          <span className="inline-flex items-center gap-1.5 text-xs font-bold tracking-wide text-[#262729]">
            <Sparkles className="w-3.5 h-3.5 text-stone-500" />
            <span>{isEn ? "3D Inspiration Stream" : "随机灵感流"}</span>
          </span>
        </div>

        <div className="flex items-center gap-1.5 shrink-0">
          {/* Clean Mode Toggle: 3D Flowing Wall (Default) vs 3D Exhibition Plinth */}
          <div className="inline-flex items-center p-0.5 rounded-xl bg-[#e5e3dd]/85 border border-white/85 shadow-[inset_0_1px_3px_rgba(34,32,28,0.08)] text-[11px] font-semibold">
            <button
              type="button"
              onClick={() => setMode("wall")}
              className={`inline-flex items-center gap-1 px-2.5 py-1 rounded-lg transition-all whitespace-nowrap ${
                mode === "wall"
                  ? "spatial-pill-active"
                  : "text-stone-600 hover:text-stone-900"
              }`}
            >
              <Layers className="w-3 h-3" />
              <span>{isEn ? "3D Stream" : "3D 流动墙"}</span>
            </button>
            <button
              type="button"
              onClick={() => setMode("exhibition")}
              className={`inline-flex items-center gap-1 px-2.5 py-1 rounded-lg transition-all whitespace-nowrap ${
                mode === "exhibition"
                  ? "spatial-pill-active"
                  : "text-stone-600 hover:text-stone-900"
              }`}
            >
              <Frame className="w-3 h-3" />
              <span>{isEn ? "3D Plinth" : "策展展台"}</span>
            </button>
          </div>

          <button
            type="button"
            onClick={reshuffle}
            className="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-xl text-xs font-semibold border spatial-pill-idle transition-all whitespace-nowrap"
            title={
              isEn
                ? "Sample a fresh curated batch from all figures"
                : "从全库随机抽取新一批灵感展品"
            }
          >
            <Shuffle
              className={`w-3 h-3 text-stone-600 transition-transform duration-300 ${
                isShuffling ? "rotate-180" : ""
              }`}
            />
            <span>{isEn ? "Shuffle" : "换一批"}</span>
          </button>

          <button
            type="button"
            onClick={() => setManualPaused((p) => !p)}
            className="inline-flex items-center justify-center w-7 h-7 rounded-xl border spatial-pill-idle transition-all"
            title={
              manualPaused
                ? isEn
                  ? "Resume auto-play"
                  : "继续轮播"
                : isEn
                  ? "Pause auto-play"
                  : "暂停轮播"
            }
            aria-label={
              manualPaused
                ? isEn
                  ? "Resume auto-play"
                  : "继续轮播"
                : isEn
                  ? "Pause auto-play"
                  : "暂停轮播"
            }
          >
            {manualPaused ? (
              <Play className="w-3.5 h-3.5 fill-current" />
            ) : (
              <Pause className="w-3.5 h-3.5" />
            )}
          </button>
        </div>
      </div>

      {/* Mode 1: Museum-Grade Editorial 3D Plinth Exhibition (Zero Overlap, Full Detail) */}
      {mode === "exhibition" ? (
        <div
          className={`space-y-3 transition-opacity duration-300 ${
            isShuffling ? "opacity-55" : "opacity-100"
          }`}
        >
          <div className="relative rounded-2xl spatial-recessed-stage p-4 sm:p-5 overflow-hidden">
            {/* Subtle Architectural Studio Lighting & Perspective Floor */}
            <div
              aria-hidden="true"
              className="pointer-events-none absolute -top-24 left-[28%] h-56 w-[440px] rounded-full bg-[#fffefb]/85 blur-3xl"
            />
            <div
              aria-hidden="true"
              className="pointer-events-none absolute inset-x-0 -bottom-6 h-32 bg-perspective-floor opacity-65"
            />

            <div className="relative grid grid-cols-1 lg:grid-cols-12 gap-5 items-center">
              {/* Left 7 cols: Tactile 3D Floating Framed Artwork */}
              <div
                className="lg:col-span-7 flex flex-col items-center justify-center"
                style={{ perspective: "1200px" }}
              >
                <div
                  key={`${activeItem.id}-${batchSeed}`}
                  ref={frameRef}
                  onMouseMove={handleFrameMouseMove}
                  onMouseLeave={handleFrameMouseLeave}
                  onClick={() => onSelectFigure(activeItem)}
                  role="button"
                  tabIndex={0}
                  onKeyDown={(e) => {
                    if (e.key === "Enter" || e.key === " ") {
                      e.preventDefault();
                      onSelectFigure(activeItem);
                    }
                  }}
                  style={{
                    transform:
                      "rotateX(var(--frx, 0deg)) rotateY(var(--fry, 0deg)) translateZ(0)",
                    transition: "transform 0.14s cubic-bezier(0.22, 1, 0.36, 1)",
                  }}
                  className="group/plinth relative w-full cursor-pointer rounded-2xl bg-[#fdfcfa] p-3 sm:p-3.5 border border-white shadow-[0_26px_52px_-20px_rgba(34,32,28,0.28),0_6px_16px_-6px_rgba(34,32,28,0.1),inset_0_1px_0_rgba(255,255,255,1)] animate-modal-3d overflow-hidden"
                >
                  {/* Specular Glass Glare Following Cursor */}
                  <div
                    aria-hidden="true"
                    className="pointer-events-none absolute inset-0 z-20 rounded-2xl transition-opacity duration-200"
                    style={{
                      opacity: "var(--fglare, 0)",
                      background:
                        "radial-gradient(460px circle at var(--fgx, 50%) var(--fgy, 50%), rgba(255,255,255,0.45), rgba(255,255,255,0.08) 38%, transparent 72%)",
                    }}
                  />

                  <div className="relative h-[220px] sm:h-[268px] w-full rounded-xl bg-white flex items-center justify-center overflow-hidden p-2">
                    <img
                      src={activeItem.hd_url || activeItem.thumb_url}
                      alt={activeItem.paper_title}
                      loading="eager"
                      decoding="async"
                      className="max-h-full max-w-full object-contain rounded transition-transform duration-300 group-hover/plinth:scale-[1.018]"
                    />
                  </div>
                </div>

                {/* Soft Contact Shadow Beneath 3D Frame */}
                <div
                  aria-hidden="true"
                  className="pointer-events-none mt-2 h-2.5 w-[76%] rounded-full bg-stone-900/15 blur-md"
                />
              </div>

              {/* Right 5 cols: Crisp Editorial Monograph Card (Zero Overlap with Image) */}
              <div
                key={`meta-${activeItem.id}-${batchSeed}`}
                className="lg:col-span-5 flex flex-col justify-between gap-4 bg-[#fbfaf7]/90 backdrop-blur-md rounded-2xl border border-white/95 p-4 sm:p-5 shadow-[0_14px_30px_-18px_rgba(34,32,28,0.16),inset_0_1px_0_rgba(255,255,255,1)] animate-spatial-in"
              >
                <div className="space-y-3">
                  {/* Metadata Pills */}
                  <div className="flex flex-wrap items-center gap-1.5">
                    <span className="px-2.5 py-0.5 rounded-md text-[11px] font-bold bg-[#35383e] text-[#f8f7f4]">
                      {formatVenue(activeItem.venue, locale)} {activeItem.venue_year}
                    </span>
                    <span
                      className={`px-2 py-0.5 rounded-md text-[11px] font-medium border ${typeMeta.badgeClass}`}
                    >
                      {isEn ? roleI18n.en : roleI18n.zh}
                    </span>
                    <span className="px-2 py-0.5 rounded-md text-[11px] font-medium bg-white/85 text-stone-600 border border-stone-200/80">
                      {topoMeta.symbol} {isEn ? topoI18n.en : topoI18n.zh}
                    </span>
                  </div>

                  {/* Paper Title */}
                  <h2
                    onClick={() => onSelectFigure(activeItem)}
                    className="cursor-pointer text-sm sm:text-base font-bold text-[#222427] leading-snug line-clamp-2 hover:text-stone-600 transition-colors"
                    title={activeItem.paper_title}
                  >
                    {activeItem.paper_title}
                  </h2>

                  {/* Concise Visual Takeaway */}
                  {editorialNote && (
                    <p className="text-xs text-stone-500 leading-relaxed line-clamp-2">
                      {editorialNote}
                    </p>
                  )}

                  {/* Interactive 5-Color Swatches (Click to Copy HEX) */}
                  <div className="space-y-1.5 pt-1">
                    <div className="flex items-center justify-between text-[10px] text-stone-400">
                      <span>{isEn ? "5-Color Palette (Click to copy)" : "五色科研色卡（点击复制色号）"}</span>
                      {copiedHex && (
                        <span className="inline-flex items-center gap-0.5 text-stone-700 font-semibold">
                          <Check className="w-3 h-3" />
                          {copiedHex}
                        </span>
                      )}
                    </div>
                    <div className="grid grid-cols-5 gap-1.5">
                      {activeItem.color_palette.map((sw, idx) => (
                        <button
                          key={`${activeItem.id}-esw-${idx}`}
                          type="button"
                          onClick={() => void handleCopyHex(sw.hex)}
                          title={`${sw.hex} (${Math.round(sw.ratio * 100)}%)`}
                          className="group/sw rounded-lg border border-white/95 bg-white p-1 shadow-2xs hover:-translate-y-0.5 transition-all text-left"
                        >
                          <div
                            className="h-5 w-full rounded-md"
                            style={{ backgroundColor: sw.hex }}
                          />
                          <div className="mt-1 font-mono text-[9px] text-stone-500 truncate text-center">
                            {sw.hex}
                          </div>
                        </button>
                      ))}
                    </div>
                  </div>
                </div>

                {/* Action Footer */}
                <div className="flex items-center justify-between gap-2 pt-2 border-t border-stone-200/70">
                  <button
                    type="button"
                    onClick={() => onSelectFigure(activeItem)}
                    className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl spatial-pill-active text-xs font-semibold transition-all hover:opacity-95"
                  >
                    <span>{isEn ? "Inspect & 1:1 Reconstruct" : "查看拆解 / 1:1 复刻"}</span>
                    <ArrowUpRight className="w-3.5 h-3.5" />
                  </button>

                  <div className="inline-flex items-center gap-1.5">
                    <button
                      type="button"
                      onClick={() => stepActive(-1)}
                      aria-label={isEn ? "Previous artwork" : "上一帧展品"}
                      className="w-8 h-8 rounded-xl border spatial-pill-idle inline-flex items-center justify-center transition-all"
                    >
                      <ChevronLeft className="w-4 h-4" />
                    </button>
                    <button
                      type="button"
                      onClick={() => stepActive(1)}
                      aria-label={isEn ? "Next artwork" : "下一帧展品"}
                      className="w-8 h-8 rounded-xl border spatial-pill-idle inline-flex items-center justify-center transition-all"
                    >
                      <ChevronRight className="w-4 h-4" />
                    </button>
                  </div>
                </div>
              </div>
            </div>
          </div>

          {/* Bottom Tactile 6-Frame Selector Dock (100% Unobstructed Miniatures) */}
          <div className="grid grid-cols-3 sm:grid-cols-6 gap-2.5 px-0.5">
            {railItems.map((item, idx) => {
              const active = idx === safeIdx;
              return (
                <button
                  key={`${item.id}-rail-${batchSeed}-${idx}`}
                  type="button"
                  onClick={() => setActiveIndex(idx)}
                  onDoubleClick={() => onSelectFigure(item)}
                  className={`group/rail relative rounded-xl overflow-hidden text-left transition-all duration-250 border ${
                    active
                      ? "bg-white border-[#35383e]/60 -translate-y-1 shadow-[0_14px_24px_-12px_rgba(34,32,28,0.28)]"
                      : "bg-white/75 border-white/90 hover:bg-white hover:-translate-y-0.5 shadow-[0_4px_12px_-6px_rgba(34,32,28,0.12)] opacity-80 hover:opacity-100"
                  }`}
                >
                  <div className="h-[58px] sm:h-[66px] w-full bg-[#faf9f6] p-1.5 flex items-center justify-center overflow-hidden">
                    <img
                      src={item.thumb_url}
                      alt={item.paper_title}
                      loading="eager"
                      decoding="async"
                      className="max-h-full max-w-full object-contain rounded-sm transition-transform duration-300 group-hover/rail:scale-[1.04]"
                    />
                  </div>
                  <div className="px-2 py-1 flex items-center justify-between gap-1 bg-white/90 border-t border-stone-100">
                    <span className="text-[10px] font-semibold text-stone-700 truncate">
                      {formatVenue(item.venue, locale)} {item.venue_year}
                    </span>
                    <span
                      className={`w-1.5 h-1.5 rounded-full shrink-0 transition-colors ${
                        active ? "bg-[#35383e]" : "bg-stone-300"
                      }`}
                    />
                  </div>
                </button>
              );
            })}
          </div>
        </div>
      ) : (
        /* Mode 2: Unobstructed Dual-Track Counter-Flowing 3D Perspective Wall */
        <div
          className="relative rounded-2xl spatial-recessed-stage overflow-hidden py-3.5 space-y-3.5"
          style={{ perspective: "1350px" }}
        >
          <div
            className="space-y-3.5"
            style={{
              transform: "rotateX(5deg)",
              transformStyle: "preserve-3d",
            }}
          >
            {[
              { items: topDoubled, reverse: false, keyPrefix: "w1" },
              { items: bottomDoubled, reverse: true, keyPrefix: "w2" },
            ].map((track) => (
              <div key={track.keyPrefix} className="overflow-hidden marquee-edge-mask py-1">
                <div
                  key={`${batchSeed}-${track.keyPrefix}`}
                  className={`${
                    track.reverse
                      ? "animate-scifig-marquee-reverse"
                      : "animate-scifig-marquee"
                  } gap-4 ${isPaused ? "marquee-paused" : ""}`}
                >
                  {track.items.map((item, idx) => (
                    <div
                      key={`${item.id}-${track.keyPrefix}-${idx}`}
                      onClick={() => onSelectFigure(item)}
                      role="button"
                      tabIndex={0}
                      onKeyDown={(e) => {
                        if (e.key === "Enter" || e.key === " ") {
                          e.preventDefault();
                          onSelectFigure(item);
                        }
                      }}
                      className="group/wcard relative w-[288px] sm:w-[318px] shrink-0 cursor-pointer rounded-2xl border border-white/95 bg-white text-[#262729] shadow-[0_14px_26px_-14px_rgba(34,32,28,0.22)] hover:-translate-y-1.5 hover:scale-[1.02] hover:shadow-[0_24px_40px_-14px_rgba(34,32,28,0.3)] transition-all duration-300 overflow-hidden flex flex-col"
                    >
                      <div className="h-[144px] sm:h-[158px] w-full bg-[#faf9f7] p-2.5 flex items-center justify-center overflow-hidden">
                        <img
                          src={item.thumb_url}
                          alt={item.paper_title}
                          loading="eager"
                          decoding="async"
                          className="max-h-full max-w-full object-contain rounded group-hover/wcard:scale-[1.03] transition-transform duration-300"
                        />
                      </div>
                      <div className="h-1.5 w-full flex">
                        {item.color_palette.map((sw, sIdx) => (
                          <span
                            key={`${item.id}-wsw-${track.keyPrefix}-${idx}-${sIdx}`}
                            style={{
                              backgroundColor: sw.hex,
                              width: `${Math.max(10, Math.round(sw.ratio * 100))}%`,
                            }}
                            className="h-full"
                          />
                        ))}
                      </div>
                      <div className="px-3 py-2 flex items-center justify-between gap-2 bg-white">
                        <span className="text-[11px] font-semibold text-stone-800 truncate">
                          {item.paper_title}
                        </span>
                        <span className="px-1.5 py-0.5 rounded text-[10px] font-bold bg-[#35383e] text-[#f8f7f4] shrink-0">
                          {formatVenue(item.venue, locale)}
                        </span>
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            ))}
          </div>
        </div>
      )}
    </section>
  );
}
