"use client";

import { useEffect, useMemo, useState, type ReactNode } from "react";
import type { FigureItem } from "@/lib/types";

interface BalancedMasonryGridProps {
  items: FigureItem[];
  renderItem: (item: FigureItem, index: number) => ReactNode;
}

function getResponsiveColCount(): number {
  if (typeof window === "undefined") return 4;
  const w = window.innerWidth;
  if (w >= 1280) return 4;
  if (w >= 1024) return 3;
  if (w >= 640) return 2;
  return 1;
}

/**
 * Shortest-column balanced masonry layout:
 * - Zero mid-page chunk gaps (continuous across infinite scroll / Load More)
 * - Prefix-stable: appending more items never moves already-rendered cards
 * - Left-to-right visual reading order
 * - No CSS column-count clipping of 3D tilt shadows
 */
export function BalancedMasonryGrid({
  items,
  renderItem,
}: BalancedMasonryGridProps) {
  const [colCount, setColCount] = useState<number>(4);

  useEffect(() => {
    const sync = () => setColCount(getResponsiveColCount());
    sync();
    window.addEventListener("resize", sync, { passive: true });
    return () => window.removeEventListener("resize", sync);
  }, []);

  const columns = useMemo(() => {
    const count = Math.max(1, colCount);
    const cols: { item: FigureItem; index: number }[][] = Array.from(
      { length: count },
      () => []
    );
    const heights = new Array<number>(count).fill(0);

    for (let i = 0; i < items.length; i++) {
      const item = items[i];
      // Pick the currently shortest column
      let targetCol = 0;
      let minH = heights[0];
      for (let c = 1; c < count; c++) {
        if (heights[c] < minH) {
          minH = heights[c];
          targetCol = c;
        }
      }
      cols[targetCol].push({ item, index: i });

      // Estimate normalized vertical height = image aspect ratio + compact 2-row footer + gap
      const aspectH = Math.min(
        1.75,
        Math.max(0.36, (item.height || 600) / Math.max(1, item.width || 900))
      );
      heights[targetCol] += aspectH + 0.28;
    }

    return cols;
  }, [items, colCount]);

  return (
    <div
      className="grid gap-4 items-start"
      style={{
        gridTemplateColumns: `repeat(${colCount}, minmax(0, 1fr))`,
      }}
    >
      {columns.map((col, colIdx) => (
        <div key={`mcol-${colCount}-${colIdx}`} className="flex flex-col gap-4 min-w-0">
          {col.map(({ item, index }) => renderItem(item, index))}
        </div>
      ))}
    </div>
  );
}
