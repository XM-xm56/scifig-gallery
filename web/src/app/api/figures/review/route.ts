import { NextResponse } from "next/server";
import fs from "node:fs/promises";
import path from "node:path";
import type { FigureItem } from "@/lib/types";

export const runtime = "nodejs";

let writeMutex: Promise<void> = Promise.resolve();

function withWriteLock<T>(fn: () => Promise<T>): Promise<T> {
  const prev = writeMutex;
  let release!: () => void;
  writeMutex = new Promise<void>((res) => {
    release = res;
  });
  return prev.then(fn).finally(() => release());
}

async function resolveSeedDir(): Promise<string> {
  const direct = path.join(process.cwd(), "public", "seed");
  try {
    await fs.access(path.join(direct, "catalog.json"));
    return direct;
  } catch {
    return path.join(process.cwd(), "web", "public", "seed");
  }
}

async function readJsonArray<T>(filePath: string): Promise<T[]> {
  try {
    const raw = await fs.readFile(filePath, "utf8");
    const parsed = JSON.parse(raw);
    return Array.isArray(parsed) ? (parsed as T[]) : [];
  } catch {
    return [];
  }
}

export async function GET() {
  const seedDir = await resolveSeedDir();
  const catalog = await readJsonArray<FigureItem>(path.join(seedDir, "catalog.json"));
  const rejectedIds = await readJsonArray<string>(path.join(seedDir, "rejected_ids.json"));
  return NextResponse.json(
    {
      totalCount: catalog.length,
      rejectedCount: rejectedIds.length,
    },
    { headers: { "Cache-Control": "no-store" } }
  );
}

export async function POST(req: Request) {
  return withWriteLock(async () => {
    try {
      const body = (await req.json()) as {
        action?: "reject" | "undo";
        figureId?: string;
        figure?: FigureItem;
      };

      const seedDir = await resolveSeedDir();
      const catalogPath = path.join(seedDir, "catalog.json");
      const rejectedIdsPath = path.join(seedDir, "rejected_ids.json");
      const archivePath = path.join(seedDir, "rejected_archive.json");

      const catalog = await readJsonArray<FigureItem>(catalogPath);
      const rejectedIds = await readJsonArray<string>(rejectedIdsPath);

      if (body.action === "reject") {
        const fid = String(body.figureId || "").trim();
        if (!fid) {
          return NextResponse.json({ error: "缺少 figureId" }, { status: 400 });
        }
        const target = catalog.find((x) => x.id === fid) || null;
        const nextCatalog = catalog.filter((x) => x.id !== fid);
        const nextRejected = Array.from(new Set([...rejectedIds, fid])).sort();

        await fs.writeFile(
          catalogPath,
          JSON.stringify(nextCatalog, null, 2),
          "utf8"
        );
        await fs.writeFile(
          rejectedIdsPath,
          JSON.stringify(nextRejected, null, 2),
          "utf8"
        );

        if (target) {
          const archive = await readJsonArray<FigureItem>(archivePath);
          const nextArchive = [
            target,
            ...archive.filter((x) => x.id !== fid),
          ].slice(0, 200);
          await fs.writeFile(
            archivePath,
            JSON.stringify(nextArchive, null, 2),
            "utf8"
          );
        }

        return NextResponse.json({
          ok: true,
          action: "reject",
          figureId: fid,
          remainingCount: nextCatalog.length,
          rejectedCount: nextRejected.length,
          removedItem: target,
        });
      }

      if (body.action === "undo") {
        const fig = body.figure;
        if (!fig || !fig.id) {
          return NextResponse.json({ error: "缺少待恢复的 figure 对象" }, { status: 400 });
        }
        const exists = catalog.some((x) => x.id === fig.id);
        const nextCatalog = exists ? catalog : [fig, ...catalog];
        const nextRejected = rejectedIds.filter((id) => id !== fig.id);

        await fs.writeFile(
          catalogPath,
          JSON.stringify(nextCatalog, null, 2),
          "utf8"
        );
        await fs.writeFile(
          rejectedIdsPath,
          JSON.stringify(nextRejected, null, 2),
          "utf8"
        );

        return NextResponse.json({
          ok: true,
          action: "undo",
          figureId: fig.id,
          remainingCount: nextCatalog.length,
          rejectedCount: nextRejected.length,
        });
      }

      return NextResponse.json({ error: "不支持的操作类型" }, { status: 400 });
    } catch (err) {
      return NextResponse.json(
        { error: err instanceof Error ? err.message : String(err) },
        { status: 500 }
      );
    }
  });
}
