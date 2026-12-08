"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import {
  AlertTriangle,
  ArrowDownToLine,
  CheckCircle2,
  ExternalLink,
  Loader2,
  RefreshCw,
  RotateCw,
  X,
} from "lucide-react";
import { useLocale } from "@/lib/i18n";
import { GITHUB_REPO_URL } from "@/lib/site-links";

interface CommitInfo {
  hash: string;
  shortHash: string;
  date: string;
  message: string;
}

interface UpdateCheckResponse {
  isLocal: boolean;
  mode: "git" | "zip";
  runtimeMode: "development" | "production";
  branch: string;
  repoUrl: string;
  currentCommit: CommitInfo | null;
  latestCommit: CommitInfo | null;
  hasUpdate: boolean;
  behindCount: number;
  commits: CommitInfo[];
  hasLocalChanges: boolean;
  needsRestart: boolean;
  warning?: string;
  error?: string;
}

interface UpdateStep {
  label: string;
  status: "ok" | "skipped" | "warn" | "error";
  detail: string;
}

interface UpdateRunResponse {
  ok: boolean;
  mode?: "git" | "zip";
  runtimeMode?: "development" | "production";
  updated?: boolean;
  changedCount?: number;
  currentCommit?: CommitInfo | null;
  needsRestart?: boolean;
  steps?: UpdateStep[];
  error?: string;
}

function formatShortDate(iso: string): string {
  if (!iso) return "";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "";
  const m = String(d.getMonth() + 1).padStart(2, "0");
  const day = String(d.getDate()).padStart(2, "0");
  const hh = String(d.getHours()).padStart(2, "0");
  const mm = String(d.getMinutes()).padStart(2, "0");
  return `${m}-${day} ${hh}:${mm}`;
}

export function UpdateButton() {
  const { locale } = useLocale();
  const isEn = locale === "en";

  const [open, setOpen] = useState(false);
  const [status, setStatus] = useState<UpdateCheckResponse | null>(null);
  const [checking, setChecking] = useState(false);
  const [updating, setUpdating] = useState(false);
  const [result, setResult] = useState<UpdateRunResponse | null>(null);

  const containerRef = useRef<HTMLDivElement>(null);

  const checkUpdates = useCallback(async (force = false) => {
    const cacheKey = "scifig_update_check_v1";
    if (!force) {
      try {
        const raw = window.sessionStorage.getItem(cacheKey);
        if (raw) {
          const parsed = JSON.parse(raw) as {
            data?: UpdateCheckResponse;
            ts?: number;
          };
          if (
            parsed.data &&
            typeof parsed.ts === "number" &&
            Date.now() - parsed.ts < 10 * 60 * 1000
          ) {
            setStatus(parsed.data);
            return;
          }
        }
      } catch {
        // ignore storage errors
      }
    }

    setChecking(true);
    try {
      const url = force ? "/api/self-update?force=1" : "/api/self-update";
      const res = await fetch(url, { cache: "no-store" });
      if (res.ok) {
        const data = (await res.json()) as UpdateCheckResponse;
        setStatus(data);
        try {
          window.sessionStorage.setItem(
            cacheKey,
            JSON.stringify({ data, ts: Date.now() })
          );
        } catch {
          // ignore
        }
      }
    } catch {
      // Ignore silent background check failures
    } finally {
      setChecking(false);
    }
  }, []);

  // Silent deferred check (after first paint, cached 10m in sessionStorage)
  useEffect(() => {
    const timer = window.setTimeout(() => {
      void checkUpdates(false);
    }, 800);
    return () => window.clearTimeout(timer);
  }, [checkUpdates]);

  // Close popover on outside click or Escape
  useEffect(() => {
    if (!open) return;
    const onPointerDown = (e: MouseEvent) => {
      if (
        containerRef.current &&
        !containerRef.current.contains(e.target as Node)
      ) {
        setOpen(false);
      }
    };
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") setOpen(false);
    };
    document.addEventListener("mousedown", onPointerDown);
    document.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("mousedown", onPointerDown);
      document.removeEventListener("keydown", onKeyDown);
    };
  }, [open]);

  const handleRunUpdate = async () => {
    if (updating) return;
    setUpdating(true);
    setResult(null);
    try {
      const res = await fetch("/api/self-update", { method: "POST" });
      const data = (await res.json()) as UpdateRunResponse;
      setResult(data);
      if (data.ok) {
        await checkUpdates(true);
      }
    } catch (err) {
      setResult({
        ok: false,
        error: err instanceof Error ? err.message : "网络请求失败",
      });
    } finally {
      setUpdating(false);
    }
  };

  // Hide completely when deployed on a public non-local server
  if (status && !status.isLocal) {
    return null;
  }

  const hasUpdate = Boolean(status?.hasUpdate);
  const needsRestart = Boolean(result?.needsRestart || status?.needsRestart);

  return (
    <div ref={containerRef} className="relative inline-flex shrink-0">
      <button
        type="button"
        onClick={() => {
          const next = !open;
          setOpen(next);
          if (next && !updating && !status) {
            void checkUpdates(false);
          }
        }}
        title={
          isEn
            ? "Check & apply one-click update from GitHub"
            : "检查并一键更新到 GitHub 最新版本"
        }
        className={`group relative inline-flex items-center gap-1.5 px-2.5 sm:px-3 py-1.5 rounded-2xl border text-xs sm:text-[13px] font-semibold whitespace-nowrap transition-all duration-200 ${
          hasUpdate
            ? "bg-gradient-to-b from-emerald-50 to-emerald-100/90 hover:from-emerald-100 hover:to-emerald-200/80 border-emerald-300/85 text-emerald-900 shadow-[0_6px_14px_-8px_rgba(16,185,129,0.4),inset_0_1px_0_rgba(255,255,255,0.95)]"
            : "bg-gradient-to-b from-white to-[#f2f0ea] hover:from-white hover:to-[#eae7df] border-white/90 text-[#2c2f36] shadow-[0_6px_14px_-8px_rgba(34,32,28,0.22),inset_0_1px_0_rgba(255,255,255,1)]"
        } hover:-translate-y-[1px]`}
      >
        {updating || checking ? (
          <Loader2 className="w-3.5 h-3.5 animate-spin text-emerald-600 shrink-0" />
        ) : hasUpdate ? (
          <ArrowDownToLine className="w-3.5 h-3.5 text-emerald-600 shrink-0" />
        ) : (
          <RefreshCw className="w-3.5 h-3.5 text-slate-600 group-hover:rotate-45 transition-transform duration-200 shrink-0" />
        )}
        <span className="hidden lg:inline">
          {hasUpdate
            ? isEn
              ? "Update Ready"
              : "有新版本"
            : isEn
              ? "Update"
              : "一键更新"}
        </span>
        {hasUpdate && (
          <span className="flex h-2 w-2 relative shrink-0">
            <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-emerald-400 opacity-75" />
            <span className="relative inline-flex rounded-full h-2 w-2 bg-emerald-500" />
          </span>
        )}
      </button>

      {open && (
        <div className="absolute right-0 top-full mt-2.5 w-[340px] sm:w-[380px] max-w-[calc(100vw-24px)] rounded-2xl bg-[#fbfaf7]/95 backdrop-blur-2xl border border-white/90 shadow-[0_24px_48px_-16px_rgba(28,25,23,0.26),0_0_0_1px_rgba(120,113,108,0.12)] p-4 z-50 text-left">
          {/* Header */}
          <div className="flex items-start justify-between gap-2 pb-3 border-b border-stone-200/80">
            <div>
              <div className="flex items-center gap-2">
                <h3 className="text-sm font-bold text-[#222428]">
                  {isEn ? "One-Click Update" : "一键更新"}
                </h3>
                {status && (
                  <span className="px-1.5 py-0.5 rounded-md bg-stone-200/80 text-stone-700 text-[10px] font-semibold uppercase tracking-wide">
                    {status.mode === "git" ? "Git" : "ZIP"}
                  </span>
                )}
              </div>
              <p className="text-[11px] text-slate-500 mt-0.5">
                {status?.currentCommit
                  ? `${isEn ? "Current" : "当前版本"}: ${status.currentCommit.shortHash}${
                      status.currentCommit.date
                        ? ` · ${formatShortDate(status.currentCommit.date)}`
                        : ""
                    }`
                  : isEn
                    ? "Sync latest features directly from GitHub"
                    : "直接从 GitHub 拉取最新功能，无需重新下载安装"}
              </p>
            </div>
            <button
              type="button"
              onClick={() => setOpen(false)}
              className="p-1 rounded-lg text-slate-400 hover:text-slate-700 hover:bg-stone-200/60 transition-colors"
              aria-label="Close"
            >
              <X className="w-4 h-4" />
            </button>
          </div>

          {/* Body */}
          <div className="py-3 space-y-3">
            {checking && !status && (
              <div className="flex items-center gap-2 text-xs text-slate-600 py-2">
                <Loader2 className="w-4 h-4 animate-spin text-slate-500" />
                <span>
                  {isEn ? "Checking GitHub for updates..." : "正在检查 GitHub 最新版本..."}
                </span>
              </div>
            )}

            {status?.error && (
              <div className="flex items-start gap-2 p-2.5 rounded-xl bg-amber-50/90 border border-amber-200/80 text-xs text-amber-900">
                <AlertTriangle className="w-4 h-4 text-amber-600 shrink-0 mt-0.5" />
                <span>{status.error}</span>
              </div>
            )}

            {status && !status.error && !hasUpdate && !result && (
              <div className="flex items-center gap-2 p-2.5 rounded-xl bg-emerald-50/80 border border-emerald-200/70 text-xs text-emerald-900">
                <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0" />
                <span>
                  {isEn
                    ? "You are already on the latest version."
                    : "当前已是最新版本，无需更新。"}
                </span>
              </div>
            )}

            {status && hasUpdate && (
              <div className="space-y-2">
                <div className="flex items-center justify-between text-xs">
                  <span className="font-semibold text-emerald-800">
                    {isEn
                      ? `${status.behindCount || status.commits.length} new update(s) available`
                      : `发现 ${status.behindCount || status.commits.length} 个新提交`}
                  </span>
                  {status.latestCommit && (
                    <span className="font-mono text-[11px] text-slate-500">
                      → {status.latestCommit.shortHash}
                    </span>
                  )}
                </div>

                {status.commits.length > 0 && (
                  <ul className="max-h-36 overflow-y-auto space-y-1.5 pr-1">
                    {status.commits.map((c) => (
                      <li
                        key={c.hash}
                        className="text-[11px] leading-snug p-2 rounded-xl bg-white/90 border border-stone-200/75"
                      >
                        <div className="flex items-center justify-between gap-2 text-slate-400 font-mono text-[10px] mb-0.5">
                          <span>{c.shortHash}</span>
                          <span>{formatShortDate(c.date)}</span>
                        </div>
                        <p className="text-slate-700 line-clamp-2">{c.message}</p>
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            )}

            {status?.hasLocalChanges && !result && (
              <p className="text-[11px] text-slate-500 bg-stone-100/80 rounded-lg px-2.5 py-1.5">
                {isEn
                  ? "Local edits detected — they will be safely stashed before updating."
                  : "检测到本地有修改，更新时会自动暂存保护，不会丢失数据。"}
              </p>
            )}

            {/* Execution steps log */}
            {result && (
              <div className="space-y-2">
                <div
                  className={`flex items-start gap-2 p-2.5 rounded-xl border text-xs ${
                    result.ok
                      ? "bg-emerald-50/90 border-emerald-200/80 text-emerald-900"
                      : "bg-rose-50/90 border-rose-200/80 text-rose-900"
                  }`}
                >
                  {result.ok ? (
                    <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0 mt-0.5" />
                  ) : (
                    <AlertTriangle className="w-4 h-4 text-rose-600 shrink-0 mt-0.5" />
                  )}
                  <div className="space-y-0.5">
                    <div className="font-semibold">
                      {result.ok
                        ? result.updated
                          ? isEn
                            ? "Update applied successfully!"
                            : "一键更新已完成！"
                          : isEn
                            ? "Already up to date"
                            : "代码已是最新"
                        : isEn
                          ? "Update failed"
                          : "更新未能完成"}
                    </div>
                    {result.error && <p className="text-[11px]">{result.error}</p>}
                  </div>
                </div>

                {result.steps && result.steps.length > 0 && (
                  <ul className="space-y-1 max-h-36 overflow-y-auto pr-1">
                    {result.steps.map((s, idx) => (
                      <li
                        key={`${s.label}-${idx}`}
                        className="text-[11px] flex items-start gap-1.5 text-slate-600"
                      >
                        <span className="shrink-0 mt-0.5">
                          {s.status === "ok"
                            ? "✅"
                            : s.status === "warn"
                              ? "⚠️"
                              : s.status === "error"
                                ? "❌"
                                : "·"}
                        </span>
                        <span>
                          <strong className="text-slate-800 font-semibold">
                            {s.label}：
                          </strong>
                          {s.detail}
                        </span>
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            )}

            {needsRestart && (
              <div className="p-2.5 rounded-xl bg-amber-50/90 border border-amber-200/80 text-[11px] text-amber-900 leading-relaxed">
                {isEn
                  ? "Production build needs restart: close the terminal window and re-run start script — it will automatically rebuild and launch the new version."
                  : "当前为生产模式运行：关闭启动黑框后重新双击「一键启动.bat」，脚本会自动重新构建并加载最新版本。"}
              </div>
            )}
          </div>

          {/* Actions */}
          <div className="pt-2.5 border-t border-stone-200/80 flex items-center justify-between gap-2">
            <a
              href={status?.repoUrl || GITHUB_REPO_URL}
              target="_blank"
              rel="noopener noreferrer"
              className="inline-flex items-center gap-1 text-[11px] text-slate-500 hover:text-slate-900 transition-colors"
            >
              <span>{isEn ? "View Repo" : "查看更新日志"}</span>
              <ExternalLink className="w-3 h-3" />
            </a>

            <div className="flex items-center gap-1.5">
              <button
                type="button"
                disabled={checking || updating}
                onClick={() => void checkUpdates(true)}
                className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-xl bg-stone-200/75 hover:bg-stone-200 text-slate-700 text-xs font-semibold disabled:opacity-50 transition-colors"
              >
                <RotateCw className={`w-3 h-3 ${checking ? "animate-spin" : ""}`} />
                <span>{isEn ? "Check" : "检查"}</span>
              </button>

              {result?.ok && result.updated && !needsRestart ? (
                <button
                  type="button"
                  onClick={() => window.location.reload()}
                  className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-semibold shadow-sm transition-colors"
                >
                  <RefreshCw className="w-3.5 h-3.5" />
                  <span>{isEn ? "Reload Now" : "立即刷新生效"}</span>
                </button>
              ) : (
                <button
                  type="button"
                  disabled={updating || checking}
                  onClick={() => void handleRunUpdate()}
                  className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-gradient-to-b from-[#3d4047] to-[#26282d] hover:from-[#494d55] hover:to-[#1f2125] text-white text-xs font-semibold shadow-sm disabled:opacity-50 transition-all"
                >
                  {updating ? (
                    <Loader2 className="w-3.5 h-3.5 animate-spin" />
                  ) : (
                    <ArrowDownToLine className="w-3.5 h-3.5" />
                  )}
                  <span>
                    {updating
                      ? isEn
                        ? "Updating..."
                        : "更新中..."
                      : isEn
                        ? "Update Now"
                        : "立即一键更新"}
                  </span>
                </button>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
