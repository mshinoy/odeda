// The MapLibre basemap, used when no Mapbox token is configured. Loaded lazily by
// BaseMap, so maplibre-gl is only downloaded when it is the provider in use.
import { useEffect, useRef } from "react";
import type { LayersList, PickingInfo } from "@deck.gl/core";
import { MapboxOverlay } from "@deck.gl/mapbox";
import {
  AttributionControl,
  Map as MaplibreMap,
  NavigationControl,
  useControl,
  useMap,
} from "react-map-gl/maplibre";
import { setWorkerUrl } from "maplibre-gl";
import workerUrl from "maplibre-gl/dist/maplibre-gl-worker.mjs?worker&url";
import "maplibre-gl/dist/maplibre-gl.css";
import { probeOf, type MapProbe } from "@/map/probe";
import { useCameraDriver } from "@/map/useCameraDriver";
import {
  FIT_PADDING_PX,
  MAX_PITCH,
  PICKING_RADIUS_PX,
  type MapBounds,
  type MapCamera,
  type ProviderMapProps,
} from "@/map/types";

// MapLibre looks for its worker next to its own chunk (`import.meta.url`), which is not
// where a bundler puts it, so without this every map logs "Worker failed to load" and
// draws on a blank background. `?worker&url` makes Vite bundle the worker with the
// shared chunk it imports and hand back the emitted URL, in dev and in the build alike.
setWorkerUrl(workerUrl);

export function MaplibreBaseMap({
  layers,
  initialBounds,
  fitBounds,
  onHover,
  onLeave,
  onMapClick,
  cursor,
  camera,
  capture = false,
  onMap,
  mapStyle,
}: ProviderMapProps) {
  return (
    <MaplibreMap
      mapStyle={mapStyle}
      initialViewState={{ bounds: initialBounds, fitBoundsOptions: { padding: FIT_PADDING_PX } }}
      style={{ width: "100%", height: "100%" }}
      dragRotate={false}
      pitchWithRotate={false}
      touchPitch={false}
      scrollZoom
      maxPitch={MAX_PITCH}
      interactive={!camera}
      attributionControl={false}
      cursor={cursor}
      onMouseOut={onLeave}
      onClick={onMapClick ? (e) => onMapClick([e.lngLat.lng, e.lngLat.lat]) : undefined}
    >
      <AttributionControl position="bottom-right" compact />
      <NavigationControl position="top-right" showCompass={false} />
      <DeckOverlay layers={layers} onHover={onHover} />
      <FitBounds bounds={fitBounds} />
      <CameraDriver camera={camera} bounds={initialBounds} exact={capture} />
      <ProbeReporter onMap={onMap} />
    </MaplibreMap>
  );
}

// Flies to a new box when the data under the map moves. The first fit is the map's own
// `initialViewState`, so this skips the box it mounted with. Same as the Mapbox
// module's, but each library's `useMap` only works under its own <Map>.
function FitBounds({ bounds }: { bounds?: MapBounds | null }) {
  const { current: map } = useMap();
  const mounted = useRef(false);

  useEffect(() => {
    if (!mounted.current) {
      mounted.current = true;
      return;
    }
    if (map && bounds) map.fitBounds(bounds, { padding: FIT_PADDING_PX });
  }, [map, bounds]);

  return null;
}

// Follows a flyover camera frame by frame, and settles back to the route when it ends.
// Same as the other provider's, but each library's `useMap` only works under its own <Map>.
function CameraDriver({
  camera,
  bounds,
  exact,
}: {
  camera?: MapCamera | null;
  bounds: MapBounds;
  exact: boolean;
}) {
  const { current: map } = useMap();
  useCameraDriver(map, camera, bounds, exact);
  return null;
}

// Hands the caller a way to wait for the map to be idle. Same as the other provider's, but
// each library's `useMap` only works under its own <Map>.
function ProbeReporter({ onMap }: { onMap?: (probe: MapProbe | null) => void }) {
  const { current: map } = useMap();

  useEffect(() => {
    if (!map || !onMap) return;
    onMap(probeOf(map.getMap() as unknown as Parameters<typeof probeOf>[0]));
    return () => onMap(null);
  }, [map, onMap]);

  return null;
}

interface DeckOverlayProps {
  layers: LayersList;
  onHover?: (info: PickingInfo) => void;
}

// deck.gl draws on its own canvas above the map (interleaved: false), kept in step with
// the map's camera by MapboxOverlay, which works with MapLibre too. Same as the Mapbox
// module's, but each library's `useControl` only works under its own <Map>.
function DeckOverlay({ layers, onHover }: DeckOverlayProps) {
  const overlay = useControl(
    () => new MapboxOverlay({ interleaved: false, pickingRadius: PICKING_RADIUS_PX }),
  );

  useEffect(() => {
    overlay.setProps({ layers, onHover });
  }, [overlay, layers, onHover]);

  return null;
}
