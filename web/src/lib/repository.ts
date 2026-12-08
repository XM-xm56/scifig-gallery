import fs from "node:fs/promises";
import path from "node:path";
import type { FigureItem, SourceCategory } from "./types";

export interface DirectoryColumnsSnapshot {
  journal: { total: number; venues: { venue: string; count: number }[] };
  conference: { total: number; venues: { venue: string; count: number }[] };
  math_modeling: { total: number; venues: { venue: string; count: number }[] };
  years: { year: number; count: number }[];
}

export interface CatalogResult {
  figures: FigureItem[];
  dataMode: "supabase" | "local_seed";
}

export interface CatalogBundle extends CatalogResult {
  defaultDirectory: DirectoryColumnsSnapshot;
  etag: string;
  serializedJson?: Buffer;
}

interface LocalSeedCacheEntry {
  seedPath: string;
  mtimeMs: number;
  size: number;
  etag: string;
  figures: FigureItem[];
  defaultDirectory: DirectoryColumnsSnapshot;
  serializedJson: Buffer;
}

const globalForCatalog = globalThis as unknown as {
  __scifigLocalSeedCache?: LocalSeedCacheEntry;
};

export function buildDirectorySnapshot(
  figures: FigureItem[]
): DirectoryColumnsSnapshot {
  const buildColumn = (cat: SourceCategory) => {
    const venueMap = new Map<string, number>();
    let total = 0;
    for (let i = 0; i < figures.length; i++) {
      const it = figures[i];
      if (it.source_category !== cat) continue;
      total++;
      venueMap.set(it.venue, (venueMap.get(it.venue) || 0) + 1);
    }
    const venues = Array.from(venueMap.entries())
      .map(([venue, count]) => ({ venue, count }))
      .sort((a, b) => b.count - a.count || a.venue.localeCompare(b.venue));
    return { total, venues };
  };

  const yearMap = new Map<number, number>();
  for (let i = 0; i < figures.length; i++) {
    const yr = figures[i].venue_year;
    yearMap.set(yr, (yearMap.get(yr) || 0) + 1);
  }
  const years = Array.from(yearMap.entries())
    .map(([year, count]) => ({ year, count }))
    .sort((a, b) => b.year - a.year);

  return {
    journal: buildColumn("journal"),
    conference: buildColumn("conference"),
    math_modeling: buildColumn("math_modeling"),
    years,
  };
}

async function resolveSeedCatalogPath(): Promise<string> {
  const directSeedPath = path.join(process.cwd(), "public", "seed", "catalog.json");
  try {
    await fs.access(directSeedPath);
    return directSeedPath;
  } catch {
    return path.join(process.cwd(), "web", "public", "seed", "catalog.json");
  }
}

export async function loadCatalogBundle(): Promise<CatalogBundle> {
  const supabaseUrl = process.env.SUPABASE_URL?.trim();
  const supabaseAnonKey = process.env.SUPABASE_ANON_KEY?.trim();

  if (supabaseUrl && supabaseAnonKey) {
    try {
      const endpoint = `${supabaseUrl.replace(/\/$/, "")}/rest/v1/public_figures_view?select=*&order=quality_score.desc,created_at.desc&limit=500`;
      const res = await fetch(endpoint, {
        headers: {
          apikey: supabaseAnonKey,
          Authorization: `Bearer ${supabaseAnonKey}`,
        },
        next: { revalidate: 300 },
      });

      if (res.ok) {
        const rows = (await res.json()) as FigureItem[];
        return {
          figures: rows,
          dataMode: "supabase",
          defaultDirectory: buildDirectorySnapshot(rows),
          etag: `W/"supa-${rows.length}"`,
        };
      }
    } catch (err) {
      console.error(
        "[SciFig] Supabase fetch failed, falling back to local seed catalog:",
        err
      );
    }
  }

  const seedPath = await resolveSeedCatalogPath();
  const stat = await fs.stat(seedPath);
  const cached = globalForCatalog.__scifigLocalSeedCache;

  if (
    cached &&
    cached.seedPath === seedPath &&
    cached.mtimeMs === stat.mtimeMs &&
    cached.size === stat.size
  ) {
    return {
      figures: cached.figures,
      dataMode: "local_seed",
      defaultDirectory: cached.defaultDirectory,
      etag: cached.etag,
      serializedJson: cached.serializedJson,
    };
  }

  const raw = await fs.readFile(seedPath, "utf-8");
  const parsed = JSON.parse(raw) as FigureItem[];
  const normalized = parsed.map((item) => ({
    ...item,
    access_tier: "open_hd" as const,
    hd_url: item.hd_url || item.thumb_url,
  }));

  const defaultDirectory = buildDirectorySnapshot(normalized);
  const serializedJson = Buffer.from(
    JSON.stringify({ figures: normalized, dataMode: "local_seed" }),
    "utf-8"
  );
  const etag = `W/"seed-v2-${stat.size}-${Math.trunc(stat.mtimeMs)}"`;

  globalForCatalog.__scifigLocalSeedCache = {
    seedPath,
    mtimeMs: stat.mtimeMs,
    size: stat.size,
    etag,
    figures: normalized,
    defaultDirectory,
    serializedJson,
  };

  return {
    figures: normalized,
    dataMode: "local_seed",
    defaultDirectory,
    etag,
    serializedJson,
  };
}

export async function loadAllFigures(): Promise<CatalogResult> {
  const bundle = await loadCatalogBundle();
  return { figures: bundle.figures, dataMode: bundle.dataMode };
}
