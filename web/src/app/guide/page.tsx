"use client";

import { useState } from "react";
import { Check, Copy, FileText, Globe, Sparkles, UploadCloud } from "lucide-react";
import { useLocale } from "@/lib/i18n";

export default function GuidePage() {
  const { locale } = useLocale();
  const isEn = locale === "en";

  const [pdfDir, setPdfDir] = useState("./pdfs/mcm2025");
  const [venue, setVenue] = useState("MCM/ICM (美赛)");
  const [year, setYear] = useState("2025");
  const [award, setAward] = useState("O-Prize");
  const [arxivQuery, setArxivQuery] = useState(
    "cat:cs.CV AND (ti:framework OR ti:architecture)"
  );
  const [ghRepo, setGhRepo] = useState("thuml/iTransformer");
  const [ghVenue, setGhVenue] = useState("ICLR");
  const [outputTarget, setOutputTarget] = useState<"local" | "both">("local");
  const [copiedId, setCopiedId] = useState<string | null>(null);

  const copyCmd = async (id: string, cmd: string) => {
    await navigator.clipboard.writeText(cmd);
    setCopiedId(id);
    setTimeout(() => setCopiedId(null), 1600);
  };

  const pdfCmd = `cd pipeline
python -m figpipe.cli ingest-pdf --input "${pdfDir}" --category math_modeling --venue "${venue}" --year ${year} --award "${award}" --output ${outputTarget}`;

  const arxivCmd = `cd pipeline
python -m figpipe.cli ingest-arxiv --query "${arxivQuery}" --max-papers 10 --output ${outputTarget}`;

  const ghCmd = `cd pipeline
python -m figpipe.cli ingest-github --repo "${ghRepo}" --category conference --venue "${ghVenue}" --year 2024 --output ${outputTarget}`;

  const syncCmd = `cd pipeline
python -m figpipe.cli sync-cloud`;

  return (
    <div className="max-w-5xl mx-auto px-4 sm:px-6 lg:px-8 py-7 space-y-6">
      {/* 3D Sculptural Ceramic Header */}
      <section className="relative overflow-hidden spatial-dark-stage rounded-3xl p-6 sm:p-8 text-[#1f2530] space-y-2.5 animate-spatial-in">
        <div
          aria-hidden="true"
          className="pointer-events-none absolute inset-x-0 -bottom-6 h-24 bg-perspective-floor opacity-45"
        />

        <h1 className="relative text-xl sm:text-2xl font-extrabold tracking-tight text-[#1e2430]">
          {isEn
            ? "Offline Ingestion, Lossless PDF Cropping & VLM Tagging CLI"
            : "离线采集、PDF 无损切图与云端多模态打标命令生成器"}
        </h1>
        <p className="relative text-xs sm:text-sm text-slate-500 leading-relaxed">
          {isEn ? (
            <>
              Heavy processing (LaTeX source extraction, 300-DPI vector PDF cropping, CIE LAB 5-color clustering, and VLM tagging) runs offline via{" "}
              <code className="font-mono text-xs bg-white/80 border border-slate-200/80 text-slate-700 px-1.5 py-0.5 rounded">pipeline/</code>{" "}
              and syncs to Cloudflare R2 &amp; Supabase.
            </>
          ) : (
            <>
              重度计算（LaTeX 原图提取、PyMuPDF 300DPI 切图、CIE LAB 5 色提取与多模态打标）通过仓库内的{" "}
              <code className="font-mono text-xs bg-white/80 border border-slate-200/80 text-slate-700 px-1.5 py-0.5 rounded">pipeline/</code>{" "}
              脚本离线执行，随后同步至 Cloudflare R2 与 Supabase。
            </>
          )}
        </p>
      </section>

      {/* Step 1: Cloud Multimodal API Config */}
      <section
        className="spatial-glass-card spatial-glass-card-hover rounded-3xl p-6 space-y-3 animate-spatial-in"
        style={{ animationDelay: "70ms" }}
      >
        <h2 className="text-base font-bold text-slate-900 flex items-center gap-2">
          <Sparkles className="w-4 h-4 text-amber-500" />
          {isEn
            ? "1. Configure Cloud Multimodal API (Qwen-VL / Gemini / OpenAI)"
            : "1. 配置云端多模态 API（支持 Qwen-VL / Gemini / OpenAI）"}
        </h2>
        <p className="text-xs text-slate-600">
          {isEn ? (
            <>
              Copy <code className="font-mono bg-slate-100 px-1 rounded">pipeline/.env.example</code> to{" "}
              <code className="font-mono bg-slate-100 px-1 rounded">pipeline/.env</code> and set your API key:
            </>
          ) : (
            <>
              复制 <code className="font-mono bg-slate-100 px-1 rounded">pipeline/.env.example</code> 为{" "}
              <code className="font-mono bg-slate-100 px-1 rounded">pipeline/.env</code>，填入任意多模态模型密钥：
            </>
          )}
        </p>
        <pre className="p-4 rounded-xl bg-slate-950 text-slate-200 text-xs font-mono overflow-x-auto leading-relaxed">
{`VLM_PROVIDER=openai_compatible
VLM_BASE_URL=https://dashscope.aliyuncs.com/compatible-mode/v1
VLM_API_KEY=sk-xxxxxxxxxxxxxxxxxxxx
VLM_MODEL=qwen-vl-max-latest

# Or Google Gemini Flash:
# VLM_PROVIDER=gemini
# GEMINI_API_KEY=AIzaSyxxxxxxxxxxxxxxxxxx
# VLM_MODEL=gemini-2.5-flash`}
        </pre>
      </section>

      {/* Step 2: Interactive Command Generator */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
        <section
          className="spatial-glass-card spatial-glass-card-hover rounded-3xl p-6 space-y-4 flex flex-col animate-spatial-in"
          style={{ animationDelay: "130ms" }}
        >
          <h2 className="text-base font-bold text-slate-900 flex items-center gap-2">
            <FileText className="w-4 h-4 text-indigo-600" />
            {isEn ? "Batch Ingest Local PDF Folder" : "批量导入数模 / 期刊 PDF 文件夹"}
          </h2>

          <div className="grid grid-cols-2 gap-3 text-xs">
            <label className="col-span-2 space-y-1">
              <span className="text-slate-500 font-medium">
                {isEn ? "PDF Directory" : "PDF 文件夹路径"}
              </span>
              <input
                value={pdfDir}
                onChange={(e) => setPdfDir(e.target.value)}
                className="w-full px-3 py-1.5 rounded-lg border border-slate-200 font-mono"
              />
            </label>
            <label className="space-y-1">
              <span className="text-slate-500 font-medium">
                {isEn ? "Contest / Journal" : "赛事 / 期刊名称"}
              </span>
              <input
                value={venue}
                onChange={(e) => setVenue(e.target.value)}
                className="w-full px-3 py-1.5 rounded-lg border border-slate-200"
              />
            </label>
            <label className="space-y-1">
              <span className="text-slate-500 font-medium">
                {isEn ? "Year & Award" : "年份与奖项标签"}
              </span>
              <div className="flex gap-1.5">
                <input
                  value={year}
                  onChange={(e) => setYear(e.target.value)}
                  className="w-20 px-2.5 py-1.5 rounded-lg border border-slate-200"
                />
                <input
                  value={award}
                  onChange={(e) => setAward(e.target.value)}
                  className="flex-1 px-2.5 py-1.5 rounded-lg border border-slate-200"
                />
              </div>
            </label>
          </div>

          <div className="mt-auto rounded-xl bg-slate-950 p-3.5 text-xs font-mono text-slate-200 space-y-2">
            <div className="flex justify-between items-center text-[11px] text-slate-400">
              <span>PowerShell / Bash</span>
              <button
                type="button"
                onClick={() => copyCmd("pdf", pdfCmd)}
                className="inline-flex items-center gap-1 text-emerald-400 hover:text-emerald-300"
              >
                {copiedId === "pdf" ? <Check className="w-3.5 h-3.5" /> : <Copy className="w-3.5 h-3.5" />}
                {isEn ? "Copy" : "复制命令"}
              </button>
            </div>
            <pre className="whitespace-pre-wrap break-all">{pdfCmd}</pre>
          </div>
        </section>

        <section
          className="spatial-glass-card spatial-glass-card-hover rounded-3xl p-6 space-y-4 flex flex-col animate-spatial-in"
          style={{ animationDelay: "180ms" }}
        >
          <h2 className="text-base font-bold text-slate-900 flex items-center gap-2">
            <Globe className="w-4 h-4 text-indigo-600" />
            {isEn ? "Fetch Lossless Figures from arXiv" : "从 arXiv 自动拉取顶会无损原图"}
          </h2>

          <div className="space-y-3 text-xs">
            <label className="block space-y-1">
              <span className="text-slate-500 font-medium">
                {isEn ? "arXiv Search Query" : "arXiv 检索式（自动校验 CC-BY 协议）"}
              </span>
              <input
                value={arxivQuery}
                onChange={(e) => setArxivQuery(e.target.value)}
                className="w-full px-3 py-1.5 rounded-lg border border-slate-200 font-mono"
              />
            </label>
            <label className="block space-y-1">
              <span className="text-slate-500 font-medium">
                {isEn ? "Output Target" : "输出目标模式"}
              </span>
              <select
                value={outputTarget}
                onChange={(e) => setOutputTarget(e.target.value as "local" | "both")}
                className="w-full px-3 py-1.5 rounded-lg border border-slate-200 bg-white"
              >
                <option value="local">
                  {isEn
                    ? "Local seed catalog (web/public/seed)"
                    : "写入本地种子库预览 (web/public/seed)"}
                </option>
                <option value="both">
                  {isEn
                    ? "Local + Upload to Cloudflare R2 & Supabase"
                    : "同时写入本地 + 上传 Cloudflare R2 与 Supabase"}
                </option>
              </select>
            </label>
          </div>

          <div className="mt-auto rounded-xl bg-slate-950 p-3.5 text-xs font-mono text-slate-200 space-y-2">
            <div className="flex justify-between items-center text-[11px] text-slate-400">
              <span>PowerShell / Bash</span>
              <button
                type="button"
                onClick={() => copyCmd("arxiv", arxivCmd)}
                className="inline-flex items-center gap-1 text-emerald-400 hover:text-emerald-300"
              >
                {copiedId === "arxiv" ? <Check className="w-3.5 h-3.5" /> : <Copy className="w-3.5 h-3.5" />}
                {isEn ? "Copy" : "复制命令"}
              </button>
            </div>
            <pre className="whitespace-pre-wrap break-all">{arxivCmd}</pre>
          </div>
        </section>
      </div>

      {/* GitHub Direct Ingest */}
      <section
        className="spatial-glass-card spatial-glass-card-hover rounded-3xl p-6 space-y-4 animate-spatial-in"
        style={{ animationDelay: "220ms" }}
      >
        <h2 className="text-base font-bold text-slate-900 flex items-center gap-2">
          <Globe className="w-4 h-4 text-slate-900" />
          {isEn
            ? "Ingest Figures & Paper Links from GitHub Repositories"
            : "从 GitHub 官方仓库直接抓取架构图与论文链接"}
        </h2>
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 text-xs">
          <label className="sm:col-span-2 space-y-1">
            <span className="text-slate-500 font-medium">
              {isEn ? "GitHub Repository (owner/repo)" : "GitHub 仓库（owner/repo）"}
            </span>
            <input
              value={ghRepo}
              onChange={(e) => setGhRepo(e.target.value)}
              className="w-full px-3 py-1.5 rounded-lg border border-slate-200 font-mono"
            />
          </label>
          <label className="space-y-1">
            <span className="text-slate-500 font-medium">
              {isEn ? "Published Venue" : "发表顶会 / 顶刊"}
            </span>
            <input
              value={ghVenue}
              onChange={(e) => setGhVenue(e.target.value)}
              className="w-full px-3 py-1.5 rounded-lg border border-slate-200"
            />
          </label>
        </div>
        <div className="rounded-xl bg-slate-950 p-3.5 text-xs font-mono text-slate-200 space-y-2">
          <div className="flex justify-between items-center text-[11px] text-slate-400">
            <span>
              {isEn
                ? "Auto-detects LICENSE & extracts arXiv / DOI links"
                : "自动识别 LICENSE 协议并提取 README 中的 arXiv / DOI 论文链接"}
            </span>
            <button
              type="button"
              onClick={() => copyCmd("gh", ghCmd)}
              className="inline-flex items-center gap-1 text-emerald-400 hover:text-emerald-300"
            >
              {copiedId === "gh" ? <Check className="w-3.5 h-3.5" /> : <Copy className="w-3.5 h-3.5" />}
              {isEn ? "Copy" : "复制命令"}
            </button>
          </div>
          <pre className="whitespace-pre-wrap break-all">{ghCmd}</pre>
        </div>
      </section>

      {/* Cloud Sync */}
      <section
        className="spatial-glass-card spatial-glass-card-hover rounded-3xl p-6 flex flex-col sm:flex-row sm:items-center justify-between gap-4 animate-spatial-in"
        style={{ animationDelay: "260ms" }}
      >
        <div className="space-y-1">
          <h2 className="text-sm font-bold text-slate-900 flex items-center gap-2">
            <UploadCloud className="w-4 h-4 text-emerald-600" />
            {isEn ? "One-Click Cloud Sync" : "本地审核满意后，一键全量同步上云"}
          </h2>
          <p className="text-xs text-slate-500">
            {isEn
              ? "Uploads curated thumbnails, CC-BY HD images, and palette metadata to Cloudflare R2 & Supabase."
              : "将本地筛选好的全部缩略图、CC-BY 高清图及配色标签批量上传至 Cloudflare R2 并同步至 Supabase。"}
          </p>
        </div>
        <button
          type="button"
          onClick={() => copyCmd("sync", syncCmd)}
          className="inline-flex items-center gap-2 px-4 py-2.5 rounded-xl bg-slate-900 text-white text-xs font-mono hover:bg-slate-800 shrink-0"
        >
          <span>python -m figpipe.cli sync-cloud</span>
          {copiedId === "sync" ? <Check className="w-4 h-4 text-emerald-400" /> : <Copy className="w-4 h-4" />}
        </button>
      </section>
    </div>
  );
}
