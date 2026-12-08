import fs from "node:fs/promises";
import path from "node:path";
import type { FigureItem } from "./types";

export interface CatalogResult {
  figures: FigureItem[];
  dataMode: "supabase" | "local_seed";
}

export async function loadAllFigures(): Promise<CatalogResult> {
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
        return { figures: rows, dataMode: "supabase" };
      }
    } catch (err) {
      console.error("[SciFig] Supabase fetch failed, falling back to local seed catalog:", err);
    }
  }

  const directSeedPath = path.join(process.cwd(), "public", "seed", "catalog.json");
  const monorepoSeedPath = path.join(process.cwd(), "web", "public", "seed", "catalog.json");
  let raw: string;
  try {
    raw = await fs.readFile(directSeedPath, "utf-8");
  } catch {
    raw = await fs.readFile(monorepoSeedPath, "utf-8");
  }
  const parsed = JSON.parse(raw) as FigureItem[];
  const normalized = parsed.map((item) => ({
    ...item,
    access_tier: "open_hd" as const,
    hd_url: item.hd_url || item.thumb_url,
  }));
  return { figures: normalized, dataMode: "local_seed" };
}
