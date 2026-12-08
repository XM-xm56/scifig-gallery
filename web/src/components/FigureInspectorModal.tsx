"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import {
  Bookmark,
  Check,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Code2,
  Copy,
  Crop,
  Download,
  ExternalLink,
  FileDown,
  Grid,
  Lightbulb,
  Loader2,
  Quote,
  RotateCcw,
  Settings2,
  ShieldAlert,
  Sparkles,
  Trash2,
  Wand2,
  X,
  ZoomIn,
  ZoomOut,
} from "lucide-react";
import {
  FIGURE_TYPE_META,
  TOPOLOGY_META,
  type FigureItem,
} from "@/lib/types";
import {
  formatBibtex,
  formatPaletteSnippet,
  type PaletteCodeFormat,
} from "@/lib/palette-export";
import {
  DEFAULT_VLM_CONFIG,
  loadSavedVlmConfig,
  saveVlmConfig,
  type VlmClientConfig,
} from "@/lib/pptx-ai-export";
import type { ManualPatchBox } from "@/lib/skill-stream-client";
import { useReconstructTasks } from "@/lib/reconstruct-task-store";
import { PatchRegionSelector } from "./PatchRegionSelector";
import { useMoodboard } from "@/lib/moodboard-store";
import {
  FIGURE_ROLE_I18N,
  TOPOLOGY_I18N,
  VISUAL_STYLE_I18N,
  formatAward,
  formatBoardName,
  formatVenue,
  useLocale,
} from "@/lib/i18n";

interface FigureInspectorModalProps {
  item: FigureItem | null;
  onClose: () => void;
  onNotify: (msg: string) => void;
  onRejectFigure?: (item: FigureItem) => void;
}

export function FigureInspectorModal({
  item,
  onClose,
  onNotify,
  onRejectFigure,
}: FigureInspectorModalProps) {
  const { locale } = useLocale();
  const isEn = locale === "en";

  const [zoom, setZoom] = useState(100);
  const [dotGrid, setDotGrid] = useState(true);
  const [codeTab, setCodeTab] = useState<PaletteCodeFormat>("latex");
  const [showCodeSnippet, setShowCodeSnippet] = useState(false);
  const [showCaption, setShowCaption] = useState(false);
  const [copiedKey, setCopiedKey] = useState<string | null>(null);

  // 1:1 Editable Visio (.vsdx) & PowerPoint (.pptx) Background Reconstruction state
  const {
    startBackgroundJob,
    cancelJob,
    downloadJobFile,
    getJobsForFigure,
  } = useReconstructTasks();
  const [startingTarget, setStartingTarget] = useState<"visio" | "ppt" | null>(null);
  const [openDesktop, setOpenDesktop] = useState(true);
  const [enableVisualReview, setEnableVisualReview] = useState(true);
  const [dismissedPreviewJobId, setDismissedPreviewJobId] = useState<string | null>(null);
  const [cropMode, setCropMode] = useState(false);
  const [manualPatches, setManualPatches] = useState<ManualPatchBox[]>([]);
  const [showApiConfig, setShowApiConfig] = useState(false);
  const [serverHasKey, setServerHasKey] = useState(false);
  const [vlmConfig, setVlmConfig] = useState<VlmClientConfig>(DEFAULT_VLM_CONFIG);
  const [aiError, setAiError] = useState<string | null>(null);

  const { collections, toggleFigureInBoard } = useMoodboard();

  const figureJobs = item ? getJobsForFigure(item.id) : [];
  const runningVisioJob =
    figureJobs.find((j) => j.status === "running" && j.target === "visio") || null;
  const runningPptJob =
    figureJobs.find((j) => j.status === "running" && j.target === "ppt") || null;
  const activeRunningJob = runningVisioJob || runningPptJob || null;
  const latestFigureJob = activeRunningJob || figureJobs[0] || null;

  const visioLoading = startingTarget === "visio" || Boolean(runningVisioJob);
  const pptLoading = startingTarget === "ppt" || Boolean(runningPptJob);
  const liveStageMsg =
    activeRunningJob?.stageMsg ||
    (startingTarget
      ? isEn
        ? "Preparing and submitting background task..."
        : "正在提交服务端后台任务..."
      : null);
  const renderedPreviewPng =
    latestFigureJob && latestFigureJob.jobId !== dismissedPreviewJobId
      ? latestFigureJob.renderedPreviewPng
      : null;
  const similarityPct = latestFigureJob?.similarityPct ?? null;
  const effectiveAiError =
    aiError || (latestFigureJob?.status === "error" ? latestFigureJob.error : null);

  useEffect(() => {
    setVlmConfig(loadSavedVlmConfig());
    fetch("/api/pptx-reconstruct")
      .then((r) => (r.ok ? r.json() : null))
      .then((info) => {
        if (info?.serverConfigured) {
          setServerHasKey(true);
        }
      })
      .catch(() => {});
  }, []);

  useEffect(() => {
    setZoom(100);
    setAiError(null);
    setDismissedPreviewJobId(null);
    setCropMode(false);
    setManualPatches([]);
    setShowCodeSnippet(false);
    setShowCaption(false);
  }, [item?.id]);

  const handleSafeClose = useCallback(() => {
    if (activeRunningJob) {
      onNotify(
        isEn
          ? "Task continues in background (safe to reload or close tab). Track progress at bottom-right."
          : "复刻任务已转入后台继续制作（刷新或关闭页面也不会中断），可在右下角查看进度"
      );
    }
    onClose();
  }, [activeRunningJob, isEn, onClose, onNotify]);

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        handleSafeClose();
      }
    };
    if (item) {
      window.addEventListener("keydown", onKeyDown);
      document.body.style.overflow = "hidden";
    }
    return () => {
      window.removeEventListener("keydown", onKeyDown);
      document.body.style.overflow = "";
    };
  }, [item, handleSafeClose]);

  if (!item) return null;

  const displaySrc = item.hd_url || item.thumb_url;
  const typeMeta = FIGURE_TYPE_META[item.figure_type];
  const roleI18n = FIGURE_ROLE_I18N[item.figure_type];
  const awardLabel = formatAward(item.award_or_track, locale);
  const topoMeta = TOPOLOGY_META[item.layout_topology];
  const topoI18n = TOPOLOGY_I18N[item.layout_topology];
  const codeSnippet = formatPaletteSnippet(
    item.color_palette,
    codeTab,
    item.venue
  );

  const copyWithFeedback = async (key: string, content: string, toastMsg: string) => {
    await navigator.clipboard.writeText(content);
    setCopiedKey(key);
    onNotify(toastMsg);
    setTimeout(() => setCopiedKey(null), 1600);
  };

  const updateConfig = (patch: Partial<VlmClientConfig>) => {
    setVlmConfig((prev) => {
      const next = { ...prev, ...patch };
      saveVlmConfig(next);
      return next;
    });
  };

  const ensureApiKeyOrPrompt = (): boolean => {
    if (!serverHasKey && !vlmConfig.apiKey.trim()) {
      setShowApiConfig(true);
      setAiError(
        isEn
          ? "Please enter your Multimodal API Key below (stored locally in your browser)."
          : "请先在下方填入多模态模型 API Key（仅保存在本地浏览器，同图双格式导出免重复识别）。"
      );
      return false;
    }
    return true;
  };

  const handleCancelExport = async () => {
    if (!activeRunningJob) return;
    await cancelJob(activeRunningJob.jobId);
    onNotify(isEn ? "Export cancelled" : "已取消当前后台复刻任务");
  };

  const runModalSkillReconstruct = async (target: "visio" | "ppt") => {
    if (visioLoading || pptLoading) return;
    setAiError(null);
    setDismissedPreviewJobId(null);
    if (!ensureApiKeyOrPrompt()) return;
    setStartingTarget(target);

    try {
      await startBackgroundJob({
        mode: "streaming_api",
        target,
        title: `${item.venue}_${item.venue_year}_${item.id.slice(0, 8)}`,
        figureId: item.id,
        figureTitle: item.paper_title,
        figureVenue: `${formatVenue(item.venue, locale)} ${item.venue_year}`,
        thumbUrl: item.thumb_url,
        imageDataUrl: displaySrc,
        openDesktop,
        enableVisualReview,
        manualPatches,
        vlmConfig,
      });
      onNotify(
        isEn
          ? "Background reconstruction started — you can close this modal anytime."
          : "已启动后台 1:1 复刻，随时可关闭弹窗或页面，完成后将自动提示下载"
      );
    } catch (err) {
      const msg = err instanceof Error ? err.message : String(err);
      setAiError(msg);
      setShowApiConfig(true);
    } finally {
      setStartingTarget(null);
    }
  };

  const handleDownloadAiVisio = () => runModalSkillReconstruct("visio");
  const handleDownloadAiPptx = () => runModalSkillReconstruct("ppt");

  return (
    <div
      className="fixed inset-0 z-50 bg-slate-950/75 backdrop-blur-sm flex items-center justify-center p-2 sm:p-5"
      onClick={handleSafeClose}
    >
      <div
        onClick={(e) => e.stopPropagation()}
        className="animate-modal-3d bg-white w-full max-w-7xl h-[92vh] rounded-2xl shadow-[0_32px_90px_-20px_rgba(0,0,0,0.6)] border border-slate-200 overflow-hidden flex flex-col lg:flex-row"
      >
        {/* Left Pane: Interactive Figure Canvas */}
        <div className="flex-1 flex flex-col bg-slate-100 min-h-[38vh] lg:min-h-0 border-b lg:border-b-0 lg:border-r border-slate-200">
          {/* Canvas Toolbar */}
          <div className="h-12 px-4 bg-white border-b border-slate-200 flex items-center justify-between gap-2 shrink-0">
            <div className="flex items-center gap-2 text-xs">
              <span className="font-bold text-slate-900">
                {formatVenue(item.venue, locale)} {item.venue_year}
              </span>
              <span className="text-slate-300">|</span>
              <span className="font-mono text-slate-600">{item.figure_label}</span>
              <span className="hidden sm:inline text-slate-400">
                ({item.width} × {item.height})
              </span>
            </div>

            <div className="flex items-center gap-1.5">
              <button
                type="button"
                onClick={() => setCropMode((v) => !v)}
                className={`inline-flex items-center gap-1 px-2.5 py-1 rounded-lg text-xs font-semibold border transition-colors whitespace-nowrap ${
                  cropMode
                    ? "bg-sky-600 text-white border-sky-600 shadow-sm"
                    : manualPatches.length > 0
                      ? "bg-sky-50 text-sky-800 border-sky-300 hover:bg-sky-100"
                      : "bg-white text-slate-600 border-slate-200 hover:bg-slate-50"
                }`}
                title={
                  isEn
                    ? "Drag on the figure to lock result plots as crisp original screenshots"
                    : "在左侧图上拖拽框选结果图/热力图，复刻时直接高清截图嵌入"
                }
              >
                <Crop className="w-3.5 h-3.5 shrink-0" />
                <span>
                  {isEn ? "Crop Plot" : "框选结果图"}
                  {manualPatches.length > 0 ? ` (${manualPatches.length})` : ""}
                </span>
              </button>
              {manualPatches.length > 0 && (
                <button
                  type="button"
                  onClick={() => setManualPatches([])}
                  className="px-2 py-1 rounded-lg text-xs font-medium text-slate-500 hover:text-rose-600 hover:bg-rose-50 border border-slate-200 whitespace-nowrap shrink-0"
                >
                  {isEn ? "Clear" : "清空"}
                </button>
              )}

              <button
                type="button"
                onClick={() => setDotGrid((v) => !v)}
                className={`inline-flex items-center gap-1 px-2.5 py-1 rounded-lg text-xs border transition-colors ${
                  dotGrid
                    ? "bg-slate-900 text-white border-slate-900"
                    : "bg-white text-slate-600 border-slate-200"
                }`}
                title={isEn ? "Toggle dot-grid canvas" : "切换画布点阵网格背景"}
              >
                <Grid className="w-3.5 h-3.5" />
                <span className="hidden sm:inline">
                  {isEn ? "Dot Grid" : "网格底纹"}
                </span>
              </button>

              <button
                type="button"
                onClick={() => setZoom((z) => Math.max(50, z - 25))}
                className="p-1.5 rounded-lg border border-slate-200 hover:bg-slate-50 text-slate-700"
                title={isEn ? "Zoom out" : "缩小"}
              >
                <ZoomOut className="w-4 h-4" />
              </button>
              <span className="text-xs font-mono w-12 text-center text-slate-700">
                {zoom}%
              </span>
              <button
                type="button"
                onClick={() => setZoom((z) => Math.min(250, z + 25))}
                className="p-1.5 rounded-lg border border-slate-200 hover:bg-slate-50 text-slate-700"
                title={isEn ? "Zoom in" : "放大"}
              >
                <ZoomIn className="w-4 h-4" />
              </button>
              <button
                type="button"
                onClick={() => setZoom(100)}
                className="p-1.5 rounded-lg border border-slate-200 hover:bg-slate-50 text-slate-700"
                title={isEn ? "Reset zoom" : "复位缩放"}
              >
                <RotateCcw className="w-3.5 h-3.5" />
              </button>
            </div>
          </div>

          {/* Compliance Notice for Restricted Preview Papers */}
          {item.access_tier === "restricted_preview" && (
            <div className="px-4 py-2.5 bg-amber-50 border-b border-amber-200/80 flex flex-wrap items-center justify-between gap-2 text-xs text-amber-900">
              <div className="flex items-center gap-2">
                <ShieldAlert className="w-4 h-4 text-amber-600 shrink-0" />
                <span>
                  {isEn ? (
                    <>
                      Protected under <code className="font-mono">{item.license_code}</code> — indexed preview &amp; palette shown for academic reference.
                    </>
                  ) : (
                    <>
                      该文献受版权保护（<code className="font-mono">{item.license_code}</code>），本站展示构图索引与色卡解析。
                    </>
                  )}
                </span>
              </div>
              <a
                href={item.paper_url}
                target="_blank"
                rel="noreferrer"
                className="inline-flex items-center gap-1 px-2.5 py-1 rounded-md bg-amber-600 hover:bg-amber-700 text-white font-semibold transition-colors"
              >
                {isEn ? "View Original Paper" : "前往原文查看高清图"}
                <ExternalLink className="w-3.5 h-3.5" />
              </a>
            </div>
          )}

          {/* Scrollable / Zoomable Viewport */}
          <div
            className={`flex-1 overflow-auto flex items-center justify-center p-6 ${
              dotGrid ? "bg-canvas-dots" : "bg-white"
            }`}
          >
            <PatchRegionSelector
              src={displaySrc}
              alt={item.paper_title}
              enabled={cropMode}
              patches={manualPatches}
              onChange={setManualPatches}
              zoomPct={zoom}
              isEn={isEn}
              imgClassName="max-h-full rounded-lg shadow-sm"
            />
          </div>
        </div>

        {/* Right Pane: Academic Design, Editable PPTX Studio & Palette Workbench */}
        <div className="w-full lg:w-[450px] xl:w-[485px] flex flex-col bg-white overflow-y-auto">
          {/* Header */}
          <div className="p-5 border-b border-slate-100 flex items-start justify-between gap-3">
            <div className="space-y-2">
              <div className="flex flex-wrap items-center gap-1.5">
                {awardLabel && (
                  <span className="px-2.5 py-0.5 rounded-md text-xs font-semibold bg-[#f2ede4] text-[#5e5240] border border-[#e3dacb]">
                    {awardLabel}
                  </span>
                )}
                <span
                  className={`px-2.5 py-0.5 rounded-md text-xs font-semibold border ${typeMeta.badgeClass}`}
                >
                  {isEn ? roleI18n.en : roleI18n.zh}
                </span>
                <span className="px-2.5 py-0.5 rounded-md text-xs font-medium bg-slate-100 text-slate-700">
                  {topoMeta.symbol} {isEn ? topoI18n.en : topoI18n.zh}
                </span>
              </div>
              <h2 className="text-base font-bold text-slate-900 leading-snug">
                {item.paper_title}
              </h2>
              <p className="text-xs text-slate-500 flex flex-wrap items-center gap-x-2 gap-y-1">
                <span>{item.paper_authors.join(", ")}</span>
                <span>·</span>
                <a
                  href={item.paper_url}
                  target="_blank"
                  rel="noreferrer"
                  className="text-indigo-600 hover:underline inline-flex items-center gap-0.5 font-semibold"
                >
                  {isEn ? "Original Paper" : "论文原文链接"}{" "}
                  <ExternalLink className="w-3 h-3" />
                </a>
                {item.github_url && (
                  <>
                    <span>·</span>
                    <a
                      href={item.github_url}
                      target="_blank"
                      rel="noreferrer"
                      className="text-slate-700 hover:text-slate-950 hover:underline inline-flex items-center gap-0.5 font-semibold"
                    >
                      GitHub <ExternalLink className="w-3 h-3" />
                    </a>
                  </>
                )}
              </p>
            </div>

            <div className="flex items-center gap-1 shrink-0">
              {onRejectFigure && (
                <button
                  type="button"
                  onClick={() => {
                    onRejectFigure(item);
                    onClose();
                  }}
                  title={isEn ? "Remove from gallery" : "人工审查：从画廊永久剔除该图"}
                  className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-xl bg-rose-50 hover:bg-rose-600 text-rose-700 hover:text-white border border-rose-200 text-xs font-bold transition-colors whitespace-nowrap shrink-0"
                >
                  <Trash2 className="w-3.5 h-3.5" />
                  <span>{isEn ? "Remove" : "剔除"}</span>
                </button>
              )}
              <button
                type="button"
                onClick={handleSafeClose}
                aria-label={isEn ? "Close inspector" : "关闭检视器"}
                className="p-2 rounded-xl text-slate-400 hover:text-slate-700 hover:bg-slate-100"
              >
                <X className="w-5 h-5" />
              </button>
            </div>
          </div>

          <div className="p-5 space-y-6">
            {/* Section 0: 1:1 Editable Visio (.vsdx) & PowerPoint (.pptx) Studio */}
            <section className="rounded-2xl border border-[#e2dfd8] bg-[#f7f6f2] p-3.5 space-y-3">
              <div className="flex items-center justify-between gap-2">
                <h3 className="text-xs font-bold text-[#2b2d31] flex items-center gap-1.5">
                  <FileDown className="w-4 h-4 text-slate-500" />
                  {isEn
                    ? "1:1 Editable Source (.vsdx / .pptx)"
                    : "1:1 复刻可编辑源文件 (.vsdx / .pptx)"}
                </h3>

                <div className="flex items-center gap-1.5">
                  {(visioLoading || pptLoading) && (
                    <button
                      type="button"
                      onClick={handleCancelExport}
                      className="inline-flex items-center gap-1 px-2 py-1 rounded-lg text-[11px] font-semibold border border-stone-300 bg-white text-stone-700 hover:bg-stone-100 transition-colors"
                    >
                      <X className="w-3 h-3" />
                      <span>{isEn ? "Cancel" : "取消"}</span>
                    </button>
                  )}
                  <button
                    type="button"
                    onClick={() => setShowApiConfig((s) => !s)}
                    className={`inline-flex items-center gap-1 px-2 py-1 rounded-lg text-[11px] font-medium border transition-colors ${
                      showApiConfig
                        ? "bg-[#323438] text-white border-[#323438]"
                        : "bg-white text-slate-600 border-stone-200 hover:bg-stone-50"
                    }`}
                  >
                    <Settings2 className="w-3 h-3" />
                    <span>{isEn ? "AI Key" : "AI 配置"}</span>
                  </button>
                </div>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                {/* Format A: 1:1 Replica Microsoft Visio (.vsdx) */}
                <button
                  type="button"
                  onClick={handleDownloadAiVisio}
                  disabled={visioLoading || pptLoading}
                  className="flex flex-col items-start justify-center px-3 py-2.5 rounded-xl bg-[#435163] hover:bg-[#364252] text-[#f8f7f5] text-left transition-all shadow-sm disabled:opacity-65"
                >
                  <span className="inline-flex items-center gap-1.5 text-xs font-bold">
                    {visioLoading ? (
                      <Loader2 className="w-3.5 h-3.5 animate-spin shrink-0" />
                    ) : (
                      <FileDown className="w-3.5 h-3.5 text-slate-300 shrink-0" />
                    )}
                    {visioLoading
                      ? isEn
                        ? "Visiomaster 1:1..."
                        : "Visiomaster 复刻中..."
                      : isEn
                        ? "1:1 Editable Visio .vsdx"
                        : "1:1 复刻 Visio .vsdx"}
                  </span>
                  <span className="text-[11px] text-slate-300/90 mt-0.5">
                    {isEn ? "Visiomaster Skill · Native COM" : "Visiomaster 技能引擎"}
                  </span>
                </button>

                {/* Format B: 1:1 Replica PowerPoint (.pptx) */}
                <button
                  type="button"
                  onClick={handleDownloadAiPptx}
                  disabled={pptLoading || visioLoading}
                  className="flex flex-col items-start justify-center px-3 py-2.5 rounded-xl bg-[#34363b] hover:bg-[#282a2e] text-[#f8f7f5] text-left transition-all shadow-sm disabled:opacity-65"
                >
                  <span className="inline-flex items-center gap-1.5 text-xs font-bold">
                    {pptLoading ? (
                      <Loader2 className="w-3.5 h-3.5 animate-spin shrink-0" />
                    ) : (
                      <Sparkles className="w-3.5 h-3.5 text-stone-300 shrink-0" />
                    )}
                    {pptLoading
                      ? isEn
                        ? "Sci-Illustrator 1:1..."
                        : "PPT 质检复刻中..."
                      : isEn
                        ? "1:1 Editable PPT .pptx"
                        : "1:1 复刻 PPT .pptx"}
                  </span>
                  <span className="text-[11px] text-stone-300/90 mt-0.5">
                    {isEn
                      ? "Scientific Illustrator Skill"
                      : "Scientific Illustrator 技能引擎"}
                  </span>
                </button>
              </div>

              {/* Live Desktop Control & 3-Round Pixel-Diff Checkboxes */}
              <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-[11px] font-medium text-slate-600 px-0.5">
                <label className="inline-flex items-center gap-1.5 cursor-pointer select-none">
                  <input
                    type="checkbox"
                    checked={openDesktop}
                    onChange={(e) => setOpenDesktop(e.target.checked)}
                    className="rounded border-slate-300 text-indigo-600 focus:ring-indigo-500"
                  />
                  <span>
                    {isEn ? "Open desktop PPT / Visio" : "在电脑打开 PPT / Visio 实时显示"}
                  </span>
                </label>
                <label className="inline-flex items-center gap-1.5 cursor-pointer select-none">
                  <input
                    type="checkbox"
                    checked={enableVisualReview}
                    onChange={(e) => setEnableVisualReview(e.target.checked)}
                    className="rounded border-slate-300 text-indigo-600 focus:ring-indigo-500"
                  />
                  <span>{isEn ? "3-Round Pixel Fix" : "多轮标尺像素纠偏"}</span>
                </label>
              </div>

              {liveStageMsg && (
                <div className="px-3 py-2 rounded-xl bg-indigo-50 border border-indigo-200/80 space-y-1">
                  <div className="text-xs font-semibold text-indigo-900 flex items-center gap-2">
                    <Loader2 className="w-3.5 h-3.5 animate-spin text-indigo-600 shrink-0" />
                    <span className="truncate">{liveStageMsg}</span>
                  </div>
                  <p className="text-[11px] text-indigo-700/80 pl-5">
                    {isEn
                      ? "You can close this modal (×) or reload the page — it will keep running in the background."
                      : "可直接点击右上角 × 关闭窗口或刷新页面，任务将在后台继续制作。"}
                  </p>
                </div>
              )}

              {latestFigureJob?.status === "done" && latestFigureJob.downloadUrl && (
                <div className="px-3 py-2 rounded-xl bg-emerald-50 border border-emerald-200 flex items-center justify-between gap-2">
                  <div className="flex items-center gap-1.5 min-w-0 text-xs font-semibold text-emerald-900">
                    <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0" />
                    <span className="truncate">
                      {isEn ? "Replica ready" : "1:1 复刻已完成"}
                      {typeof latestFigureJob.similarityPct === "number" &&
                      latestFigureJob.similarityPct > 0
                        ? ` · ${latestFigureJob.similarityPct.toFixed(1)}%`
                        : ""}
                    </span>
                  </div>
                  <button
                    type="button"
                    onClick={() => downloadJobFile(latestFigureJob)}
                    className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white text-[11px] font-semibold shrink-0 transition-colors"
                  >
                    <Download className="w-3 h-3" />
                    <span>
                      {isEn
                        ? "Download"
                        : `下载 .${latestFigureJob.target === "ppt" ? "pptx" : "vsdx"}`}
                    </span>
                  </button>
                </div>
              )}

              {renderedPreviewPng && (
                <div className="rounded-xl border border-emerald-200 bg-emerald-50/40 p-2 space-y-1.5">
                  <div className="flex items-center justify-between text-[11px] font-bold text-emerald-900 px-1">
                    <span>
                      {isEn ? "Rendered Desktop Output" : "本机实拍渲染对比"}
                      {similarityPct !== null ? ` · ${similarityPct.toFixed(1)}%` : ""}
                    </span>
                    <button
                      type="button"
                      onClick={() =>
                        setDismissedPreviewJobId(latestFigureJob?.jobId ?? "__hidden__")
                      }
                      className="text-slate-400 hover:text-slate-700"
                    >
                      <X className="w-3.5 h-3.5" />
                    </button>
                  </div>
                  <img
                    src={renderedPreviewPng}
                    alt="Rendered 1:1 Output"
                    className="w-full max-h-44 object-contain rounded-lg bg-white border border-slate-200"
                  />
                </div>
              )}

              <Link
                href={`/studio?mode=generate&ref=${encodeURIComponent(item.id)}`}
                onClick={handleSafeClose}
                className="w-full flex items-center justify-between gap-2 px-3 py-2 rounded-xl bg-white hover:bg-indigo-50/80 border border-indigo-200/90 text-xs font-semibold text-indigo-900 transition-colors shadow-[0_1px_4px_rgba(79,70,229,0.06)]"
              >
                <span className="inline-flex items-center gap-1.5">
                  <Wand2 className="w-3.5 h-3.5 text-indigo-600 shrink-0" />
                  {isEn
                    ? "Use this palette & layout to generate my paper figure"
                    : "以此图配色与构图为母版，生成我的论文配图"}
                </span>
                <span className="text-[11px] font-bold text-indigo-600 shrink-0">
                  {isEn ? "AI Studio →" : "去工坊 →"}
                </span>
              </Link>

              {effectiveAiError && (
                <div className="px-3 py-2 rounded-xl bg-rose-50 border border-rose-200 text-[11px] text-rose-700 leading-relaxed">
                  {effectiveAiError}
                </div>
              )}

              {/* Collapsible Multimodal API Settings Drawer */}
              {showApiConfig && (
                <div className="rounded-xl bg-white border border-slate-200 p-3 space-y-2.5 text-xs">
                  <div className="flex flex-wrap items-center justify-between gap-1">
                    <span className="font-semibold text-slate-700">
                      {isEn ? "Multimodal Vision API" : "多模态视觉模型配置（仅存本地浏览器）"}
                    </span>
                    <div className="flex items-center gap-1">
                      <button
                        type="button"
                        onClick={() =>
                          updateConfig({
                            provider: "openai_compatible",
                            baseUrl: "https://dashscope.aliyuncs.com/compatible-mode/v1",
                            model: "qwen-vl-max-latest",
                          })
                        }
                        className="px-2 py-0.5 rounded bg-slate-100 hover:bg-slate-200 text-[10px] font-medium text-slate-700"
                      >
                        Qwen-VL
                      </button>
                      <button
                        type="button"
                        onClick={() =>
                          updateConfig({
                            provider: "openai_compatible",
                            baseUrl: "https://api.openai.com/v1",
                            model: "gpt-4o",
                          })
                        }
                        className="px-2 py-0.5 rounded bg-slate-100 hover:bg-slate-200 text-[10px] font-medium text-slate-700"
                      >
                        GPT-4o / 中转
                      </button>
                      <button
                        type="button"
                        onClick={() =>
                          updateConfig({
                            provider: "gemini",
                            model: "gemini-2.5-flash",
                          })
                        }
                        className="px-2 py-0.5 rounded bg-slate-100 hover:bg-slate-200 text-[10px] font-medium text-slate-700"
                      >
                        Gemini
                      </button>
                    </div>
                  </div>

                  {vlmConfig.provider === "openai_compatible" && (
                    <input
                      type="text"
                      value={vlmConfig.baseUrl}
                      onChange={(e) => updateConfig({ baseUrl: e.target.value })}
                      placeholder="Base URL (e.g. https://api.openai.com/v1)"
                      className="w-full px-2.5 py-1.5 rounded-lg border border-slate-200 font-mono text-[11px]"
                    />
                  )}

                  <div className="grid grid-cols-2 gap-2">
                    <input
                      type="text"
                      value={vlmConfig.model}
                      onChange={(e) => updateConfig({ model: e.target.value })}
                      placeholder="Model (e.g. gpt-4o)"
                      className="px-2.5 py-1.5 rounded-lg border border-slate-200 font-mono text-[11px]"
                    />
                    <input
                      type="password"
                      value={vlmConfig.apiKey}
                      onChange={(e) => updateConfig({ apiKey: e.target.value })}
                      placeholder={
                        serverHasKey
                          ? isEn
                            ? "Server Key Ready (Optional)"
                            : "服务端已配 Key（可留空）"
                          : "API Key (sk-... / AIza...)"
                      }
                      className="px-2.5 py-1.5 rounded-lg border border-slate-200 font-mono text-[11px]"
                    />
                  </div>
                </div>
              )}
            </section>

            {/* Section 1: 5-Color Academic Palette + Multi-Format Exporter */}
            <section className="space-y-3">
              <div className="flex items-center justify-between">
                <h3 className="text-xs font-bold uppercase tracking-wider text-slate-500">
                  {isEn
                    ? "5-Color Scientific Palette (Click to Copy)"
                    : "5 色科研色板（点击复制色号）"}
                </h3>
              </div>

              <div className="grid grid-cols-5 gap-2">
                {item.color_palette.map((sw, idx) => (
                  <button
                    key={idx}
                    type="button"
                    onClick={() =>
                      copyWithFeedback(
                        `sw-${idx}`,
                        sw.hex,
                        isEn
                          ? `Copied ${sw.hex} (RGB: ${sw.rgb.join(", ")})`
                          : `已复制色号 ${sw.hex} (RGB: ${sw.rgb.join(", ")})`
                      )
                    }
                    className="group rounded-xl border border-slate-200 p-1.5 hover:border-slate-400 transition-all text-left bg-slate-50/50"
                  >
                    <div
                      className="h-11 w-full rounded-lg shadow-inner mb-1.5 flex items-center justify-center"
                      style={{ backgroundColor: sw.hex }}
                    >
                      {copiedKey === `sw-${idx}` && (
                        <Check className="w-4 h-4 text-white drop-shadow" />
                      )}
                    </div>
                    <div className="font-mono text-[11px] font-semibold text-slate-800 truncate">
                      {sw.hex}
                    </div>
                    <div className="text-[10px] text-slate-400">
                      {Math.round(sw.ratio * 100)}%
                    </div>
                  </button>
                ))}
              </div>

              {/* Compact Single-Row Code Exporter (Expandable, Zero Horizontal Scrollbar) */}
              <div className="rounded-xl border border-slate-800/90 bg-slate-900 text-slate-100 overflow-hidden">
                <div className="px-2 py-1.5 flex items-center justify-between gap-1.5">
                  <div className="flex items-center gap-0.5 min-w-0">
                    {(
                      [
                        { id: "latex", label: "LaTeX" },
                        { id: "python", label: "Python" },
                        { id: "ppt", label: "PPT" },
                        { id: "css", label: "CSS" },
                      ] as const
                    ).map((tab) => (
                      <button
                        key={tab.id}
                        type="button"
                        onClick={() => {
                          setCodeTab(tab.id);
                          setShowCodeSnippet(true);
                        }}
                        className={`px-2 py-1 rounded-lg text-[11px] font-medium whitespace-nowrap transition-colors ${
                          codeTab === tab.id
                            ? "bg-stone-600 text-white"
                            : "text-slate-400 hover:text-white hover:bg-slate-800"
                        }`}
                      >
                        {tab.label}
                      </button>
                    ))}
                  </div>

                  <div className="flex items-center gap-1 shrink-0">
                    <button
                      type="button"
                      onClick={() =>
                        copyWithFeedback(
                          "code-snippet",
                          codeSnippet,
                          isEn
                            ? `Copied ${codeTab.toUpperCase()} palette snippet!`
                            : `已复制 ${codeTab.toUpperCase()} 配色代码！`
                        )
                      }
                      className="inline-flex items-center gap-1 px-2 py-1 rounded-lg text-[11px] font-semibold whitespace-nowrap bg-slate-800 hover:bg-slate-700 text-emerald-300 transition-colors"
                    >
                      {copiedKey === "code-snippet" ? (
                        <Check className="w-3 h-3" />
                      ) : (
                        <Copy className="w-3 h-3" />
                      )}
                      {copiedKey === "code-snippet"
                        ? isEn
                          ? "Copied"
                          : "已复制"
                        : isEn
                          ? "Copy"
                          : "复制"}
                    </button>
                    <button
                      type="button"
                      onClick={() => setShowCodeSnippet((v) => !v)}
                      title={
                        showCodeSnippet
                          ? isEn
                            ? "Collapse code"
                            : "收起代码"
                          : isEn
                            ? "Preview code"
                            : "查看代码"
                      }
                      className="p-1 rounded-lg text-slate-400 hover:text-white hover:bg-slate-800 transition-colors"
                    >
                      {showCodeSnippet ? (
                        <ChevronUp className="w-3.5 h-3.5" />
                      ) : (
                        <ChevronDown className="w-3.5 h-3.5" />
                      )}
                    </button>
                  </div>
                </div>

                {showCodeSnippet && (
                  <pre className="px-3 py-2.5 text-[11px] font-mono leading-5 text-slate-200 bg-slate-950 border-t border-slate-800 whitespace-pre-wrap break-all">
                    {codeSnippet}
                  </pre>
                )}
              </div>
            </section>

            {/* Section 2: Unified Concise Design Breakdown */}
            {(() => {
              const rawTips = (item.design_takeaways || [])
                .map((tip) =>
                  tip
                    .replace(/^原图设计拆解[:：]\s*/i, "")
                    .replace(
                      /^[^：:]{2,56}(?:顶刊严选|精选)[^：:]*[:：]\s*/i,
                      ""
                    )
                    .replace(
                      /\s*Approximate pixel samples recorded in the source notes[\s\S]*$/i,
                      ""
                    )
                    .trim()
                )
                .filter(Boolean);

              const rawSummary = (isEn ? item.summary_en : item.summary_zh || "").trim();
              const titleProbe = (item.paper_title || "").slice(0, 18).toLowerCase();
              const summaryIsRedundant =
                !rawSummary ||
                (rawTips.length > 0 &&
                  ((titleProbe.length >= 6 &&
                    rawSummary.toLowerCase().includes(titleProbe)) ||
                    (item.venue && rawSummary.includes(item.venue))));

              const notes = Array.from(
                new Set(
                  summaryIsRedundant
                    ? rawTips
                    : [rawSummary, ...rawTips]
                )
              );

              if (notes.length === 0) return null;

              return (
                <section className="space-y-2">
                  <h3 className="text-xs font-bold uppercase tracking-wider text-slate-500 flex items-center gap-1.5">
                    <Lightbulb className="w-3.5 h-3.5 text-amber-500" />
                    {isEn ? "Design Notes" : "构图与配色要点"}
                  </h3>
                  <ul className="rounded-xl border border-slate-200/80 bg-slate-50/70 px-3.5 py-2.5 space-y-2">
                    {notes.map((note, idx) => (
                      <li
                        key={idx}
                        className="flex items-start gap-2 text-xs text-slate-700 leading-relaxed"
                      >
                        <span className="w-1.5 h-1.5 rounded-full bg-stone-400 shrink-0 mt-[7px]" />
                        <span>{note}</span>
                      </li>
                    ))}
                  </ul>
                </section>
              );
            })()}

            {/* Section 3: Save to Moodboard Folder */}
            <section className="space-y-2">
              <h3 className="text-xs font-bold uppercase tracking-wider text-slate-500 flex items-center gap-1.5">
                <Bookmark className="w-3.5 h-3.5 text-indigo-600" />
                {isEn ? "Save to Moodboard" : "归档到灵感板"}
              </h3>
              <div className="flex flex-wrap gap-1.5">
                {collections.map((board) => {
                  const inBoard = board.figureIds.includes(item.id);
                  const bName = formatBoardName(board.name, locale);
                  return (
                    <button
                      key={board.id}
                      type="button"
                      onClick={() => {
                        toggleFigureInBoard(item.id, board.id);
                        onNotify(
                          inBoard
                            ? isEn
                              ? `Removed from "${bName}"`
                              : `已从「${bName}」移除`
                            : isEn
                              ? `Saved to "${bName}"`
                              : `已加入「${bName}」`
                        );
                      }}
                      className={`inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg text-[11px] font-medium border transition-colors ${
                        inBoard
                          ? "bg-amber-50 text-amber-900 border-amber-300"
                          : "bg-white text-slate-700 border-slate-200 hover:bg-slate-50"
                      }`}
                    >
                      <Bookmark
                        className={`w-3 h-3 ${
                          inBoard ? "fill-amber-500 text-amber-500" : "text-slate-400"
                        }`}
                      />
                      {bName}
                    </button>
                  );
                })}
              </div>
            </section>

            {/* Section 4: Tags, Collapsible Caption & BibTeX */}
            <section className="space-y-2.5 pt-2.5 border-t border-slate-100">
              {(item.visual_styles.length > 0 || item.domains.length > 0) && (
                <div className="flex flex-wrap gap-1.5">
                  {item.visual_styles.map((st) => {
                    const stI18n = VISUAL_STYLE_I18N[st];
                    return (
                      <span
                        key={st}
                        className="px-2 py-0.5 rounded-md text-[11px] bg-slate-100 text-slate-600"
                      >
                        {stI18n ? (isEn ? stI18n.en : stI18n.zh) : st}
                      </span>
                    );
                  })}
                  {item.domains.map((dom) => (
                    <span
                      key={dom}
                      className="px-2 py-0.5 rounded-md text-[11px] bg-stone-100 text-stone-600"
                    >
                      #{dom}
                    </span>
                  ))}
                </div>
              )}

              {item.caption && (
                <div className="rounded-lg border border-slate-200/70 bg-slate-50/70 overflow-hidden">
                  <button
                    type="button"
                    onClick={() => setShowCaption((v) => !v)}
                    className="w-full px-3 py-2 text-[11px] font-medium text-slate-600 hover:text-slate-900 flex items-center justify-between gap-2"
                  >
                    <span className="inline-flex items-center gap-1.5">
                      <Quote className="w-3 h-3 text-slate-400" />
                      {isEn ? "Original Paper Caption" : "查看原始论文图注"}
                    </span>
                    {showCaption ? (
                      <ChevronUp className="w-3.5 h-3.5 text-slate-400" />
                    ) : (
                      <ChevronDown className="w-3.5 h-3.5 text-slate-400" />
                    )}
                  </button>
                  {showCaption && (
                    <div className="px-3 pb-2.5 text-xs text-slate-600 leading-relaxed border-t border-slate-200/60 pt-2">
                      {item.caption}
                    </div>
                  )}
                </div>
              )}

              <div className="flex items-center justify-between gap-2 pt-0.5">
                <button
                  type="button"
                  onClick={() =>
                    copyWithFeedback(
                      "bibtex",
                      formatBibtex(item),
                      isEn ? "Copied BibTeX citation!" : "已复制论文 BibTeX 引用代码"
                    )
                  }
                  className="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg text-[11px] font-medium border border-slate-200 hover:bg-slate-50 text-slate-700"
                >
                  <Code2 className="w-3.5 h-3.5 text-slate-500" />
                  {isEn ? "Copy BibTeX" : "复制 BibTeX"}
                </button>

                <a
                  href={`/copyright?figureId=${encodeURIComponent(item.id)}&paperUrl=${encodeURIComponent(item.paper_url)}`}
                  className="text-[11px] text-slate-400 hover:text-slate-600 underline"
                >
                  {isEn ? "Author Claim / Takedown" : "作者授权 / 版权反馈"}
                </a>
              </div>
            </section>
          </div>
        </div>
      </div>
    </div>
  );
}
