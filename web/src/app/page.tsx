import { loadCatalogBundle } from "@/lib/repository";
import { sortFiguresBySeededDiscovery } from "@/lib/shuffle-discovery";
import { GalleryClient } from "@/components/GalleryClient";

export const dynamic = "force-dynamic";

export default async function HomePage() {
  const { figures, dataMode, defaultDirectory } = await loadCatalogBundle();
  const initialShuffleSeed = Math.floor(Math.random() * 1_000_000_000);

  // Fresh quality-weighted random mix on every homepage visit (consistent across SSR & hydration)
  const shuffledAll = sortFiguresBySeededDiscovery(figures, initialShuffleSeed);
  const ssrSlice = dataMode === "local_seed" ? shuffledAll.slice(0, 60) : shuffledAll;

  return (
    <GalleryClient
      initialFigures={ssrSlice}
      initialTotalCount={figures.length}
      initialDirectory={defaultDirectory}
      dataMode={dataMode}
      initialShuffleSeed={initialShuffleSeed}
    />
  );
}
