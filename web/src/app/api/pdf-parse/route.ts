import { NextResponse } from "next/server";
import fs from "node:fs/promises";
import os from "node:os";
import path from "node:path";
import { runPythonArgs } from "@/lib/python-runner";

export const runtime = "nodejs";

const PY_EXTRACT_SCRIPT = `
import base64, io, json, re, sys
try:
    import pymupdf as fitz
except ImportError:
    import fitz

pdf_path = sys.argv[1]
doc = fitz.open(pdf_path)

# 1. Extract clean title from Page 1 largest font
title = (doc.metadata or {}).get("title") or ""
if len(doc) > 0:
    best_t, best_sz = "", 0.0
    for b in doc[0].get_text("dict").get("blocks", []):
        for ln in b.get("lines", []):
            txt = "".join(sp.get("text", "") for sp in ln.get("spans", [])).strip()
            if len(txt) < 6:
                continue
            low = txt.lower()
            if any(k in low for k in ("summary", "team control", "problem chosen", "arxiv:", "preprint", "abstract")) and len(txt) < 30:
                continue
            sz = max((float(sp.get("size", 0)) for sp in ln.get("spans", [])), default=0.0)
            if sz > best_sz + 0.6:
                best_sz = sz
                best_t = txt
            elif abs(sz - best_sz) <= 0.6 and best_sz >= 11.5:
                best_t = (best_t + " " + txt).strip()
    if len(best_t) >= 8:
        title = " ".join(best_t.split())

# 2. Extract clean full-paper text including Methodology, Tables & Experimental Results (stop at References)
LINE_NUM_RE = re.compile(r"(?m)^\\s*\\d{3,4}\\s*$")
HEADER_NOISE_RE = re.compile(r"(?mi)^\\s*(?:Anonymous authors|Paper under double-blind review|Under review as a conference paper).*$")

chunks = []
total_chars = 0
for pi in range(min(18, len(doc))):
    ptxt = doc[pi].get_text("text")
    ptxt = LINE_NUM_RE.sub("", ptxt)
    ptxt = HEADER_NOISE_RE.sub("", ptxt)
    ptxt = re.sub(r"\\n{3,}", "\\n\\n", ptxt)
    # Stop if we hit standalone References bibliography section after page 4
    if pi >= 4 and re.search(r"(?m)^\\s*(?:References|REFERENCES|Bibliography|参考文献)\\s*$", ptxt):
        ptxt = re.split(r"(?m)^\\s*(?:References|REFERENCES|Bibliography|参考文献)\\s*$", ptxt)[0]
        chunks.append(ptxt.strip())
        break
    chunks.append(ptxt.strip())
    total_chars += len(ptxt)
    if total_chars >= 28000:
        break

full_text = "\\n\\n".join(c for c in chunks if c)[:28000]

# 3. Extract candidate figures (both Method diagrams & Experimental Result plots/visualizations)
CAP_RE = re.compile(r"^\\s*(fig(?:ure|\\.)?\\s*\\d+[a-z]?|图\\s*\\d+(?:[\\.\\-]\\d+)?)\\s*[:：\\.．\\-\\s]", re.I)
LAB_RE = re.compile(r"^\\s*(fig(?:ure|\\.)?\\s*\\d+[a-z]?|图\\s*\\d+(?:[\\.\\-]\\d+)?)", re.I)
RESULT_KW_RE = re.compile(r"result|rollout|error|horizon|compar|ablat|accurac|perform|trajector|evaluat|vis|qualitative|quantitative|benchmark|loss|curve|实验|对比|结果|误差|消融|预测", re.I)

def merge_rects(rects, gap=22.0):
    merged = [fitz.Rect(r.x0 - 1.5, r.y0 - 1.5, r.x1 + 1.5, r.y1 + 1.5) for r in rects if r.width > 3 or r.height > 3]
    changed = True
    while changed:
        changed = False
        nxt = []
        used = [False] * len(merged)
        for i in range(len(merged)):
            if used[i]: continue
            cur = fitz.Rect(merged[i])
            exp = fitz.Rect(cur.x0 - gap, cur.y0 - gap, cur.x1 + gap, cur.y1 + gap)
            for j in range(i + 1, len(merged)):
                if not used[j] and exp.intersects(merged[j]):
                    cur.include_rect(merged[j])
                    exp = fitz.Rect(cur.x0 - gap, cur.y0 - gap, cur.x1 + gap, cur.y1 + gap)
                    used[j] = True
                    changed = True
            nxt.append(cur)
        merged = nxt
    return merged

figures = []
for pi in range(min(16, len(doc))):
    if len(figures) >= 12:
        break
    pg = doc[pi]
    pr = pg.rect
    caps = []
    for blk in pg.get_text("blocks"):
        x0, y0, x1, y1, btxt = blk[0], blk[1], blk[2], blk[3], " ".join(str(blk[4]).split())
        if CAP_RE.match(btxt):
            m = LAB_RE.match(btxt)
            lab = m.group(1).strip() if m else f"Page {pi+1} Fig"
            caps.append((fitz.Rect(x0, y0, x1, y1), lab, btxt))

    vis = []
    for inf in pg.get_image_info(hashes=False):
        r = fitz.Rect(inf["bbox"])
        if r.width >= 20 and r.height >= 20 and not (r.width > pr.width * 0.94 and r.height > pr.height * 0.92):
            vis.append(r)
    for dr in pg.get_drawings():
        r = fitz.Rect(dr["rect"])
        if (r.width >= 4 or r.height >= 4) and not (r.width > pr.width * 0.93 and r.height > pr.height * 0.92):
            vis.append(r)

    clustered = merge_rects(vis, gap=24.0)
    caps.sort(key=lambda c: c[0].y0)
    page_added = 0

    for idx, (crect, lab, ctxt) in enumerate(caps):
        prev_bot = caps[idx - 1][0].y1 if idx > 0 else pr.y0
        band = [vr for vr in clustered if (vr.width >= 35 or vr.height >= 35) and vr.y0 >= prev_bot - 8 and -35 <= (crect.y0 - vr.y1) <= 185]
        if not band:
            continue
        br = fitz.Rect(band[0])
        for mr in band[1:]:
            br.include_rect(mr)
        if br.width < pr.width * 0.24 or br.height < 55:
            continue
        pad = fitz.Rect(max(pr.x0, br.x0 - 8), max(pr.y0, br.y0 - 8), min(pr.x1, br.x1 + 8), min(crect.y0 - 2, br.y1 + 6))
        if pad.width < 90 or pad.height < 60:
            continue
        pix = pg.get_pixmap(clip=pad, dpi=200, alpha=False)
        png_bytes = pix.tobytes("jpeg", jpg_quality=92)
        is_res = bool(RESULT_KW_RE.search(ctxt)) or pi >= 4
        figures.append({
            "id": f"p{pi+1}_f{idx+1}",
            "page": pi + 1,
            "label": lab,
            "caption": ctxt[:240],
            "kind": "result" if is_res else "diagram",
            "width": pix.width,
            "height": pix.height,
            "dataUrl": "data:image/jpeg;base64," + base64.b64encode(png_bytes).decode("ascii"),
        })
        page_added += 1
        if len(figures) >= 12:
            break

    # Fallback for large standalone embedded diagram/result images if no caption matched on this page
    if page_added == 0 and pi <= 9:
        for im_i, inf in enumerate(pg.get_image_info(hashes=False)):
            r = fitz.Rect(inf["bbox"])
            if r.width >= pr.width * 0.38 and 70 <= r.height <= pr.height * 0.85:
                pad = fitz.Rect(max(pr.x0, r.x0 - 4), max(pr.y0, r.y0 - 4), min(pr.x1, r.x1 + 4), min(pr.y1, r.y1 + 4))
                pix = pg.get_pixmap(clip=pad, dpi=200, alpha=False)
                png_bytes = pix.tobytes("jpeg", jpg_quality=92)
                figures.append({
                    "id": f"p{pi+1}_emb{im_i+1}",
                    "page": pi + 1,
                    "label": f"P.{pi+1} Fig",
                    "caption": f"Extracted from Page {pi+1}",
                    "kind": "result" if pi >= 4 else "diagram",
                    "width": pix.width,
                    "height": pix.height,
                    "dataUrl": "data:image/jpeg;base64," + base64.b64encode(png_bytes).decode("ascii"),
                })
                if len(figures) >= 12:
                    break

page_count = len(doc)
doc.close()
sys.stdout.buffer.write(json.dumps({
    "title": title,
    "pageCount": page_count,
    "extractedText": full_text,
    "figures": figures,
}, ensure_ascii=False).encode("utf-8"))
`;

async function runPythonExtractor(pdfPath: string): Promise<string> {
  const { stdout, stderr, code } = await runPythonArgs(
    ["-c", PY_EXTRACT_SCRIPT, pdfPath],
    {
      missingErrorMessage:
        "未找到可用的 Python + PyMuPDF 环境，请先运行根目录的一键安装脚本 (setup.ps1)",
    }
  );
  if (code === 0 && stdout.trim().startsWith("{")) {
    return stdout;
  }
  throw new Error(`PDF 解析引擎调用失败: ${(stderr || stdout || `Exit ${code}`).slice(0, 400)}`);
}

export async function POST(req: Request) {
  let tmpPdf = "";
  try {
    const form = await req.formData();
    const file = form.get("file");
    if (!file || !(file instanceof File)) {
      return NextResponse.json({ error: "请上传有效的 .pdf 论文文件" }, { status: 400 });
    }
    if (file.size > 40 * 1024 * 1024) {
      return NextResponse.json({ error: "单个 PDF 文件请不超过 40 MB" }, { status: 400 });
    }

    const buf = Buffer.from(await file.arrayBuffer());
    tmpPdf = path.join(os.tmpdir(), `scifig_upload_${Date.now()}_${Math.random().toString(36).slice(2)}.pdf`);
    await fs.writeFile(tmpPdf, buf);

    const jsonStr = await runPythonExtractor(tmpPdf);
    const parsed = JSON.parse(jsonStr) as {
      title: string;
      pageCount: number;
      extractedText: string;
      figures: {
        id: string;
        page: number;
        label: string;
        caption: string;
        kind?: "result" | "diagram";
        width: number;
        height: number;
        dataUrl: string;
      }[];
    };

    const fallbackTitle = file.name.replace(/\.pdf$/i, "");
    return NextResponse.json({
      title: parsed.title || fallbackTitle,
      pageCount: parsed.pageCount,
      extractedText: parsed.extractedText,
      figures: parsed.figures,
    });
  } catch (err) {
    const msg = err instanceof Error ? err.message : String(err);
    return NextResponse.json({ error: msg }, { status: 500 });
  } finally {
    if (tmpPdf) {
      await fs.unlink(tmpPdf).catch(() => {});
    }
  }
}
