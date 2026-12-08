import { loadAllFigures } from "@/lib/repository";
import { sortFiguresBySeededDiscovery } from "@/lib/shuffle-discovery";
import { GalleryClient } from "@/components/GalleryClient";
import type { DirectoryColumnsData } from "@/components/FilterBar";
import type { SourceCategory } from "@/lib/types";

export const dynamic = "force-dynamic";

export default async function HomePage() {
  const { figures, dataMode } = await loadAllFigures();
  const initialShuffleSeed = Math.floor(Math.random() * 1_000_000_000);

  const buildColumn = (cat: SourceCategory) => {
    const items = figures.filter((f) => f.source_category === cat);
    const venueMap = new Map<string, number>();
    for (const it of items) {
      venueMap.set(it.venue, (venueMap.get(it.venue) || 0) + 1);
    }
    const venues = Array.from(venueMap.entries())
      .map(([venue, count]) => ({ venue, count }))
      .sort((a, b) => b.count - a.count || a.venue.localeCompare(b.venue));
    return { total: items.length, venues };
  };

  const yearMap = new Map<number, number>();
  for (const f of figures) {
    yearMap.set(f.venue_year, (yearMap.get(f.venue_year) || 0) + 1);
  }
  const years = Array.from(yearMap.entries())
    .map(([year, count]) => ({ year, count }))
    .sort((a, b) => b.year - a.year);

  const initialDirectory: DirectoryColumnsData = {
    journal: buildColumn("journal"),
    conference: buildColumn("conference"),
    math_modeling: buildColumn("math_modeling"),
    years,
  };

  // Fresh quality-weighted random mix on every homepage visit (consistent across SSR & hydration)
  const shuffledAll = sortFiguresBySeededDiscovery(figures, initialShuffleSeed);
  const ssrSlice = dataMode === "local_seed" ? shuffledAll.slice(0, 60) : shuffledAll;

  return (
    <GalleryClient
      initialFigures={ssrSlice}
      initialTotalCount={figures.length}
      initialDirectory={initialDirectory}
      dataMode={dataMode}
      initialShuffleSeed={initialShuffleSeed}
    />
  );
}
