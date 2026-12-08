import { loadAllFigures } from "@/lib/repository";
import { MoodboardClient } from "@/components/MoodboardClient";

export default async function MoodboardPage() {
  const { figures, dataMode } = await loadAllFigures();
  const ssrSlice = dataMode === "local_seed" ? figures.slice(0, 60) : figures;
  return (
    <MoodboardClient
      allFigures={ssrSlice}
      hydrateFromSeed={dataMode === "local_seed" && figures.length > 60}
    />
  );
}
