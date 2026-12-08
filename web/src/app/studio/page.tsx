import { Suspense } from "react";
import { loadAllFigures } from "@/lib/repository";
import { StudioClient } from "@/components/StudioClient";

export default async function StudioPage() {
  const { figures, dataMode } = await loadAllFigures();

  // Prioritize O-Prize Math Modeling + Top Journal + Flagship Conference figures for instant SSR style reference
  const mathAndJournal = figures.filter(
    (f) => f.source_category === "math_modeling" || f.source_category === "journal"
  );
  const topConf = figures
    .filter((f) => f.source_category === "conference")
    .slice(0, 48);
  const ssrFigures =
    dataMode === "local_seed"
      ? [...mathAndJournal, ...topConf]
      : figures;

  return (
    <Suspense
      fallback={
        <div className="min-h-[75vh] flex items-center justify-center text-sm text-slate-500">
          Loading SciFig AI Studio...
        </div>
      }
    >
      <StudioClient
        initialFigures={ssrFigures}
        hydrateFromSeed={dataMode === "local_seed" && figures.length > ssrFigures.length}
      />
    </Suspense>
  );
}
