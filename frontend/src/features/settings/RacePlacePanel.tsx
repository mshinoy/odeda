import { useState, type FormEvent } from "react";
import {
  useLookupRacePlace,
  useRacePlace,
  useSaveRacePlace,
  type RacePlace,
} from "@/api/queries/useRacePlace";
import { SectionCard } from "@/components/SectionCard";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Skeleton } from "@/components/ui/skeleton";
import { knownTimeZones } from "@/features/settings/basicsSummary";
import { parseCoordinates, sourceLine } from "@/features/settings/racePlaceSummary";

/**
 * Where the goal race is run (T177). The race's own calendar event wins where it states a
 * place and time zone; what is entered here covers the rest. The race-morning weather, the
 * calendar's clock and `odeda import-fit` all read it.
 */
export function RacePlacePanel() {
  const place = useRacePlace();
  return (
    <SectionCard title="Race location" question="Where is the race run?">
      {place.isPending && <Skeleton className="h-32 w-full" />}
      {place.error && <p className="text-delta-bad text-sm">{place.error.message}</p>}
      {place.data && (
        <RacePlaceForm
          key={JSON.stringify(place.data.saved)}
          place={place.data}
        />
      )}
    </SectionCard>
  );
}

function RacePlaceForm({ place }: { place: RacePlace }) {
  const save = useSaveRacePlace();
  const lookup = useLookupRacePlace();
  const [name, setName] = useState(place.saved.name ?? "");
  const [timezone, setTimezone] = useState(place.saved.timezone ?? "");
  const [lat, setLat] = useState(place.saved.lat == null ? "" : String(place.saved.lat));
  const [lon, setLon] = useState(place.saved.lon == null ? "" : String(place.saved.lon));
  const [problem, setProblem] = useState<string | null>(null);
  const zones = knownTimeZones();
  const note = sourceLine(place);

  function submit(event: FormEvent) {
    event.preventDefault();
    const point = parseCoordinates(lat, lon);
    if ("error" in point) {
      setProblem(point.error);
      return;
    }
    setProblem(null);
    save.mutate({
      name: name.trim() || null,
      timezone: timezone.trim() || null,
      lat: point.lat,
      lon: point.lon,
    });
  }

  return (
    <form onSubmit={submit} className="flex max-w-md flex-col gap-4">
      <div className="flex flex-col gap-1.5">
        <Label htmlFor="race-place-name">Place</Label>
        <div className="flex gap-2">
          <Input
            id="race-place-name"
            value={name}
            onChange={(e) => setName(e.target.value)}
            placeholder="Doha"
            autoComplete="off"
          />
          <Button
            type="button"
            variant="outline"
            disabled={name.trim() === "" || lookup.isPending}
            onClick={() => lookup.mutate(name.trim())}
          >
            {lookup.isPending ? "Looking…" : "Look up"}
          </Button>
        </div>
        <p className="text-muted-foreground text-xs">
          Look up fills the latitude, longitude and time zone from the place name. Only the name
          leaves this machine.
        </p>
        {lookup.error && <p className="text-delta-bad text-sm">{lookup.error.message}</p>}
        {lookup.data?.matches.length === 0 && (
          <p className="text-muted-foreground text-sm">No place by that name.</p>
        )}
        {lookup.data?.matches.map((m) => (
          <button
            key={`${m.lat},${m.lon}`}
            type="button"
            className="text-foreground text-left text-sm underline"
            onClick={() => {
              setName(m.name);
              setLat(String(m.lat));
              setLon(String(m.lon));
              if (m.timezone) setTimezone(m.timezone);
              lookup.reset();
            }}
          >
            {m.name} ({m.lat}, {m.lon}
            {m.timezone ? `, ${m.timezone}` : ""})
          </button>
        ))}
      </div>

      <div className="flex flex-col gap-1.5">
        <Label htmlFor="race-place-tz">Time zone</Label>
        <Input
          id="race-place-tz"
          list="race-place-tz-list"
          value={timezone}
          onChange={(e) => setTimezone(e.target.value)}
          placeholder={place.timezone.source === "owner" ? `${place.timezone.value} (yours)` : ""}
          autoComplete="off"
        />
        <datalist id="race-place-tz-list">
          {zones.map((zone) => (
            <option key={zone} value={zone} />
          ))}
        </datalist>
      </div>

      <div className="grid grid-cols-2 gap-3">
        <div className="flex flex-col gap-1.5">
          <Label htmlFor="race-place-lat">Latitude</Label>
          <Input
            id="race-place-lat"
            inputMode="decimal"
            value={lat}
            onChange={(e) => setLat(e.target.value)}
          />
        </div>
        <div className="flex flex-col gap-1.5">
          <Label htmlFor="race-place-lon">Longitude</Label>
          <Input
            id="race-place-lon"
            inputMode="decimal"
            value={lon}
            onChange={(e) => setLon(e.target.value)}
          />
        </div>
      </div>
      <p className="text-muted-foreground -mt-2 text-xs">
        Decimal degrees, as the weather service wants them (Doha is 25.32, 51.53).
      </p>

      {note && <p className="text-muted-foreground text-xs">{note}</p>}

      <div className="flex items-center gap-3">
        <Button type="submit" disabled={save.isPending}>
          {save.isPending ? "Saving…" : "Save"}
        </Button>
      </div>
      {problem && <p className="text-delta-bad text-sm">{problem}</p>}
      {save.error && <p className="text-delta-bad text-sm">{save.error.message}</p>}
      {save.isSuccess && <p className="text-sm">Saved.</p>}
    </form>
  );
}
