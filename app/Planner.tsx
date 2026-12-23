"use client";

import { useLayoutEffect, useState } from "react";
import { declineInvite, deleteEvent, errorMessage, type SavedEvent } from "./requests";
import Box from "./Box";
import DayPanel from "./DayPanel";
import EventDialog from "./EventDialog";
import { toDay } from "./format";
import InviteDialog from "./InviteDialog";
import InviteList from "./InviteList";
import MonthGrid from "./MonthGrid";
import NextUp from "./NextUp";
import PersonRow from "./PersonRow";
import { usePlan } from "./PlanProvider";
import TripMap from "./TripMap";
import { useNow } from "./useNow";

export default function Planner() {
  const {
    plan,
    invites,
    error,
    setError,
    refresh,
    from,
    fromLastEvent,
    usualFrom,
    setFrom,
    locate,
    mode,
    setMode,
    way,
    following,
    onward,
    leaveBy,
    travelMinutes,
  } = usePlan();
  const [picked, setPicked] = useState<string>(); // a day, like "2027-01-08"
  const [form, setForm] = useState<SavedEvent | "new">();
  const [inviting, setInviting] = useState<SavedEvent>(); // who else to invite to it
  const now = useNow();

  // Close whichever window is open. This reloads even if they cancelled, as saving may
  // have stopped halfway.
  function closeWindow() {
    setForm(undefined);
    setInviting(undefined);
    refresh();
  }

  // Next.js keeps this page as it was when another one opens. Close the windows, so the
  // next person to log in doesn't see what was typed in them.
  useLayoutEffect(
    () => () => {
      setForm(undefined);
      setInviting(undefined);
    },
    [],
  );

  async function run(change: () => Promise<void>) {
    try {
      await change();
      await refresh();
    } catch (reason) {
      setError(errorMessage(reason));
    }
  }

  function remove(event: SavedEvent) {
    if (confirm(`Delete "${event.title}"?`)) run(() => deleteEvent(event.id));
  }

  function notGoing({ title, host, hostEventId }: SavedEvent) {
    if (!hostEventId) return;
    if (confirm(`Tell ${host} you're not going to "${title}"? It leaves your calendar too.`)) {
      run(() => declineInvite(hostEventId));
    }
  }

  // Until a day is picked, show the next event's day, or today.
  const day = picked ?? plan?.next?.start.slice(0, 10) ?? (now && toDay(now));

  return (
    <>
      {error && (
        <p role="alert" className="sticky top-0 z-10 border-b border-line bg-paper p-4">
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
          leaveBy={leaveBy}
          travelMinutes={travelMinutes}
          following={following}
          onward={onward}
          mode={mode}
        />
        <TripMap
          next={plan?.next}
          empty={plan !== undefined && !plan.next}
          from={from}
          fromLastEvent={fromLastEvent}
          mode={mode}
          way={way}
          onFrom={setFrom}
          locate={locate}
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
              className="mb-4 border border-line p-2 wrap-anywhere"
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
              events={plan?.events}
              nextId={plan?.next?.id}
              nextLeaveBy={way.trip?.leaveBy}
              from={usualFrom}
              mode={mode}
              onEdit={setForm}
              onInvite={setInviting}
              onDelete={remove}
              onNotGoing={notGoing}
            />
          )}
          <Box title="Invites">
            {invites.length === 0 ? (
              <p className="mt-1 text-quiet">
                No invites right now. New ones show up here.
              </p>
            ) : (
              <InviteList invites={invites} />
            )}
          </Box>
          <Box title="Friends list">
            {plan?.people.friends.length === 0 && (
              <p className="mt-1 text-quiet">
                Add a friend to start inviting them to events.
              </p>
            )}
            {plan && plan.people.friends.length > 0 && (
              <ul className="mt-3 space-y-3">
                {plan.people.friends.map((friend) => (
                  <PersonRow key={friend.username} person={friend} />
                ))}
              </ul>
            )}
          </Box>
        </div>
      </div>

      {form && (
        <EventDialog
          event={form === "new" ? undefined : form}
          draft={{ day: picked ?? (now && toDay(now)) }}
          onClose={closeWindow}
        />
      )}
      {inviting && <InviteDialog event={inviting} onClose={closeWindow} />}
    </>
  );
}
