import { useEffect, useRef, useState } from "react";
import type { RecapActivity } from "@/api/adapters";
import { seasonYear } from "@/features/recap/recapModel";
import { NativeSelect } from "@/components/NativeSelect";
import { Button } from "@/components/ui/button";
import { authorize, fetchYear, takeReturn } from "@/features/recap/strava";

function returningYear(): number | null {
  const query = new URLSearchParams(location.search);
  return query.has("code") ? Number(query.get("state")?.split(".")[0]) || null : null;
}

/** Shown only where the server has a Strava app of its own. */
export function StravaConnect({
  onActivities,
}: {
  onActivities: (found: RecapActivity[], empty: string) => void;
}) {
  const [clientId, setClientId] = useState<string | null>(null);
  const thisYear = new Date().getFullYear();
  // Back from Strava, the address still holds what was asked for.
  const [year, setYear] = useState(() => returningYear() ?? seasonYear());
  const [status, setStatus] = useState<string | null>(() =>
    returningYear() ? "Getting your activities from Strava…" : null,
  );
  const returned = useRef(false);

  useEffect(() => {
    fetch("/api/strava/config")
      .then((r) => (r.ok ? (r.json() as Promise<{ client_id: string | null }>) : null))
      .then((config) => setClientId(config?.client_id ?? null))
      .catch(() => setClientId(null));
  }, []);

  useEffect(() => {
    // The code works once, so a second run of this effect must not spend it again.
    if (returned.current) return;
    returned.current = true;
    const back = takeReturn();
    if (!back) return;
    fetchYear(back.code, back.year)
      .then((found) => {
        onActivities(found, `Strava has no activities for ${back.year}.`);
        setStatus(null);
      })
      .catch((cause: Error) => setStatus(cause.message));
  }, [onActivities]);

  if (!clientId) return null;
  return (
    <section className="flex flex-col items-center gap-2">
      <div className="flex items-center gap-2">
        <NativeSelect
          aria-label="Strava year"
          value={year}
          onChange={(e) => setYear(Number(e.target.value))}
        >
          {Array.from({ length: 6 }, (_, i) => thisYear - i).map((y) => (
            <option key={y} value={y}>
              {y}
            </option>
          ))}
        </NativeSelect>
        <Button size="sm" onClick={() => authorize(clientId, year)}>
          Connect with Strava
        </Button>
      </div>
      <p className="text-muted-foreground max-w-md text-center text-xs">
        Your browser reads that year's activities (not the ones only you can see) straight from
        Strava. Our server only completes the sign-in and does not save your access. Once the list
        is in, we ask Strava to end that access. Compatible with Strava.
      </p>
      {status && (
        <p role="status" className="text-sm">
          {status}
        </p>
      )}
    </section>
  );
}
