import type { FigureItem } from "./types";

/**
 * Fast deterministic 32-bit FNV-1a + avalanche hash normalized to [0, 1).
 * Keeps SSR first-paint and client hydration 100% consistent for a given seed
 * while yielding a completely fresh mix on every page load or reshuffle.
 */
export function seededHash01(id: string, seed: number): number {
  let h = (2166136261 ^ (seed >>> 0)) >>> 0;
  for (let i = 0; i < id.length; i++) {
    h ^= id.charCodeAt(i);
    h = Math.imul(h, 16777619) >>> 0;
  }
  // Final avalanche mix for uniform distribution
  h ^= h >>> 16;
  h = Math.imul(h, 0x85ebca6b) >>> 0;
  h ^= h >>> 13;
  h = Math.imul(h, 0xc2b2ae35) >>> 0;
  h ^= h >>> 16;
  return (h >>> 0) / 4294967296;
}

/**
 * Quality-weighted discovery score:
 * 86% uniform random diversity across all venues + 14% subtle quality bias
 * so every homepage visit surfaces a fresh, high-craft mix of venues & types.
 */
export function seededDiscoveryScore(item: FigureItem, seed: number): number {
  const rand = seededHash01(item.id, seed);
  const qNorm = Math.min(1, Math.max(0, (item.quality_score ?? 80) / 100));
  return rand * 0.86 + qNorm * 0.14;
}

export function sortFiguresBySeededDiscovery(
  items: FigureItem[],
  seed: number
): FigureItem[] {
  const scored = items.map((item) => ({
    item,
    score: seededDiscoveryScore(item, seed),
  }));
  scored.sort((a, b) => b.score - a.score);
  return scored.map((s) => s.item);
}
