"use client";

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from "react";
import {
  prepareCompactUpload,
  type ManualPatchBox,
  type SkillReconstructMode,
} from "@/lib/skill-stream-client";
import type { VlmClientConfig } from "@/lib/scene-reconstruct";

export type BackgroundJobStatus = "running" | "done" | "error" | "cancelled";

export interface BackgroundReconstructJob {
  jobId: string;
  figureId: string | null;
  figureTitle: string;
  figureVenue: string | null;
  thumbUrl: string | null;
  mode: SkillReconstructMode;
  target: "visio" | "ppt";
  status: BackgroundJobStatus;
  stageKey: string;
  stageMsg: string;
  logs: string[];
  similarityPct: number | null;
  renderedPreviewPng: string | null;
  fileName: string | null;
  savedPath: string | null;
  downloadUrl: string | null;
  openedOnDesktop: boolean;
  rounds: number | null;
  bestRound: number | null;
  error: string | null;
  errorCode: string | null;
  createdAt: string;
  updatedAt: string;
  finishedAt: string | null;
}

export interface StartBackgroundJobParams {
  mode: SkillReconstructMode;
  target: "visio" | "ppt";
  title: string;
  figureId?: string;
  figureTitle?: string;
  figureVenue?: string;
  thumbUrl?: string;
  imageDataUrl: string;
  openDesktop: boolean;
  enableVisualReview: boolean;
  manualPatches?: ManualPatchBox[];
  vlmConfig: VlmClientConfig;
}

interface ReconstructTaskContextValue {
  jobs: BackgroundReconstructJob[];
  runningCount: number;
  dockToast: string | null;
  startBackgroundJob: (
    params: StartBackgroundJobParams
  ) => Promise<BackgroundReconstructJob>;
  cancelJob: (jobId: string) => Promise<void>;
  dismissJob: (jobId: string) => Promise<void>;
  downloadJobFile: (job: BackgroundReconstructJob) => void;
  refreshJobs: () => Promise<void>;
  getJobsForFigure: (figureId: string) => BackgroundReconstructJob[];
  requestOpenFigure: (figureId: string) => void;
  clearDockToast: () => void;
}

const ReconstructTaskContext = createContext<ReconstructTaskContextValue | null>(
  null
);

const DOWNLOADED_STORAGE_KEY = "scifig_auto_downloaded_jobs_v1";
const DISMISSED_STORAGE_KEY = "scifig_dismissed_jobs_v1";

function readIdSet(key: string): Set<string> {
  if (typeof window === "undefined") return new Set();
  try {
    const raw = window.localStorage.getItem(key);
    if (!raw) return new Set();
    const arr = JSON.parse(raw) as string[];
    return new Set(Array.isArray(arr) ? arr.slice(-80) : []);
  } catch {
    return new Set();
  }
}

function addIdToStorage(key: string, id: string): void {
  if (typeof window === "undefined") return;
  try {
    const set = readIdSet(key);
    set.add(id);
    window.localStorage.setItem(key, JSON.stringify(Array.from(set).slice(-80)));
  } catch {
    // ignore storage quota errors
  }
}

export function triggerJobDownload(job: BackgroundReconstructJob): void {
  if (typeof window === "undefined" || !job.downloadUrl) return;
  const a = document.createElement("a");
  a.href = job.downloadUrl;
  if (job.fileName) {
    a.download = job.fileName;
  }
  a.rel = "noopener";
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
}

export function ReconstructTaskProvider({ children }: { children: ReactNode }) {
  const [jobs, setJobs] = useState<BackgroundReconstructJob[]>([]);
  const [dockToast, setDockToast] = useState<string | null>(null);
  const sourcesRef = useRef<Map<string, EventSource>>(new Map());
  const toastTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  const pushToast = useCallback((msg: string) => {
    setDockToast(msg);
    if (toastTimerRef.current) clearTimeout(toastTimerRef.current);
    toastTimerRef.current = setTimeout(() => {
      setDockToast(null);
    }, 5200);
  }, []);

  const upsertJob = useCallback((incoming: BackgroundReconstructJob) => {
    setJobs((prev) => {
      const idx = prev.findIndex((j) => j.jobId === incoming.jobId);
      if (idx === -1) {
        return [incoming, ...prev].slice(0, 20);
      }
      const existing = prev[idx];
      const merged: BackgroundReconstructJob = {
        ...existing,
        ...incoming,
        // Preserve already-received preview PNG if a lightweight snapshot omits it
        renderedPreviewPng:
          incoming.renderedPreviewPng ?? existing.renderedPreviewPng,
      };
      const copy = [...prev];
      copy[idx] = merged;
      return copy;
    });
  }, []);

  const closeStream = useCallback((jobId: string) => {
    const es = sourcesRef.current.get(jobId);
    if (es) {
      es.close();
      sourcesRef.current.delete(jobId);
    }
  }, []);

  const handleJobCompleted = useCallback(
    (snap: BackgroundReconstructJob) => {
      const downloaded = readIdSet(DOWNLOADED_STORAGE_KEY);
      if (snap.downloadUrl && !downloaded.has(snap.jobId)) {
        addIdToStorage(DOWNLOADED_STORAGE_KEY, snap.jobId);
        triggerJobDownload(snap);
      }
      const engine =
        snap.target === "ppt" ? "Scientific Illustrator" : "Visiomaster";
      const simTag =
        typeof snap.similarityPct === "number" && snap.similarityPct > 0
          ? ` · ${snap.similarityPct.toFixed(1)}%`
          : "";
      const desktopTag = snap.openedOnDesktop ? " · 已在桌面打开" : "";
      pushToast(
        `${engine} 后台复刻完成${simTag}${desktopTag}：${snap.fileName || snap.figureTitle}`
      );
    },
    [pushToast]
  );

  const attachStream = useCallback(
    (jobId: string) => {
      if (typeof window === "undefined") return;
      if (sourcesRef.current.has(jobId)) return;

      const es = new EventSource(
        `/api/skill-reconstruct/jobs/${encodeURIComponent(jobId)}/stream`
      );
      sourcesRef.current.set(jobId, es);

      es.addEventListener("snapshot", (ev) => {
        try {
          const payload = JSON.parse((ev as MessageEvent).data) as {
            snapshot?: BackgroundReconstructJob;
          };
          if (payload.snapshot) {
            upsertJob(payload.snapshot);
            if (payload.snapshot.status !== "running") {
              closeStream(jobId);
            }
          }
        } catch {
          // ignore
        }
      });

      es.addEventListener("stage", (ev) => {
        try {
          const payload = JSON.parse((ev as MessageEvent).data) as {
            stage?: string;
            message?: string;
          };
          setJobs((prev) =>
            prev.map((j) =>
              j.jobId === jobId
                ? {
                    ...j,
                    stageKey: payload.stage || j.stageKey,
                    stageMsg: payload.message || j.stageMsg,
                    updatedAt: new Date().toISOString(),
                  }
                : j
            )
          );
        } catch {
          // ignore
        }
      });

      es.addEventListener("log", (ev) => {
        try {
          const payload = JSON.parse((ev as MessageEvent).data) as {
            text?: string;
          };
          if (!payload.text) return;
          setJobs((prev) =>
            prev.map((j) =>
              j.jobId === jobId
                ? {
                    ...j,
                    logs: [...j.logs.slice(-39), payload.text!],
                    updatedAt: new Date().toISOString(),
                  }
                : j
            )
          );
        } catch {
          // ignore
        }
      });

      es.addEventListener("preview", (ev) => {
        try {
          const payload = JSON.parse((ev as MessageEvent).data) as {
            renderedPngDataUrl?: string | null;
            similarityPct?: number;
          };
          setJobs((prev) =>
            prev.map((j) =>
              j.jobId === jobId
                ? {
                    ...j,
                    renderedPreviewPng:
                      payload.renderedPngDataUrl ?? j.renderedPreviewPng,
                    similarityPct:
                      typeof payload.similarityPct === "number" &&
                      payload.similarityPct > 0
                        ? payload.similarityPct
                        : j.similarityPct,
                    updatedAt: new Date().toISOString(),
                  }
                : j
            )
          );
        } catch {
          // ignore
        }
      });

      es.addEventListener("done", (ev) => {
        try {
          const payload = JSON.parse((ev as MessageEvent).data) as {
            snapshot?: BackgroundReconstructJob;
          };
          if (payload.snapshot) {
            upsertJob(payload.snapshot);
            handleJobCompleted(payload.snapshot);
          }
        } catch {
          // ignore
        } finally {
          closeStream(jobId);
        }
      });

      es.addEventListener("cancelled", (ev) => {
        try {
          const payload = JSON.parse((ev as MessageEvent).data) as {
            snapshot?: BackgroundReconstructJob;
          };
          if (payload.snapshot) {
            upsertJob(payload.snapshot);
          }
        } catch {
          // ignore
        } finally {
          closeStream(jobId);
        }
      });

      es.addEventListener("error", (ev) => {
        // Distinguish server-sent custom `event: error` with JSON data from transport errors
        const msgEv = ev as MessageEvent;
        if (typeof msgEv.data === "string" && msgEv.data.trim()) {
          try {
            const payload = JSON.parse(msgEv.data) as {
              error?: string;
              code?: string | null;
              snapshot?: BackgroundReconstructJob;
            };
            if (payload.snapshot) {
              upsertJob(payload.snapshot);
            } else if (payload.error) {
              setJobs((prev) =>
                prev.map((j) =>
                  j.jobId === jobId
                    ? {
                        ...j,
                        status: "error",
                        error: payload.error || "执行失败",
                        errorCode: payload.code ?? null,
                      }
                    : j
                )
              );
            }
          } catch {
            // ignore
          }
          closeStream(jobId);
        }
        // For transient network errors, EventSource automatically reconnects.
      });
    },
    [closeStream, handleJobCompleted, upsertJob]
  );

  const refreshJobs = useCallback(async () => {
    try {
      const res = await fetch("/api/skill-reconstruct/jobs?includePreview=1", {
        cache: "no-store",
      });
      if (!res.ok) return;
      const data = (await res.json()) as { jobs?: BackgroundReconstructJob[] };
      const list = Array.isArray(data.jobs) ? data.jobs : [];
      const dismissed = readIdSet(DISMISSED_STORAGE_KEY);
      const visible = list.filter(
        (j) => j.status === "running" || !dismissed.has(j.jobId)
      );
      setJobs(visible);

      for (const job of visible) {
        if (job.status === "running") {
          attachStream(job.jobId);
        } else {
          closeStream(job.jobId);
        }
      }
    } catch {
      // ignore offline error
    }
  }, [attachStream, closeStream]);

  // Hydrate all running & recent background jobs on page load / refresh!
  useEffect(() => {
    void refreshJobs();
    const sourcesMap = sourcesRef.current;
    return () => {
      sourcesMap.forEach((es) => es.close());
      sourcesMap.clear();
      if (toastTimerRef.current) clearTimeout(toastTimerRef.current);
    };
  }, [refreshJobs]);

  const startBackgroundJob = useCallback(
    async (
      params: StartBackgroundJobParams
    ): Promise<BackgroundReconstructJob> => {
      const prepImg = await prepareCompactUpload(params.imageDataUrl);
      const res = await fetch("/api/skill-reconstruct/jobs", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          mode: params.mode,
          target: params.target,
          title: params.title,
          figureId: params.figureId,
          figureTitle: params.figureTitle || params.title,
          figureVenue: params.figureVenue,
          thumbUrl: params.thumbUrl,
          imageBase64: prepImg.imageBase64,
          mimeType: prepImg.mimeType,
          canvasW: prepImg.canvasW,
          canvasH: prepImg.canvasH,
          slideW: prepImg.slideW,
          slideH: prepImg.slideH,
          openDesktop: params.openDesktop,
          enableVisualReview: params.enableVisualReview,
          manualPatches: params.manualPatches?.map(({ x, y, w, h, label }) => ({
            x,
            y,
            w,
            h,
            label,
          })),
          provider: params.vlmConfig.provider,
          baseUrl: params.vlmConfig.baseUrl,
          apiKey: params.vlmConfig.apiKey,
          model: params.vlmConfig.model,
        }),
      });

      const data = (await res.json().catch(() => ({}))) as {
        job?: BackgroundReconstructJob;
        error?: string;
      };
      if (!res.ok || !data.job) {
        throw new Error(data.error || `启动后台任务失败 (HTTP ${res.status})`);
      }

      upsertJob(data.job);
      attachStream(data.job.jobId);
      return data.job;
    },
    [attachStream, upsertJob]
  );

  const cancelJob = useCallback(
    async (jobId: string) => {
      closeStream(jobId);
      try {
        const res = await fetch(
          `/api/skill-reconstruct/jobs/${encodeURIComponent(jobId)}`,
          { method: "DELETE" }
        );
        if (res.ok) {
          const data = (await res.json()) as {
            action?: string;
            snapshot?: BackgroundReconstructJob;
          };
          if (data.snapshot) {
            upsertJob(data.snapshot);
          } else {
            setJobs((prev) => prev.filter((j) => j.jobId !== jobId));
          }
          pushToast("已取消后台复刻任务");
        }
      } catch {
        pushToast("取消请求发送失败，请稍后重试");
      }
    },
    [closeStream, pushToast, upsertJob]
  );

  const dismissJob = useCallback(
    async (jobId: string) => {
      addIdToStorage(DISMISSED_STORAGE_KEY, jobId);
      closeStream(jobId);
      setJobs((prev) => prev.filter((j) => j.jobId !== jobId));
      // Best-effort cleanup of finished job metadata on server
      fetch(`/api/skill-reconstruct/jobs/${encodeURIComponent(jobId)}`, {
        method: "DELETE",
      }).catch(() => {});
    },
    [closeStream]
  );

  const getJobsForFigure = useCallback(
    (figureId: string) => jobs.filter((j) => j.figureId === figureId),
    [jobs]
  );

  const requestOpenFigure = useCallback((figureId: string) => {
    if (typeof window === "undefined") return;
    window.dispatchEvent(
      new CustomEvent("scifig:open-figure", { detail: { figureId } })
    );
  }, []);

  const runningCount = useMemo(
    () => jobs.filter((j) => j.status === "running").length,
    [jobs]
  );

  const value = useMemo<ReconstructTaskContextValue>(
    () => ({
      jobs,
      runningCount,
      dockToast,
      startBackgroundJob,
      cancelJob,
      dismissJob,
      downloadJobFile: triggerJobDownload,
      refreshJobs,
      getJobsForFigure,
      requestOpenFigure,
      clearDockToast: () => setDockToast(null),
    }),
    [
      jobs,
      runningCount,
      dockToast,
      startBackgroundJob,
      cancelJob,
      dismissJob,
      refreshJobs,
      getJobsForFigure,
      requestOpenFigure,
    ]
  );

  return (
    <ReconstructTaskContext.Provider value={value}>
      {children}
    </ReconstructTaskContext.Provider>
  );
}

export function useReconstructTasks(): ReconstructTaskContextValue {
  const ctx = useContext(ReconstructTaskContext);
  if (!ctx) {
    throw new Error(
      "useReconstructTasks must be used within <ReconstructTaskProvider>"
    );
  }
  return ctx;
}
