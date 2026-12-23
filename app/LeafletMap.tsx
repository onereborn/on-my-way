"use client";

import { maplibreGL } from "@maplibre/maplibre-gl-leaflet";
import L from "leaflet";
import "leaflet/dist/leaflet.css";
import "maplibre-gl/dist/maplibre-gl.css";
import { useEffect, useLayoutEffect, useRef } from "react";
import { mapStyle } from "./mapStyle";
import type { Place } from "./requests";

const pin = L.divIcon({
  className: "",
  iconSize: [30, 40],
  iconAnchor: [15, 40],
  html: `<svg viewBox="0 0 24 32" class="h-10 w-7.5">
    <path d="M12 0a12 12 0 0 0-12 12c0 7 8 13 12 20 4-7 12-13 12-20A12 12 0 0 0 12 0z" class="fill-mark" />
    <path d="M12 6v7h5" class="fill-none stroke-paper" stroke-width="2.5" />
  </svg>`,
});

const dot = L.divIcon({
  className: "",
  iconSize: [22, 22],
  html: `<span class="block size-5.5 rounded-full border-4 border-white bg-accent shadow-md"></span>`,
});

// The map itself: Leaflet moves it and draws the way, and MapLibre draws the
// streets behind in our own style. Both need a browser, so TripMap loads this
// without the server.
export default function LeafletMap({
  start,
  end,
  line,
}: {
  start?: Place;
  end?: Place;
  line?: [number, number][];
}) {
  const box = useRef<HTMLDivElement>(null);
  const map = useRef<L.Map>(null);

  // A layout effect, so the map is gone the moment the page is hidden. Any later
  // and it would try to resize to nothing.
  useLayoutEffect(() => {
    if (!box.current) return;
    const made = L.map(box.current, { scrollWheelZoom: false, minZoom: 2, maxZoom: 19 });
    map.current = made;
    made.attributionControl.setPrefix(false);
    made.setView([25, 0], 2);
    if (canDrawStyle()) {
      const accent = getComputedStyle(box.current).getPropertyValue("--color-accent").trim();
      const dark = box.current.closest("[data-dark]") !== null;
      maplibreGL({ style: mapStyle(accent, dark) }).addTo(made);
    } else {
      L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
        attribution:
          '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
      }).addTo(made);
    }

    // The wheel scrolls the page until the map is clicked, then it zooms.
    made.on("focus", () => made.scrollWheelZoom.enable());
    made.on("blur", () => made.scrollWheelZoom.disable());

    const resize = new ResizeObserver(() => made.invalidateSize());
    resize.observe(box.current);
    return () => {
      resize.disconnect();
      made.remove();
      // Leaflet ends a zoom on a timer, which fails once the map has gone.
      (made as L.Map & { _animatingZoom?: boolean })._animatingZoom = false;
      map.current = null;
    };
  }, []);

  useEffect(() => {
    if (!map.current) return;
    const drawn = L.featureGroup().addTo(map.current);
    if (line) {
      L.polyline(line, { className: "stroke-mark", weight: 5, interactive: false }).addTo(drawn);
    }
    if (start) L.marker([start.lat, start.lng], { icon: dot, interactive: false }).addTo(drawn);
    if (end) {
      // Text, not HTML, because people type the event's name themselves.
      const label = document.createElement("span");
      label.textContent = end.name;
      L.marker([end.lat, end.lng], { icon: pin, interactive: false })
        .bindTooltip(label, { permanent: true, direction: "top", offset: [0, -40] })
        .addTo(drawn);
    }

    const bounds = drawn.getBounds();
    // Extra room at the top for the pin and its label.
    if (bounds.isValid()) {
      map.current.fitBounds(bounds, {
        paddingTopLeft: [50, 85],
        paddingBottomRight: [50, 35],
        maxZoom: 16,
      });
    }
    return () => {
      drawn.remove();
    };
  }, [start, end, line]);

  // "isolate" keeps Leaflet's layers under the search matches.
  return <div ref={box} aria-label="Map" role="region" className="isolate size-full bg-[#f3f3f1]! dark:bg-[#232323]! font-sans!" />;
}

// MapLibre needs WebGL, which a few devices have turned off. They get the plain map.
function canDrawStyle() {
  return document.createElement("canvas").getContext("webgl2") !== null;
}
