"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { Bookmark, Check, Copy, ExternalLink, FileDown, Loader2, Maximize2, Trash2, Wand2 } from "lucide-react";
import { type FigureItem } from "@/lib/types";
import {
  FIGURE_ROLE_I18N,
  formatVenue,
  useLocale,
} from "@/lib/i18n";
import { exportAiReconstructedVisio } from "@/lib/visio-export";
import {
  exportAiReconstructedPptx,
  loadSavedVlmConfig,
} from "@/lib/pptx-ai-export";

interface FigureCardProps {
  item: FigureItem;
  saved: boolean;
  onToggleSave: (figureId: string) => void;
  onOpenDetail: (item: FigureItem) => void;
  onNotify: (msg: string) => void;
  reviewMode?: boolean;
  approved?: boolean;
  onApprove?: (figureId: string) => void;
  onReject?: (item: FigureItem) => void;
  revealIndex?: number;
}

export function FigureCard({
  item,
  saved,
  onToggleSave,
  onOpenDetail,
  onNotify,
  reviewMode = false,
  approved = false,
  onApprove,
  onReject,
  revealIndex = 0,
}: FigureCardProps) {
  const { locale } = useLocale();
  const isEn = locale === "en";
  const [exportingKind, setExportingKind] = useState<"visio" | "ppt" | null>(null);
  const [revealed, setRevealed] = useState(false);
  const [hovered3d, setHovered3d] = useState(false);
  const cardRef = useRef<HTMLElement | null>(null);
  const revealDelayClearedRef = useRef(false);

  useEffect(() => {
    const el = cardRef.current;
    if (!el) return;
    if (
      typeof window !== "undefined" &&
      window.matchMedia?.("(prefers-reduced-motion: reduce)").matches
    ) {
      setRevealed(true);
      return;
    }
    const rect = el.getBoundingClientRect();
    if (rect.top < window.innerHeight + 60) {
      // Stagger first-paint cards slightly for a crisp dynamic cascade
      const timer = setTimeout(
        () => setRevealed(true),
        Math.min(360, (revealIndex % 9) * 38)
      );
      return () => clearTimeout(timer);
    }
    const obs = new IntersectionObserver(
      (entries) => {
        if (entries.some((e) => e.isIntersecting)) {
          setRevealed(true);
          obs.disconnect();
        }
      },
      { rootMargin: "0px 0px -30px 0px", threshold: 0.04 }
    );
    obs.observe(el);
    return () => obs.disconnect();
  }, [revealIndex]);

  const handlePointerMove3d = (e: React.MouseEvent<HTMLElement>) => {
    const el = cardRef.current;
    if (!el) return;
    const rect = el.getBoundingClientRect();
    const px = (e.clientX - rect.left) / Math.max(1, rect.width);
    const py = (e.clientY - rect.top) / Math.max(1, rect.height);
    const ry = (px - 0.5) * 9.5;
    const rx = (0.5 - py) * 7.5;
    if (!revealDelayClearedRef.current) {
      el.style.transitionDelay = "0ms";
      revealDelayClearedRef.current = true;
    }
    el.classList.add("is-tilting");
    el.style.setProperty("--rx", `${rx.toFixed(2)}deg`);
    el.style.setProperty("--ry", `${ry.toFixed(2)}deg`);
    el.style.setProperty("--ty", "-5px");
    el.style.setProperty("--tz", "16px");
    el.style.setProperty("--sc", "1.015");
    el.style.setProperty("--gx", `${(px * 100).toFixed(1)}%`);
    el.style.setProperty("--gy", `${(py * 100).toFixed(1)}%`);
    el.style.setProperty("--glare", "1");
    if (!hovered3d) setHovered3d(true);
  };

  const handlePointerLeave3d = () => {
    const el = cardRef.current;
    if (!el) return;
    el.classList.remove("is-tilting");
    el.style.setProperty("--rx", "0deg");
    el.style.setProperty("--ry", "0deg");
    el.style.setProperty("--ty", "0px");
    el.style.setProperty("--tz", "0px");
    el.style.setProperty("--sc", "1");
    el.style.setProperty("--glare", "0");
    setHovered3d(false);
  };

  const roleI18n = FIGURE_ROLE_I18N[item.figure_type];

  const handleCopyAllHex = async (e: React.MouseEvent) => {
    e.stopPropagation();
    const hexString = item.color_palette.map((c) => c.hex).join(", ");
    await navigator.clipboard.writeText(hexString);
    onNotify(
      isEn ? `Copied 5-color palette: ${hexString}` : `已复制 5 色卡：${hexString}`
    );
  };

  const handleQuickExport = async (
    e: React.MouseEvent,
    kind: "visio" | "ppt"
  ) => {
    e.stopPropagation();
    if (exportingKind) return;
    const cfg = loadSavedVlmConfig();
    if (!cfg.apiKey.trim()) {
      onOpenDetail(item);
      onNotify(
        isEn
          ? "Enter your Multimodal API Key in 'AI Key' on the right to unlock 1:1 Visio & PPT export"
          : "请先在右侧「AI 配置」填入一次多模态 API Key，即可直接 1:1 复刻 Visio / PPT"
      );
      return;
    }
    setExportingKind(kind);
    try {
      const res =
        kind === "visio"
          ? await exportAiReconstructedVisio(item, cfg)
          : await exportAiReconstructedPptx(item, cfg);
      const skillName =
        res.skill === "Visiomaster"
          ? "Visiomaster"
          : res.skill === "scientific-illustrator"
            ? "Scientific Illustrator"
            : kind === "visio"
              ? "Visio"
              : "PPT";
      onNotify(
        isEn
          ? `${skillName} 1:1 exported (${res.elementCount} elements): ${res.fileName}`
          : `${skillName} 已 1:1 复刻导出（${res.elementCount} 个元素）：${res.fileName}`
      );
    } catch (err) {
      const msg = err instanceof Error ? err.message : String(err);
      onOpenDetail(item);
      onNotify(isEn ? `Export failed: ${msg}` : `复刻导出失败：${msg}`);
    } finally {
      setExportingKind(null);
    }
  };

  const handleCopySingleHex = async (e: React.MouseEvent, hex: string) => {
    e.stopPropagation();
    await navigator.clipboard.writeText(hex);
    onNotify(isEn ? `Copied ${hex}` : `已复制 ${hex}`);
  };

  return (
    <div className="card-3d-stage w-full">
      <article
        ref={cardRef}
        onClick={() => onOpenDetail(item)}
        onMouseMove={handlePointerMove3d}
        onMouseLeave={handlePointerLeave3d}
        style={{
          transitionDelay: revealed && !revealDelayClearedRef.current
            ? `${(revealIndex % 4) * 48}ms`
            : "0ms",
          boxShadow: hovered3d
            ? "0 28px 54px -18px rgba(15, 23, 42, 0.26), 0 8px 18px -8px rgba(15, 23, 42, 0.12), inset 0 1px 0 rgba(255, 255, 255, 1)"
            : undefined,
        }}
        className={`card-3d-reveal ${
          revealed ? "is-visible" : ""
        } group relative cursor-pointer rounded-2xl overflow-hidden flex flex-col`}
      >
        {/* Dynamic Specular 3D Glass Glare Following Cursor */}
        <div
          aria-hidden="true"
          className="card-3d-glare pointer-events-none absolute inset-0 z-20 rounded-2xl"
        />
        {/* Clean Figure Preview Canvas */}
      <div
        className="relative w-full bg-canvas-dots p-1.5 overflow-hidden"
        style={{ aspectRatio: `${item.width} / ${item.height}` }}
      >
        <img
          src={item.thumb_url}
          alt={item.paper_title}
          loading="lazy"
          className="w-full h-full object-contain rounded-[10px] group-hover:scale-[1.018] transition-transform duration-300"
        />

        {/* Human Review Mode Persistent Action Overlay */}
        {reviewMode ? (
          <div className="absolute inset-x-2 top-2 flex items-center justify-between gap-2 z-10">
            <button
              type="button"
              onClick={(e) => {
                e.stopPropagation();
                onApprove?.(item.id);
              }}
              className={`inline-flex items-center gap-1 px-2.5 py-1.5 rounded-xl text-xs font-bold shadow-md transition-all whitespace-nowrap ${
                approved
                  ? "bg-emerald-600 text-white"
                  : "bg-white/95 hover:bg-emerald-50 text-emerald-700 border border-emerald-300"
              }`}
            >
              <Check className="w-3.5 h-3.5" />
              <span>{approved ? (isEn ? "Kept" : "已保留") : isEn ? "Keep" : "保留"}</span>
            </button>

            <button
              type="button"
              onClick={(e) => {
                e.stopPropagation();
                onReject?.(item);
              }}
              className="inline-flex items-center gap-1 px-3 py-1.5 rounded-xl text-xs font-bold bg-rose-600 hover:bg-rose-700 text-white shadow-md transition-all whitespace-nowrap"
              title={isEn ? "Permanently remove this figure from gallery" : "从画廊永久剔除该图"}
            >
              <Trash2 className="w-3.5 h-3.5" />
              <span>{isEn ? "Remove" : "剔除"}</span>
            </button>
          </div>
        ) : (
        /* Hover Action Overlay */
        <div className="absolute inset-x-2 top-2 z-30 flex items-center justify-between gap-1.5 opacity-0 group-hover:opacity-100 transition-opacity duration-150">
          <div className="flex items-center gap-1.5">
            <button
              type="button"
              onClick={handleCopyAllHex}
              className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg text-xs font-semibold bg-[#2e3034]/90 hover:bg-[#222427] text-white backdrop-blur-sm shadow-md"
            >
              <Copy className="w-3.5 h-3.5" />
              {isEn ? "Palette" : "复制色卡"}
            </button>

            <button
              type="button"
              onClick={(e) => handleQuickExport(e, "visio")}
              disabled={exportingKind !== null}
              title={
                isEn
                  ? "1:1 Editable Microsoft Visio (.vsdx)"
                  : "1:1 复刻可编辑 Visio (.vsdx)"
              }
              className="inline-flex items-center gap-1 px-2 py-1.5 rounded-lg text-xs font-semibold bg-[#435163]/95 hover:bg-[#344050] text-white backdrop-blur-sm shadow-md disabled:opacity-60"
            >
              {exportingKind === "visio" ? (
                <Loader2 className="w-3.5 h-3.5 animate-spin" />
              ) : (
                <FileDown className="w-3.5 h-3.5" />
              )}
              <span>Visio</span>
            </button>

            <button
              type="button"
              onClick={(e) => handleQuickExport(e, "ppt")}
              disabled={exportingKind !== null}
              title={
                isEn
                  ? "1:1 Editable PowerPoint (.pptx)"
                  : "1:1 复刻可编辑 PPT (.pptx)"
              }
              className="inline-flex items-center gap-1 px-2 py-1.5 rounded-lg text-xs font-semibold bg-[#4a4d54]/95 hover:bg-[#35383e] text-white backdrop-blur-sm shadow-md disabled:opacity-60"
            >
              {exportingKind === "ppt" ? (
                <Loader2 className="w-3.5 h-3.5 animate-spin" />
              ) : (
                <FileDown className="w-3.5 h-3.5" />
              )}
              <span>PPT</span>
            </button>
          </div>

          <div className="flex items-center gap-1.5">
            <button
              type="button"
              aria-label={isEn ? "Save to Moodboard" : "收藏到灵感板"}
              onClick={(e) => {
                e.stopPropagation();
                onToggleSave(item.id);
                onNotify(
                  saved
                    ? isEn
                      ? "Removed from Moodboard"
                      : "已移出灵感板"
                    : isEn
                      ? "Saved to Moodboard"
                      : "已收藏至灵感板"
                );
              }}
              className={`p-2 rounded-lg backdrop-blur-sm shadow-md transition-colors ${
                saved
                  ? "bg-[#4a4439] text-[#faf8f4]"
                  : "bg-white/95 hover:bg-white text-slate-700"
              }`}
            >
              <Bookmark className={`w-3.5 h-3.5 ${saved ? "fill-current" : ""}`} />
            </button>
            <span className="p-2 rounded-lg bg-slate-900/85 text-white shadow-md">
              <Maximize2 className="w-3.5 h-3.5" />
            </span>
          </div>
        </div>
        )}
      </div>

      {/* Interactive Proportional 5-Color Palette Strip */}
      <div
        className="h-1.5 w-full flex"
        title={isEn ? "Click any swatch to copy HEX" : "点击任意色块复制 HEX 色号"}
      >
        {item.color_palette.map((swatch, idx) => (
          <button
            key={`${item.id}-sw-${idx}`}
            type="button"
            onClick={(e) => handleCopySingleHex(e, swatch.hex)}
            style={{
              backgroundColor: swatch.hex,
              width: `${Math.max(10, Math.round(swatch.ratio * 100))}%`,
            }}
            title={swatch.hex}
            className="h-full hover:brightness-110 transition-all focus:outline-none"
          />
        ))}
      </div>

      {/* Compact Gallery Card Footer (Fixed 2-Row Height) */}
      <div className="px-3 py-2 space-y-1">
        <div className="flex items-center justify-between gap-1.5 min-w-0">
          <div className="flex items-center gap-1.5 min-w-0 overflow-hidden">
            <span className="shrink-0 px-1.5 py-0.5 rounded text-[10px] font-bold leading-none bg-[#35383e] text-[#f8f7f4] whitespace-nowrap">
              {formatVenue(item.venue, locale)} {item.venue_year}
            </span>
            <span className="text-[11px] text-slate-500 font-medium truncate">
              {isEn ? roleI18n.en : roleI18n.zh}
            </span>
          </div>

          <div className="flex items-center gap-1 shrink-0">
            <Link
              href={`/studio?mode=generate&ref=${encodeURIComponent(item.id)}`}
              onClick={(e) => e.stopPropagation()}
              className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded text-[10px] font-semibold leading-none bg-slate-100 text-slate-700 hover:bg-[#2c3442] hover:text-white border border-slate-200/80 transition-colors whitespace-nowrap"
              title={
                isEn
                  ? "Generate my own paper figure using this style & palette"
                  : "以此图配色与构图为母版，去 AI 工坊生成我的论文图"
              }
            >
              <Wand2 className="w-2.5 h-2.5" />
              <span>{isEn ? "Use Style" : "同款生图"}</span>
            </Link>

            <a
              href={item.paper_url}
              target="_blank"
              rel="noreferrer"
              onClick={(e) => e.stopPropagation()}
              aria-label={isEn ? "Open original paper" : "打开论文原文"}
              className="inline-flex items-center justify-center p-1 rounded text-slate-400 hover:text-slate-800 hover:bg-slate-100 transition-colors"
              title={isEn ? "Open original paper" : "打开论文原文"}
            >
              <ExternalLink className="w-3 h-3" />
            </a>
          </div>
        </div>

        <h3
          className="text-xs text-slate-800 leading-snug truncate font-semibold group-hover:text-indigo-950 transition-colors"
          title={item.paper_title}
        >
          {item.paper_title}
        </h3>
      </div>
      </article>
    </div>
  );
}
