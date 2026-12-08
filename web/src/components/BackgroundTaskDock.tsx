"use client";

import { useState } from "react";
import { usePathname, useRouter } from "next/navigation";
import {
  AlertCircle,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Download,
  ExternalLink,
  Layers,
  Loader2,
  Square,
  X,
} from "lucide-react";
import { useReconstructTasks } from "@/lib/reconstruct-task-store";
import { useLocale } from "@/lib/i18n";

export function BackgroundTaskDock() {
  const { locale } = useLocale();
  const isEn = locale === "en";
  const pathname = usePathname();
  const router = useRouter();
  const {
    jobs,
    runningCount,
    dockToast,
    cancelJob,
    dismissJob,
    downloadJobFile,
    requestOpenFigure,
    clearDockToast,
  } = useReconstructTasks();

  const [expanded, setExpanded] = useState(true);

  const handleInspectFigure = (figureId: string) => {
    if (pathname === "/") {
      requestOpenFigure(figureId);
    } else {
      router.push(`/?inspect=${encodeURIComponent(figureId)}`);
    }
  };

  if (jobs.length === 0 && !dockToast) {
    return null;
  }

  const primaryJob = jobs.find((j) => j.status === "running") || jobs[0];

  return (
    <div className="fixed bottom-5 right-5 z-[60] flex flex-col items-end gap-2 max-w-[92vw] sm:max-w-sm pointer-events-none">
      {/* Completion / status toast */}
      {dockToast && (
        <div className="pointer-events-auto flex items-center gap-2 px-3.5 py-2.5 rounded-xl bg-slate-900 text-white text-xs font-medium shadow-xl border border-slate-700/80 max-w-full">
          <CheckCircle2 className="w-4 h-4 text-emerald-400 shrink-0" />
          <span className="truncate">{dockToast}</span>
          <button
            type="button"
            onClick={clearDockToast}
            className="text-slate-400 hover:text-white ml-1 shrink-0"
            aria-label="Close notification"
          >
            <X className="w-3.5 h-3.5" />
          </button>
        </div>
      )}

      {jobs.length > 0 && (
        <div className="pointer-events-auto w-[340px] max-w-[92vw] rounded-2xl bg-white/95 backdrop-blur-md border border-slate-200/90 shadow-2xl overflow-hidden">
          {/* Header Bar */}
          <button
            type="button"
            onClick={() => setExpanded((v) => !v)}
            className="w-full px-3.5 py-2.5 bg-slate-900 text-white flex items-center justify-between gap-2 hover:bg-slate-800 transition-colors"
          >
            <div className="flex items-center gap-2 min-w-0">
              {runningCount > 0 ? (
                <Loader2 className="w-4 h-4 text-sky-400 animate-spin shrink-0" />
              ) : (
                <Layers className="w-4 h-4 text-emerald-400 shrink-0" />
              )}
              <div className="text-left min-w-0">
                <div className="text-xs font-bold leading-tight truncate">
                  {runningCount > 0
                    ? isEn
                      ? `Background Reconstructing (${runningCount})`
                      : `后台 1:1 复刻中（${runningCount}）`
                    : isEn
                      ? `Recent Replica Tasks (${jobs.length})`
                      : `后台复刻任务（${jobs.length}）`}
                </div>
                {!expanded && primaryJob && (
                  <div className="text-[10px] text-slate-300 truncate mt-0.5">
                    {primaryJob.stageMsg || primaryJob.figureTitle}
                  </div>
                )}
              </div>
            </div>
            <span className="text-slate-300 shrink-0">
              {expanded ? (
                <ChevronDown className="w-4 h-4" />
              ) : (
                <ChevronUp className="w-4 h-4" />
              )}
            </span>
          </button>

          {/* Task List */}
          {expanded && (
            <div className="max-h-72 overflow-y-auto divide-y divide-slate-100">
              {jobs.map((job) => {
                const isRunning = job.status === "running";
                const isDone = job.status === "done";
                const isError = job.status === "error";
                const isCancelled = job.status === "cancelled";

                return (
                  <div
                    key={job.jobId}
                    className="p-3 space-y-2 hover:bg-slate-50/70 transition-colors"
                  >
                    <div className="flex items-start justify-between gap-2">
                      <div className="min-w-0 flex-1">
                        <div className="flex items-center gap-1.5 flex-wrap">
                          <span
                            className={`px-1.5 py-0.5 rounded text-[10px] font-bold uppercase ${
                              job.target === "ppt"
                                ? "bg-indigo-100 text-indigo-800"
                                : "bg-sky-100 text-sky-800"
                            }`}
                          >
                            {job.target === "ppt" ? "PPTX" : "VSDX"}
                          </span>
                          {job.figureVenue && (
                            <span className="text-[10px] font-medium text-slate-500">
                              {job.figureVenue}
                            </span>
                          )}
                          {typeof job.similarityPct === "number" &&
                            job.similarityPct > 0 && (
                              <span className="px-1.5 py-0.5 rounded bg-emerald-50 text-emerald-700 text-[10px] font-bold">
                                {job.similarityPct.toFixed(1)}%
                              </span>
                            )}
                        </div>
                        <p
                          className="text-xs font-semibold text-slate-900 truncate mt-1"
                          title={job.figureTitle}
                        >
                          {job.figureTitle}
                        </p>
                      </div>

                      {!isRunning && (
                        <button
                          type="button"
                          onClick={() => void dismissJob(job.jobId)}
                          className="p-1 rounded-md text-slate-400 hover:text-slate-700 hover:bg-slate-100 shrink-0"
                          title={isEn ? "Dismiss" : "移除记录"}
                        >
                          <X className="w-3.5 h-3.5" />
                        </button>
                      )}
                    </div>

                    {/* Status Line */}
                    <div className="flex items-center gap-1.5 text-[11px]">
                      {isRunning && (
                        <>
                          <Loader2 className="w-3.5 h-3.5 text-indigo-600 animate-spin shrink-0" />
                          <span className="text-indigo-900 font-medium truncate">
                            {job.stageMsg}
                          </span>
                        </>
                      )}
                      {isDone && (
                        <>
                          <CheckCircle2 className="w-3.5 h-3.5 text-emerald-600 shrink-0" />
                          <span className="text-emerald-800 font-medium truncate">
                            {isEn ? "Ready" : "已完成"}
                            {job.openedOnDesktop
                              ? isEn
                                ? " · Opened on desktop"
                                : " · 已在桌面打开"
                              : ""}
                          </span>
                        </>
                      )}
                      {isError && (
                        <>
                          <AlertCircle className="w-3.5 h-3.5 text-rose-600 shrink-0" />
                          <span
                            className="text-rose-700 truncate"
                            title={job.error || ""}
                          >
                            {job.error || (isEn ? "Failed" : "执行失败")}
                          </span>
                        </>
                      )}
                      {isCancelled && (
                        <span className="text-slate-500">
                          {isEn ? "Cancelled" : "已取消"}
                        </span>
                      )}
                    </div>

                    {/* Actions */}
                    <div className="flex items-center gap-1.5 pt-0.5">
                      {job.figureId && (
                        <button
                          type="button"
                          onClick={() => handleInspectFigure(job.figureId!)}
                          className="inline-flex items-center gap-1 px-2 py-1 rounded-lg bg-slate-100 hover:bg-slate-200 text-slate-700 text-[11px] font-semibold transition-colors"
                        >
                          <ExternalLink className="w-3 h-3" />
                          <span>{isEn ? "Inspect" : "查看原图"}</span>
                        </button>
                      )}

                      {isDone && job.downloadUrl && (
                        <button
                          type="button"
                          onClick={() => downloadJobFile(job)}
                          className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white text-[11px] font-semibold transition-colors"
                        >
                          <Download className="w-3 h-3" />
                          <span>
                            {isEn
                              ? "Download"
                              : `下载 .${job.target === "ppt" ? "pptx" : "vsdx"}`}
                          </span>
                        </button>
                      )}

                      {isRunning && (
                        <button
                          type="button"
                          onClick={() => void cancelJob(job.jobId)}
                          className="inline-flex items-center gap-1 px-2 py-1 rounded-lg bg-rose-50 hover:bg-rose-100 text-rose-700 border border-rose-200 text-[11px] font-semibold transition-colors ml-auto"
                        >
                          <Square className="w-2.5 h-2.5 fill-current" />
                          <span>{isEn ? "Cancel" : "停止任务"}</span>
                        </button>
                      )}
                    </div>
                  </div>
                );
              })}

              <div className="px-3 py-1.5 bg-slate-50 text-[10px] text-slate-500 flex items-center justify-between">
                <span>
                  {isEn
                    ? "Closing modal or reloading page won't interrupt jobs."
                    : "关闭弹窗、刷新或关掉标签页均不影响后台继续制作"}
                </span>
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
