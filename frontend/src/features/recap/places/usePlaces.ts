import { useEffect, useMemo, useState } from "react";
import { loadPlaces, type Places } from "@/features/recap/places/places";

/** The list of cities, fetched the first time a style that names places is wanted, then kept. */
export function usePlaces(wanted: boolean): { places: Places | null; problem: string | null } {
  const [places, setPlaces] = useState<Places | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  useEffect(() => {
    if (!wanted || places) return;
    let current = true;
    loadPlaces().then(
      (list) => current && setPlaces(list),
      (error: unknown) =>
        current && setProblem(error instanceof Error ? error.message : "Places did not load"),
    );
    return () => {
      current = false;
    };
  }, [wanted, places]);
  return useMemo(() => ({ places, problem }), [places, problem]);
}
