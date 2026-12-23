"use client";

import { useCallback, useEffect, useState } from "react";
import {
  deleteEvent,
  errorMessage,
  getClashes,
  getLeaveBy,
  listEvents,
  type Clash,
  type SavedEvent,
} from "./requests";
import Box from "./Box";
import Clock from "./Clock";
import EventForm from "./EventForm";
import { formatDate, formatTime } from "./format";
import MonthGrid from "./MonthGrid";

const line = "border-neutral-400";

type Plan = {
  now: Date;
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
  return { now, events, clashes, next, leaveBy };
}

export default function Planner() {
  const [plan, setPlan] = useState<Plan>();
  const [error, setError] = useState<string>();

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

  const next = plan?.next;
  const leaveBy = plan?.leaveBy;

  return (
    <div className="flex min-h-0 flex-1">
      <div className={`flex w-[63%] flex-col border-r ${line}`}>
        <Box title="Friends list" className={`h-[31%] shrink-0 border-b ${line}`} />
        <Box title="Calendar" className="flex-1">
          {error && (
            <p role="alert" className={`mt-2 border p-2 ${line}`}>
              {error}{" "}
              <button onClick={refresh} className="underline">
                Try again
              </button>
            </p>
          )}
          {!plan && !error && <p className="mt-2">Loading...</p>}
          {plan && (
            <>
              {plan.clashes.map((clash) => (
                <p
                  key={`${clash.firstId} ${clash.secondId}`}
                  className={`mt-2 border p-2 ${line}`}
                >
                  Clash: {clash.message}
                </p>
              ))}
              <MonthGrid events={plan.events} today={plan.now} />
              <details className="mt-4">
                <summary>Add event</summary>
                <EventForm onAdded={refresh} />
              </details>
              <ul className="mt-4">
                {plan.events.map((event) => (
                  <li
                    key={event.id}
                    className={`flex items-start justify-between gap-2 border-t py-2 ${line}`}
                  >
                    <div>
                      <p>{event.title}</p>
                      <p>
                        {formatDate(event.start)}, {formatTime(event.start)}
                      </p>
                    </div>
                    <button
                      aria-label={`Delete ${event.title}`}
                      onClick={() => remove(event)}
                      className="underline"
                    >
                      Delete
                    </button>
                  </li>
                ))}
              </ul>
            </>
          )}
        </Box>
      </div>

      <div className="flex w-[37%] flex-col">
        <Box title="Invites" className={`h-[31%] shrink-0 border-b ${line}`} />
        <Box title="Next event" className={`flex-1 border-b ${line}`}>
          {next && (
            <>
              <p className="mt-2 text-xl">{next.title}</p>
              <p className="text-neutral-600">{next.place}</p>
              {leaveBy && (
                <p className="mt-4 text-2xl">
                  Leave by{" "}
                  <span className="whitespace-nowrap">{formatTime(leaveBy)}</span>
                  {/* Leaving the day before, for events just after midnight. */}
                  {leaveBy.slice(0, 10) !== next.start.slice(0, 10) &&
                    ` on ${formatDate(leaveBy)}`}
                </p>
              )}
              <p className="text-neutral-600">Starts {formatTime(next.start)}</p>
              <p className="text-neutral-600">{formatDate(next.start)}</p>
            </>
          )}
          {plan && !next && <p className="mt-2">Nothing coming up</p>}
        </Box>
        <Clock />
      </div>
    </div>
  );
}
