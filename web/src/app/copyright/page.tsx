"use client";

import { Suspense, useState } from "react";
import { useSearchParams } from "next/navigation";
import { CheckCircle2, ShieldCheck } from "lucide-react";
import { useLocale } from "@/lib/i18n";

function CopyrightFormInner() {
  const { locale } = useLocale();
  const isEn = locale === "en";

  const searchParams = useSearchParams();
  const [figureId, setFigureId] = useState(searchParams.get("figureId") || "");
  const [paperUrl, setPaperUrl] = useState(searchParams.get("paperUrl") || "");
  const [requesterName, setRequesterName] = useState("");
  const [requesterEmail, setRequesterEmail] = useState("");
  const [requestType, setRequestType] = useState<
    "takedown" | "claim_open_hd" | "metadata_fix"
  >("takedown");
  const [reason, setReason] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [submitted, setSubmitted] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setSubmitting(true);
    try {
      const res = await fetch("/api/takedown", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          figure_id: figureId || null,
          paper_url: paperUrl,
          requester_name: requesterName,
          requester_email: requesterEmail,
          request_type: requestType,
          reason,
        }),
      });
      if (res.ok) {
        setSubmitted(true);
      }
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="max-w-4xl mx-auto px-4 sm:px-6 lg:px-8 py-7 space-y-6">
      <section className="relative overflow-hidden spatial-dark-stage rounded-3xl p-6 sm:p-8 text-[#1f2530] space-y-4 animate-spatial-in">
        <div
          aria-hidden="true"
          className="pointer-events-none absolute inset-x-0 -bottom-6 h-24 bg-perspective-floor opacity-45"
        />

        <div className="relative flex items-center gap-2.5">
          <ShieldCheck className="w-6 h-6 text-slate-600 shrink-0" />
          <h1 className="text-xl sm:text-2xl font-extrabold tracking-tight text-[#1e2430]">
            {isEn
              ? "Tiered Copyright Compliance, Attribution & Takedown Policy"
              : "分级版权合规声明与作者认领 / 侵权移除政策"}
          </h1>
        </div>

        <p className="relative text-xs sm:text-sm text-slate-500 leading-relaxed">
          {isEn
            ? "SciFig Gallery serves as a non-commercial educational visual reference and paper navigation index under two strict access tiers:"
            : "SciFig 科研画廊服务于学术绘图审美参考与文献导航，严格遵循以下两级内容展示准则："}
        </p>

        <div className="relative grid grid-cols-1 md:grid-cols-2 gap-4 text-xs">
          <div className="p-4 rounded-2xl bg-white/80 border border-white/95 shadow-xs space-y-1.5">
            <div className="font-bold text-[#1e2430]">
              {isEn
                ? "1. Open-Licensed Works (open_hd)"
                : "1. 开放获取许可文献（open_hd）"}
            </div>
            <p className="text-slate-600 leading-relaxed">
              {isEn
                ? "High-resolution figures are displayed exclusively for papers under permissive open licenses (CC-BY, MIT, Apache-2.0, BSD), preserving full author attribution and canonical paper links."
                : "仅针对明确采用 CC-BY、MIT、Apache-2.0 等开放协议发布的论文与仓库展示高清图表，完整保留原作者署名与原文直达链接。"}
            </p>
          </div>

          <div className="p-4 rounded-2xl bg-white/65 border border-white/85 shadow-xs space-y-1.5">
            <div className="font-bold text-[#1e2430]">
              {isEn
                ? "2. Restricted & Contest Works (restricted_preview)"
                : "2. 受版权保护文献与竞赛论文（restricted_preview）"}
            </div>
            <p className="text-slate-600 leading-relaxed">
              {isEn
                ? "For copyrighted publisher venues and math modeling contest papers, high-resolution originals are neither stored nor distributed; only low-res thumbnails, extracted color swatches, and direct links to the original source are provided."
                : "针对受出版方版权保护的文献与数模竞赛论文，本站不分发高清原图，仅提供缩略构图索引、色值统计与原文官方链接跳转。"}
            </p>
          </div>
        </div>
      </section>

      <section
        className="spatial-glass-card rounded-3xl p-6 sm:p-8 animate-spatial-in"
        style={{ animationDelay: "90ms" }}
      >
        <h2 className="text-base font-bold text-slate-900 mb-4">
          {isEn
            ? "Takedown Request & Author Open-HD Authorization Form"
            : "权利人一键移除申诉 / 论文原作者补充高清授权表单"}
        </h2>

        {submitted ? (
          <div className="p-6 rounded-xl bg-emerald-50 border border-emerald-200 flex items-center gap-3 text-sm text-emerald-900">
            <CheckCircle2 className="w-5 h-5 text-emerald-600 shrink-0" />
            <div>
              {isEn
                ? "Your request has been recorded and will be processed within 24 hours."
                : "您的请求已成功记录，核实后将在 24 小时内处理对应记录。"}
            </div>
          </div>
        ) : (
          <form onSubmit={handleSubmit} className="space-y-4 text-xs sm:text-sm">
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <label className="space-y-1">
                <span className="font-medium text-slate-700">
                  {isEn ? "Request Type" : "请求类型"}
                </span>
                <select
                  value={requestType}
                  onChange={(e) =>
                    setRequestType(
                      e.target.value as "takedown" | "claim_open_hd" | "metadata_fix"
                    )
                  }
                  className="w-full px-3 py-2 rounded-xl border border-slate-200 bg-white"
                >
                  <option value="takedown">
                    {isEn ? "Copyright Takedown Request" : "版权移除申请（Takedown Request）"}
                  </option>
                  <option value="claim_open_hd">
                    {isEn
                      ? "Author Authorization for HD Display"
                      : "我是论文/数模作者，授权展示高清原图"}
                  </option>
                  <option value="metadata_fix">
                    {isEn ? "Metadata Correction" : "勘误论文标题 / 作者 / 奖项信息"}
                  </option>
                </select>
              </label>

              <label className="space-y-1">
                <span className="font-medium text-slate-700">
                  {isEn ? "Figure ID (Optional)" : "图表 ID（选填）"}
                </span>
                <input
                  value={figureId}
                  onChange={(e) => setFigureId(e.target.value)}
                  placeholder={
                    isEn ? "Auto-filled when linked from inspector" : "从详情弹窗跳转时自动填入"
                  }
                  className="w-full px-3 py-2 rounded-xl border border-slate-200 font-mono text-xs"
                />
              </label>

              <label className="space-y-1">
                <span className="font-medium text-slate-700">
                  {isEn ? "Name / Affiliation *" : "您的姓名 / 机构 *"}
                </span>
                <input
                  required
                  value={requesterName}
                  onChange={(e) => setRequesterName(e.target.value)}
                  className="w-full px-3 py-2 rounded-xl border border-slate-200"
                />
              </label>

              <label className="space-y-1">
                <span className="font-medium text-slate-700">
                  {isEn ? "Contact Email *" : "联系邮箱 *"}
                </span>
                <input
                  required
                  type="email"
                  value={requesterEmail}
                  onChange={(e) => setRequesterEmail(e.target.value)}
                  className="w-full px-3 py-2 rounded-xl border border-slate-200"
                />
              </label>
            </div>

            <label className="block space-y-1">
              <span className="font-medium text-slate-700">
                {isEn ? "Paper URL (arXiv / DOI / Source) *" : "原文链接（arXiv / DOI / 赛事出处）*"}
              </span>
              <input
                required
                value={paperUrl}
                onChange={(e) => setPaperUrl(e.target.value)}
                placeholder="https://..."
                className="w-full px-3 py-2 rounded-xl border border-slate-200"
              />
            </label>

            <label className="block space-y-1">
              <span className="font-medium text-slate-700">
                {isEn ? "Details *" : "详细说明 *"}
              </span>
              <textarea
                required
                rows={4}
                value={reason}
                onChange={(e) => setReason(e.target.value)}
                placeholder={
                  isEn
                    ? "Describe the item to remove or provide authorization details..."
                    : "请说明需要下架的具体条目，或附上作者授权说明..."
                }
                className="w-full px-3 py-2 rounded-xl border border-slate-200"
              />
            </label>

            <button
              type="submit"
              disabled={submitting}
              className="px-5 py-2.5 rounded-xl bg-slate-900 hover:bg-slate-800 text-white font-semibold text-xs sm:text-sm disabled:opacity-50"
            >
              {submitting
                ? isEn
                  ? "Submitting..."
                  : "正在提交..."
                : isEn
                  ? "Submit Request"
                  : "提交请求"}
            </button>
          </form>
        )}
      </section>
    </div>
  );
}

export default function CopyrightPage() {
  return (
    <Suspense fallback={<div className="p-10 text-center text-xs text-slate-500">Loading...</div>}>
      <CopyrightFormInner />
    </Suspense>
  );
}
