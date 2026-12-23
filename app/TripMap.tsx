"use client";

import dynamic from "next/dynamic";
import { useMemo, useState } from "react";
import { formatLength } from "./format";
import PlaceSearch from "./PlaceSearch";
import type { Place, SavedEvent, TravelMode } from "./requests";
import type { useTrip } from "./useTrip";

const LeafletMap = dynamic(() => import("./LeafletMap"), { ssr: false });

const modes: { mode: TravelMode; label: string }[] = [
  { mode: "walk", label: "Walk" },
  { mode: "bike", label: "Bike" },
  { mode: "drive", label: "Drive" },
];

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
  onFrom: (place?: Place) => void;
  onMode: (mode: TravelMode) => void;
  onEdit: (event: SavedEvent) => void;
}) {
  const [text, setText] = useState("");
  const [locating, setLocating] = useState(false);
  const [locationError, setLocationError] = useState<string>();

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
    setText(place.name);
    setLocationError(undefined);
    onFrom(place);
  }

  function locate() {
    setLocating(true);
    setLocationError(undefined);
    navigator.geolocation.getCurrentPosition(
      ({ coords }) => {
        setLocating(false);
        start({ name: "My location", lat: coords.latitude, lng: coords.longitude });
      },
      () => {
        setLocating(false);
        setLocationError(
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
                text={text}
                placeholder="Starting place"
                onType={(typed) => {
                  setText(typed);
                  onFrom(undefined);
                }}
                onPick={start}
              />
            </div>
          </div>
          <button
            type="button"
            onClick={() => !locating && locate()}
            className="h-11 border border-[#767676] px-4 whitespace-nowrap max-md:w-full"
          >
            {locating ? "Finding you..." : "Use my location"}
          </button>
        </div>
        {locationError && <p role="alert">{locationError}</p>}

        <div className="mt-2 flex flex-wrap items-center gap-x-4 gap-y-2">
          <div role="group" aria-label="How you're travelling" className="flex max-md:w-full">
            {modes.map((option) => (
              <button
                key={option.mode}
                type="button"
                aria-pressed={option.mode === mode}
                onClick={() => onMode(option.mode)}
                className={`-ml-px h-11 border border-[#767676] px-4 first:ml-0 max-md:flex-1 ${
                  option.mode === mode ? "bg-ink text-white" : ""
                }`}
              >
                {option.label}
              </button>
            ))}
          </div>
          <div role="status">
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
                {formatLength(way.trip.minutes)}, {way.trip.km} km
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

      <div className="relative min-h-80 flex-1 bg-[#e6e6e2]">
        <div className="absolute inset-0">
          <LeafletMap start={from} end={end} line={way.trip?.line} />
        </div>
      </div>
    </section>
  );
}
