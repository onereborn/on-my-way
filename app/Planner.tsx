"use client";

import { useCallback, useEffect, useState } from "react";
import {
  deleteEvent,
  errorMessage,
  getClashes,
  getLeaveBy,
  listEvents,
  type Clash,
  type Place,
  type SavedEvent,
  type TravelMode,
} from "./requests";
import Box from "./Box";
import DayPanel from "./DayPanel";
import EventDialog from "./EventDialog";
import { toDay } from "./format";
import MonthGrid from "./MonthGrid";
import NextUp from "./NextUp";
import TripMap from "./TripMap";
import { useNow } from "./useNow";
import { useTrip } from "./useTrip";

type Plan = {
  events: SavedEvent[];
  clashes: Clash[];
  next?: SavedEvent;
  leaveBy?: string;
};

async function loadPlan(): Promise<Plan> {
  const events = await listEvents(); // already in time order
  const now = new Date();
  const next = events.find((event) => new Date(event.start) > now);
  const [clashes, leaveBy] = await Promise.all([
    getClashes(events),
    next && getLeaveBy(next),
  ]);
  return { events, clashes, next, leaveBy };
}

export default function Planner() {
  const [plan, setPlan] = useState<Plan>();
  const [error, setError] = useState<string>();
  const [picked, setPicked] = useState<string>(); // a day, like "2027-01-08"
  const [form, setForm] = useState<SavedEvent | "new">();
  const [from, setFrom] = useState<Place>(); // where the trip on the map starts
  const [mode, setMode] = useState<TravelMode>("walk");
  const way = useTrip(plan?.next, from, mode);
  const now = useNow();

  const refresh = useCallback(
    () =>
      loadPlan().then(
        (loaded) => {
          setPlan(loaded);
          setError(undefined);
        },
        (reason) => setError(errorMessage(reason)),
      ),
    [],
  );

  // Load now, then every minute so "next event" stays right.
  useEffect(() => {
    refresh();
    const timer = setInterval(refresh, 60_000);
    return () => clearInterval(timer);
  }, [refresh]);

  async function remove(event: SavedEvent) {
    if (!confirm(`Delete "${event.title}"?`)) return;
    try {
      await deleteEvent(event.id);
      await refresh();
    } catch (reason) {
      setError(errorMessage(reason));
    }
  }

  // Until a day is picked, show the next event's day, or today.
  const day = picked ?? plan?.next?.start.slice(0, 10) ?? (now && toDay(now));

  return (
    <>
      {error && (
        <p role="alert" className="sticky top-0 z-10 border-b border-line bg-white p-4">
          {error}{" "}
          <button onClick={refresh} className="underline">
            Try again
          </button>
        </p>
      )}

      <div className="flex min-h-[64dvh] flex-col md:flex-row">
        <NextUp
          loading={!plan && !error}
          empty={plan !== undefined && !plan.next}
          next={plan?.next}
          // The map's time when there is a way there, or else the typed-in time.
          leaveBy={way.trip?.leaveBy ?? plan?.leaveBy}
          travelMinutes={way.trip?.minutes ?? plan?.next?.travelMinutes ?? 0}
        />
        <TripMap
          next={plan?.next}
          empty={plan !== undefined && !plan.next}
          from={from}
          mode={mode}
          way={way}
          onFrom={setFrom}
          onMode={setMode}
          onEdit={setForm}
        />
      </div>

      <div className="flex flex-1 flex-col md:flex-row">
        <section
          aria-label="Calendar"
          className="border-line p-4 pt-5 max-md:border-b md:pt-7 md:w-[64%] md:border-r lg:pr-12"
        >
          {plan?.clashes.map((clash) => (
            <p
              key={`${clash.firstId} ${clash.secondId}`}
              className="mb-4 border border-line p-2"
            >
              Clash: {clash.message}
            </p>
          ))}
          {now && day && (
            <MonthGrid
              events={plan?.events ?? []}
              today={now}
              picked={day}
              onPick={setPicked}
              onAdd={() => setForm("new")}
            />
          )}
        </section>

        <div className="md:w-[36%]">
          {day && (
            <DayPanel
              day={day}
              events={plan?.events.filter((event) => event.start.startsWith(day))}
              nextId={plan?.next?.id}
              nextLeaveBy={way.trip?.leaveBy}
              onEdit={setForm}
              onDelete={remove}
            />
          )}
          {/* The backend has no friends or invites yet, so these are always blank. */}
          <Box title="Invites">
            <p className="mt-1 text-quiet">
              No invites right now. New ones show up here.
            </p>
          </Box>
          <Box title="Friends list">
            <p className="mt-1 text-quiet">
              Add a friend to start inviting them to events.
            </p>
          </Box>
        </div>
      </div>

      {form && (
        <EventDialog
          event={form === "new" ? undefined : form}
          day={picked ?? (now && toDay(now))}
          onClose={() => setForm(undefined)}
          onSaved={refresh}
        />
      )}
    </>
  );
}
