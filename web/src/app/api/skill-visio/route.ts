import { NextResponse } from "next/server";
import fs from "node:fs/promises";
import os from "node:os";
import path from "node:path";
import { resolveRepoRoot, runPythonArgs } from "@/lib/python-runner";

export const runtime = "nodejs";

// Serialize Windows Visio.Application COM calls to prevent concurrent COM collisions
let visioMutex: Promise<void> = Promise.resolve();

function withVisioLock<T>(fn: () => Promise<T>): Promise<T> {
  const prev = visioMutex;
  let release!: () => void;
  visioMutex = new Promise<void>((res) => {
    release = res;
  });
  return prev.then(fn).finally(() => release());
}

function runPythonScript(
  scriptPath: string,
  args: string[]
): Promise<{ stdout: string; stderr: string; code: number }> {
  return runPythonArgs([scriptPath, ...args], {
    missingErrorMessage: "未找到可用的 Python + pywin32 环境",
  });
}

function safeStem(text: string): string {
  return (
    (text || "")
      .replace(/[^a-zA-Z0-9\u4e00-\u9fa5_-]+/g, "_")
      .replace(/^_+|_+$/g, "")
      .slice(0, 48) || "SciFig_Visio_Replica"
  );
}

export async function POST(req: Request) {
  return withVisioLock(async () => {
    let tmpDir: string | null = null;
    try {
      const body = (await req.json()) as {
        title?: string;
        fileNameStem?: string;
        scene?: unknown;
        canvasW?: number;
        canvasH?: number;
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
        "run_visiomaster_vsdx.py"
      );

      tmpDir = await fs.mkdtemp(path.join(os.tmpdir(), "scifig-skill-visio-"));
      const inputPath = path.join(tmpDir, "input.json");
      const outDir = path.join(tmpDir, "out");
      const safeBase = "replica";

      await fs.writeFile(inputPath, JSON.stringify(body), "utf8");

      const { stdout, stderr, code } = await runPythonScript(runnerScript, [
        inputPath,
        outDir,
        safeBase,
      ]);

      if (code !== 0) {
        return NextResponse.json(
          {
            error: `Visiomaster 执行失败 (exit ${code}): ${(stderr || stdout).slice(0, 400)}`,
          },
          { status: 500 }
        );
      }

      const vsdxPath = path.join(outDir, `${safeBase}.vsdx`);
      const svgPath = path.join(outDir, `${safeBase}.svg`);
      const pngPath = path.join(outDir, `${safeBase}.png`);

      const vsdxBuf = await fs.readFile(vsdxPath);
      let visioSvg: string | null = null;
      let visioPngDataUrl: string | null = null;

      try {
        visioSvg = await fs.readFile(svgPath, "utf8");
      } catch {
        // optional SVG export
      }
      try {
        const pngBuf = await fs.readFile(pngPath);
        visioPngDataUrl = `data:image/png;base64,${pngBuf.toString("base64")}`;
      } catch {
        // optional PNG export
      }

      let report: Record<string, unknown> = {
        skill: "Visiomaster",
        backend: "visio-com",
      };
      try {
        const jsonStart = stdout.lastIndexOf("{");
        if (jsonStart >= 0) {
          report = JSON.parse(stdout.slice(jsonStart)) as Record<string, unknown>;
        }
      } catch {
        // keep default report
      }

      const stem = safeStem(body.fileNameStem || body.title || "SciFig_Visio_Replica");
      const fileName = stem.endsWith(".vsdx") ? stem : `${stem}.vsdx`;

      return NextResponse.json({
        vsdxBase64: vsdxBuf.toString("base64"),
        visioSvg,
        visioPngDataUrl,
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
  });
}
