"use client";

import { useEffect, useState } from "react";
import { Bookmark, Copy, FolderPlus, Trash2 } from "lucide-react";
import type { FigureItem } from "@/lib/types";
import { useMoodboard } from "@/lib/moodboard-store";
import { formatBoardName, formatVenue, useLocale } from "@/lib/i18n";
import { BalancedMasonryGrid } from "./BalancedMasonryGrid";
import { FigureCard } from "./FigureCard";
import { FigureInspectorModal } from "./FigureInspectorModal";

export function MoodboardClient({
  allFigures: initialFigures,
  hydrateFromSeed = false,
}: {
  allFigures: FigureItem[];
  hydrateFromSeed?: boolean;
}) {
  const { locale } = useLocale();
  const isEn = locale === "en";
  const [allFigures, setAllFigures] = useState<FigureItem[]>(initialFigures);

  useEffect(() => {
    if (!hydrateFromSeed) return;
    let cancelled = false;
    fetch("/seed/catalog.json")
      .then((r) => (r.ok ? r.json() : null))
      .then((rows: FigureItem[] | null) => {
        if (!cancelled && Array.isArray(rows) && rows.length > 0) {
          setAllFigures(
            rows.map((it) => ({
              ...it,
              access_tier: "open_hd" as const,
              hd_url: it.hd_url || it.thumb_url,
            }))
          );
        }
      })
      .catch(() => {});
    return () => {
      cancelled = true;
    };
  }, [hydrateFromSeed]);

  const {
    collections,
    createBoard,
    deleteBoard,
    toggleFigureInBoard,
  } = useMoodboard();
  const [selectedBoardId, setSelectedBoardId] = useState<string>("board-mcm");
  const [newBoardName, setNewBoardName] = useState("");
  const [activeFigure, setActiveFigure] = useState<FigureItem | null>(null);
  const [toast, setToast] = useState<string | null>(null);

  const notify = (msg: string) => {
    setToast(msg);
    setTimeout(() => setToast((prev) => (prev === msg ? null : prev)), 2400);
  };

  const activeBoard =
    collections.find((c) => c.id === selectedBoardId) || collections[0];
  const boardFigures = allFigures.filter((f) =>
    activeBoard?.figureIds.includes(f.id)
  );

  const handleCreate = (e: React.FormEvent) => {
    e.preventDefault();
    const id = createBoard(newBoardName);
    if (id) {
      setSelectedBoardId(id);
      setNewBoardName("");
      notify(isEn ? "Created new moodboard!" : "已创建新灵感板！");
    }
  };

  const handleExportMarkdown = async () => {
    if (!activeBoard) return;
    const bName = formatBoardName(activeBoard.name, locale);
    const lines = [
      isEn ? `# SciFig Moodboard: ${bName}` : `# 科研绘图灵感板：${bName}`,
      "",
      ...boardFigures.map((f, idx) =>
        [
          `## ${idx + 1}. [${formatVenue(f.venue, locale)} ${f.venue_year}] ${f.paper_title} (${f.figure_label})`,
          isEn
            ? `- **Role & Topology**: ${f.figure_type} / ${f.layout_topology}`
            : `- **构图角色与拓扑**：${f.figure_type} / ${f.layout_topology}`,
          isEn
            ? `- **5-Color Palette**: ${f.color_palette.map((c) => `\`${c.hex}\``).join(" ")}`
            : `- **5色科研色卡**：${f.color_palette.map((c) => `\`${c.hex}\``).join(" ")}`,
          isEn
            ? `- **Paper URL**: ${f.paper_url}`
            : `- **原文链接**：${f.paper_url}`,
          "",
        ].join("\n")
      ),
    ];
    await navigator.clipboard.writeText(lines.join("\n"));
    notify(
      isEn
        ? "Copied Moodboard Markdown notes!"
        : "已复制当前灵感板完整 Markdown 笔记！"
    );
  };

  return (
    <div className="w-full max-w-[1920px] mx-auto px-3 sm:px-5 lg:px-6 py-5 sm:py-6 space-y-6">
      <section className="relative overflow-hidden spatial-dark-stage rounded-3xl p-6 sm:p-7 text-[#1f2530] flex flex-col md:flex-row md:items-center justify-between gap-4 animate-spatial-in">
        <div
          aria-hidden="true"
          className="pointer-events-none absolute inset-x-0 -bottom-6 h-24 bg-perspective-floor opacity-45"
        />

        <div className="relative">
          <h1 className="text-xl sm:text-2xl font-extrabold tracking-tight flex items-center gap-2.5 text-[#1e2430]">
            <Bookmark className="w-5 h-5 text-slate-600 shrink-0" />
            {isEn ? "My Project Moodboards" : "我的项目灵感收藏板"}
          </h1>
          <p className="text-xs sm:text-sm text-slate-500 mt-1">
            {isEn
              ? "Saved locally in your browser — organize layout & palette references by paper or contest."
              : "自动保存在当前浏览器中，可按不同论文或数模赛题分项目归档构图与配色参考。"}
          </p>
        </div>

        <form onSubmit={handleCreate} className="relative flex items-center gap-2 shrink-0">
          <input
            type="text"
            value={newBoardName}
            onChange={(e) => setNewBoardName(e.target.value)}
            placeholder={
              isEn ? "New board name (e.g. CVPR 2027)" : "新建灵感集名称（如：2027美赛）"
            }
            className="px-3.5 py-2 text-xs rounded-xl bg-white/85 border border-slate-200/90 text-slate-800 placeholder:text-slate-400 focus:outline-none focus:border-slate-400 shadow-[inset_0_1px_2px_rgba(15,23,42,0.05)] w-56 min-w-0"
          />
          <button
            type="submit"
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl spatial-pill-active text-xs font-semibold transition-all whitespace-nowrap shrink-0"
          >
            <FolderPlus className="w-4 h-4 shrink-0" />
            {isEn ? "New Board" : "新建分组"}
          </button>
        </form>
      </section>

      {/* Board Selector Tabs */}
      <div
        className="flex flex-wrap items-center justify-between gap-3 animate-spatial-in"
        style={{ animationDelay: "80ms" }}
      >
        <div className="flex flex-wrap items-center gap-2">
          {collections.map((col) => {
            const active = col.id === activeBoard?.id;
            return (
              <button
                key={col.id}
                type="button"
                onClick={() => setSelectedBoardId(col.id)}
                className={`px-3.5 py-2 rounded-xl text-xs font-semibold border transition-all ${
                  active ? "spatial-pill-active" : "spatial-pill-idle"
                }`}
              >
                {formatBoardName(col.name, locale)} ({col.figureIds.length})
              </button>
            );
          })}
        </div>

        {activeBoard && (
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={handleExportMarkdown}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl border border-white/85 bg-white/80 hover:bg-white backdrop-blur-md shadow-sm text-xs font-medium text-slate-700 transition-all"
            >
              <Copy className="w-3.5 h-3.5" />
              {isEn ? "Export Markdown" : "导出 Markdown 笔记"}
            </button>
            {collections.length > 1 && (
              <button
                type="button"
                onClick={() => deleteBoard(activeBoard.id)}
                className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-xl border border-rose-200/90 bg-rose-50/85 hover:bg-rose-100 backdrop-blur-md text-xs font-medium text-rose-700 transition-all"
              >
                <Trash2 className="w-3.5 h-3.5" />
                {isEn ? "Delete" : "删除分组"}
              </button>
            )}
          </div>
        )}
      </div>

      {/* Saved Cards */}
      {boardFigures.length === 0 ? (
        <div className="spatial-glass-card rounded-3xl p-14 text-center space-y-2 animate-spatial-in">
          <p className="text-sm font-semibold text-slate-700">
            {isEn
              ? "No figures saved in this moodboard yet"
              : "该灵感板暂未收藏图表"}
          </p>
          <p className="text-xs text-slate-500">
            {isEn
              ? "Click the bookmark icon on any card in the gallery to archive it here."
              : "在画廊首页点击卡片右上角的书签按钮，即可将心仪的图表归档到这里。"}
          </p>
        </div>
      ) : (
        <div key={activeBoard?.id || "board"}>
          <BalancedMasonryGrid
            items={boardFigures}
            renderItem={(item, idx) => (
              <FigureCard
                key={item.id}
                item={item}
                revealIndex={idx}
                saved={true}
                onToggleSave={(id) => toggleFigureInBoard(id, activeBoard.id)}
                onOpenDetail={(fig) => setActiveFigure(fig)}
                onNotify={notify}
              />
            )}
          />
        </div>
      )}

      <FigureInspectorModal
        item={activeFigure}
        onClose={() => setActiveFigure(null)}
        onNotify={notify}
      />

      {toast && (
        <div className="fixed bottom-6 right-6 z-50 px-4 py-2.5 rounded-xl bg-slate-900 text-white text-xs font-medium shadow-xl">
          {toast}
        </div>
      )}
    </div>
  );
}
