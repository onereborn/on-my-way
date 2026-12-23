"use client";

import dynamic from "next/dynamic";
import { useLayoutEffect, useMemo, useState } from "react";
import { saveStartPlace } from "./account";
import Choices from "./Choices";
import { formatDistance, formatLength } from "./format";
import PlaceSearch from "./PlaceSearch";
import { errorMessage, type Place, type SavedEvent, type TravelMode } from "./requests";
import { travelModes, useDark, useSettings } from "./settings";
import type { useTrip } from "./useTrip";

const LeafletMap = dynamic(() => import("./LeafletMap"), { ssr: false });

// The way to the next event, with a bar above it for where from and how.
export default function TripMap({
  next,
  empty,
  from,
  mode,
  way,
  onFrom,
  onMode,
  onEdit,
}: {
  next?: SavedEvent;
  empty: boolean; // loaded, with nothing coming up
  from?: Place;
  mode: TravelMode;
  way: ReturnType<typeof useTrip>;
  onFrom: (place: Place | null) => void;
  onMode: (mode: TravelMode) => void;
  onEdit: (event: SavedEvent) => void;
}) {
  const { distance, theme } = useSettings();
  const dark = useDark();
  const [typed, setTyped] = useState<string>(); // a starting place not picked yet
  const [locating, setLocating] = useState(false);
  const [fromError, setFromError] = useState<string>();

  // Forget what was typed when another page opens, so the next person can't see it.
  useLayoutEffect(() => () => setTyped(undefined), []);

  // Only redraw the pin when it really changes, so the map stays where it was dragged.
  const { title, lat, lng } = next ?? {};
  const end = useMemo(
    () =>
      title === undefined || lat === undefined || lng === undefined
        ? undefined
        : { name: title, lat, lng },
    [title, lat, lng],
  );

  function start(place: Place) {
    setTyped(undefined);
    setFromError(undefined);
    onFrom(place);
  }

  // Saves the place to their account as their home address, so it's still there after a
  // refresh and on their other devices.
  async function pick(place: Place, savedName = place.name) {
    start(place);
    try {
      await saveStartPlace({ ...place, name: savedName });
    } catch (reason) {
      setFromError(`This place wasn't saved for next time. ${errorMessage(reason)}`);
    }
  }

  function locate() {
    setLocating(true);
    setFromError(undefined);
    navigator.geolocation.getCurrentPosition(
      ({ coords }) => {
        setLocating(false);
        // It gets another name when saved, as they won't always be there.
        pick(
          { name: "My location", lat: coords.latitude, lng: coords.longitude },
          "Saved location",
        );
      },
      () => {
        setLocating(false);
        setFromError(
          "Your browser didn't share your location. Search for a starting place instead.",
        );
      },
      { timeout: 10_000, maximumAge: 60_000 },
    );
  }

  return (
    <section aria-label="The way there" className="flex min-w-0 flex-1 flex-col">
      <div className="border-b border-line p-4">
        <div className="flex flex-wrap items-start gap-2">
          <div className="flex min-w-64 flex-1 gap-2">
            <label htmlFor="from" className="leading-11">
              From
            </label>
            <div className="min-w-0 flex-1">
              <PlaceSearch
                id="from"
                text={from?.name ?? typed ?? ""}
                placeholder="Starting place"
                onType={(text) => {
                  setTyped(text);
                  onFrom(null);
                }}
                onPick={(place) => pick(place)}
              />
            </div>
          </div>
          <button
            type="button"
            onClick={() => !locating && locate()}
            className="h-11 border border-edge px-4 whitespace-nowrap max-md:w-full"
          >
            {locating ? "Finding you..." : "Use my location"}
          </button>
        </div>
        {fromError && <p role="alert">{fromError}</p>}

        <div className="mt-2 flex flex-wrap items-center gap-x-4 gap-y-2">
          <Choices
            label="How you're travelling"
            options={travelModes}
            value={mode}
            onChange={onMode}
            className="max-md:w-full max-md:*:flex-1"
          />
          <div role="status" className="wrap-anywhere">
            {empty && "Your next event will show up here."}
            {next && !end && (
              <>
                {next.place} isn&apos;t on the map yet.{" "}
                <button type="button" onClick={() => onEdit(next)} className="underline">
                  Find it
                </button>
              </>
            )}
            {end && !from && "Add a starting place to see the way there."}
            {way.finding && "Finding the way..."}
            {!way.finding && way.trip && (
              <span className="text-xl">
                {formatLength(way.trip.minutes)}, {formatDistance(way.trip.km, distance)}
                {mode === "drive" && (
                  <span className="block text-sm text-quiet">With usual traffic and parking</span>
                )}
              </span>
            )}
            {way.error && (
              <>
                {way.error}{" "}
                <button type="button" onClick={way.retry} className="underline">
                  Try again
                </button>
              </>
            )}
          </div>
        </div>
      </div>

      <div className="relative min-h-80 flex-1 bg-[#e6e6e2] dark:bg-[#232323]">
        <div className="absolute inset-0">
          {/* The key draws the map again in the new colours. */}
          <LeafletMap key={`${theme} ${dark}`} start={from} end={end} line={way.trip?.line} />
        </div>
      </div>
    </section>
  );
}
