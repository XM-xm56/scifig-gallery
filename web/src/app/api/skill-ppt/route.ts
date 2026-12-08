import { NextResponse } from "next/server";
import fs from "node:fs/promises";
import os from "node:os";
import path from "node:path";
import { resolveRepoRoot, runPythonArgs } from "@/lib/python-runner";

export const runtime = "nodejs";

function runPythonScript(
  scriptPath: string,
  args: string[]
): Promise<{ stdout: string; stderr: string; code: number }> {
  return runPythonArgs([scriptPath, ...args], {
    missingErrorMessage: "未找到可用的 Python 环境（需安装 python-pptx）",
  });
}

function safeStem(text: string): string {
  return (
    (text || "")
      .replace(/[^a-zA-Z0-9\u4e00-\u9fa5_-]+/g, "_")
      .replace(/^_+|_+$/g, "")
      .slice(0, 48) || "SciFig_Replica"
  );
}

export async function POST(req: Request) {
  let tmpDir: string | null = null;
  try {
    const body = (await req.json()) as {
      title?: string;
      fileNameStem?: string;
      scene?: unknown;
      slideW?: number;
      slideH?: number;
      fullImageDataUrl?: string;
      patchDataUrls?: (string | null)[];
    };

    if (!body?.scene) {
      return NextResponse.json(
        { error: "缺少 scene 矢量场景数据" },
        { status: 400 }
      );
    }

    const repoRoot = resolveRepoRoot();
    const runnerScript = path.join(
      repoRoot,
      "pipeline",
      "scripts",
      "run_scientific_illustrator_pptx.py"
    );

    tmpDir = await fs.mkdtemp(path.join(os.tmpdir(), "scifig-skill-ppt-"));
    const inputPath = path.join(tmpDir, "input.json");
    const outPath = path.join(tmpDir, "output.pptx");

    await fs.writeFile(inputPath, JSON.stringify(body), "utf8");

    const { stdout, stderr, code } = await runPythonScript(runnerScript, [
      inputPath,
      outPath,
    ]);

    if (code !== 0) {
      return NextResponse.json(
        {
          error: `scientific-illustrator 执行失败 (exit ${code}): ${(stderr || stdout).slice(0, 400)}`,
        },
        { status: 500 }
      );
    }

    const pptxBuf = await fs.readFile(outPath);
    let report: Record<string, unknown> = {
      skill: "scientific-illustrator",
      version: "1.5.4",
    };
    try {
      const jsonStart = stdout.lastIndexOf("{");
      if (jsonStart >= 0) {
        report = JSON.parse(stdout.slice(jsonStart)) as Record<string, unknown>;
      }
    } catch {
      // keep default report
    }

    const stem = safeStem(body.fileNameStem || body.title || "SciFig_Replica");
    const fileName = stem.endsWith(".pptx") ? stem : `${stem}.pptx`;

    return NextResponse.json({
      pptxBase64: pptxBuf.toString("base64"),
      fileName,
      report,
    });
  } catch (err) {
    return NextResponse.json(
      { error: err instanceof Error ? err.message : String(err) },
      { status: 500 }
    );
  } finally {
    if (tmpDir) {
      fs.rm(tmpDir, { recursive: true, force: true }).catch(() => {});
    }
  }
}
