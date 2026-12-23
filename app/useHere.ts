"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import type { Place } from "./requests";

export type Here = Place & { accuracy: number }; // right to within this many metres

export const MY_LOCATION = "My location";

// Where this device is, checked every minute. It never asks for permission by itself,
// so it starts working once they've pressed "Use my location" and allowed it.
export function useHere(on: boolean) {
  const [here, setHere] = useState<Here>();
  const allowed = useRef(false);

  const locate = useCallback(async () => {
    const { coords } = await getPosition();
    allowed.current = true;
    const found = {
      name: MY_LOCATION,
      lat: coords.latitude,
      lng: coords.longitude,
      accuracy: coords.accuracy,
    };
    // Small moves don't matter, and would mean finding the way again every minute.
    setHere((last) =>
      last && metresBetween(last, found) < 100 && found.accuracy > last.accuracy - 100
        ? last
        : found,
    );
  }, []);

  useEffect(() => {
    if (!on) return;
    let status: PermissionStatus | undefined;
    let stopped = false;
    const check = () => {
      if (status?.state === "denied") setHere(undefined);
      // If it can't be found this time, keep the last place.
      else if (allowed.current || status?.state === "granted") locate().catch(() => {});
    };
    navigator.permissions?.query({ name: "geolocation" }).then(
      (found) => {
        if (stopped) return;
        status = found;
        status.onchange = check;
        check();
      },
      () => {}, // this browser can't say, so it waits for the button
    );
    const timer = setInterval(check, 60_000);
    return () => {
      stopped = true;
      if (status) status.onchange = null;
      clearInterval(timer);
    };
  }, [on, locate]);

  return { here, locate };
}

function getPosition() {
  return new Promise<GeolocationPosition>((found, failed) =>
    navigator.geolocation.getCurrentPosition(found, failed, {
      timeout: 10_000,
      maximumAge: 30_000,
    }),
  );
}

// Whether they could be at this place, as far as the device can tell.
export function isAt(here: Here, place: Place) {
  return metresBetween(here, place) <= Math.max(150, here.accuracy);
}

// In a straight line. This is only for "is it the same place?", as Python does the routes.
function metresBetween(a: Place, b: Place) {
  const toRadians = Math.PI / 180;
  const north = (b.lat - a.lat) * toRadians;
  const east = (b.lng - a.lng) * toRadians * Math.cos(((a.lat + b.lat) / 2) * toRadians);
  return Math.hypot(north, east) * 6_371_000;
}
