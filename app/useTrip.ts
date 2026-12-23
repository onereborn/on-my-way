"use client";

import { useEffect, useMemo, useState } from "react";
import {
  errorMessage,
  getTrip,
  type Place,
  type SavedEvent,
  type TravelMode,
  type Trip,
} from "./requests";

type Answer = { asked: string; event: string; trip?: Trip; error?: string };

// An event's spot on the map, as somewhere to start from.
export function usePlaceOf(event?: SavedEvent): Place | undefined {
  const { place, lat, lng } = event ?? {};
  return useMemo(
    () =>
      place === undefined || lat === undefined || lng === undefined
        ? undefined
        : { name: place, lat, lng },
    [place, lat, lng],
  );
}

// The way to an event, once it has a spot on the map and there is a starting place.
export function useTrip(event: SavedEvent | undefined, from: Place | undefined, mode: TravelMode) {
  const [answer, setAnswer] = useState<Answer>();
  const [tries, setTries] = useState(0);

  const id = event?.lat === undefined ? undefined : event.id;
  // The page reloads its events every minute, so compare what matters, not the object.
  const eventKey = [id, event?.start, event?.lat, event?.lng].join(" ");
  const asked = [eventKey, from?.lat, from?.lng, mode, tries].join(" ");

  useEffect(() => {
    if (!id || !from) return;
    let current = true;
    getTrip(id, from, mode).then(
      (trip) => current && setAnswer({ asked, event: eventKey, trip }),
      (reason) =>
        current && setAnswer({ asked, event: eventKey, error: errorMessage(reason) }),
    );
    return () => {
      current = false;
    };
  }, [id, from, mode, asked, eventKey]);

  const active = id !== undefined && from !== undefined;
  const finding = active && answer?.asked !== asked;
  return {
    finding,
    // While a new way to the same event is being found, keep showing the last one.
    trip: active && answer?.event === eventKey ? answer.trip : undefined,
    error: active && !finding ? answer?.error : undefined,
    retry: () => setTries(tries + 1),
  };
}
