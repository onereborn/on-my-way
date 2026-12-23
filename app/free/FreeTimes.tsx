"use client";

import Link from "next/link";
import { useLayoutEffect, useMemo, useState } from "react";
import Choices from "../Choices";
import EventDialog from "../EventDialog";
import type { Draft } from "../EventForm";
import { formatDate, formatTime as toTime, toDay } from "../format";
import FriendTicks from "../FriendTicks";
import MinutesField from "../MinutesField";
import { usePlan } from "../PlanProvider";
import { findFreeTimes, type FreeTime, type SavedEvent } from "../requests";
import { useFormatTime, useSettings } from "../settings";
import { useLoad } from "../useLoad";
import { useNow } from "../useNow";

// Only look at this part of each day.
const DAY_START = "09:00";
const DAY_END = "21:00";
const LONGEST = 12 * 60; // the minutes between them

const FIVE_MINUTES = 5 * 60_000;

const choices = [
  { value: "this", label: "This week" },
  { value: "next", label: "Next week" },
  { value: "pick", label: "Pick dates" },
] as const;

// Pick some friends, and it lists the times when everyone is free.
export default function FreeTimes() {
  const { plan, error: planError, refresh } = usePlan();
  const friends = plan?.people.friends;
  const formatTime = useFormatTime();
  const mondayFirst = useSettings().weekStart === "monday";
  const now = useNow();

  const [ticked, setTicked] = useState<string[]>([]);
  const [minutes, setMinutes] = useState(60);
  const [when, setWhen] = useState<(typeof choices)[number]["value"]>("this");
  const [firstPicked, setFirstPicked] = useState<string>(); // like "2027-01-08"
  const [lastPicked, setLastPicked] = useState<string>();
  const [draft, setDraft] = useState<Draft>(); // the event being added, if any
  const [added, setAdded] = useState<SavedEvent>();

  // Next.js keeps this page as it was when another one opens, so clear these for the
  // next person to log in.
  useLayoutEffect(
    () => () => {
      setDraft(undefined);
      setAdded(undefined);
    },
    [],
  );

  // The friends list reloads every minute, and the free times reload with it.
  const usernames = useMemo(
    () => friends?.map((friend) => friend.username).filter((name) => ticked.includes(name)) ?? [],
    [friends, ticked],
  );

  let start = "";
  let end = "";
  if (now) {
    const daysIn = (now.getDay() - (mondayFirst ? 1 : 0) + 7) % 7; // since the week started
    const [first, last] = {
      this: [addDays(now, 0), addDays(now, 6 - daysIn)],
      next: [addDays(now, 7 - daysIn), addDays(now, 13 - daysIn)],
      pick: [firstPicked ?? addDays(now, 0), lastPicked ?? addDays(now, 6)],
    }[when];
    const soon = new Date(Math.ceil(now.getTime() / FIVE_MINUTES) * FIVE_MINUTES);
    const soonest = `${toDay(soon)}T${toTime(soon, "24")}`;
    // Times that have gone are no use. These are blank while a date is half typed.
    if (first && last) {
      start = `${first}T00:00` > soonest ? `${first}T00:00` : soonest;
      end = `${last}T23:59`;
    }
  }

  let problem: string | undefined;
  if (usernames.length === 0) problem = "Tick the friends you want to see.";
  else if (usernames.length > 20) problem = "Tick up to 20 friends at a time.";
  else if (minutes < 5 || minutes > LONGEST) problem = "Pick a length from 5 min to 12 hours.";
  else if (start >= end) problem = "Check the days you picked.";

  const asked = [...usernames, minutes, start, end].join(" ");
  const load = useMemo(() => {
    if (problem) return undefined;
    const search = { usernames, minutes, start, end, dayStart: DAY_START, dayEnd: DAY_END };
    return async () => ({ asked, times: await findFreeTimes(search) });
  }, [problem, usernames, minutes, start, end, asked]);
  const { value: answer, error: loadError } = useLoad(load);
  const error = planError ?? (problem ? undefined : loadError);

  if (!now) return null;
  return (
    <>
      <div className="mt-6 space-y-5">
        <FriendTicks
          label="Who"
          hint="You're always counted too."
          ticked={ticked}
          onChange={setTicked}
        />
        <div>
          <label htmlFor="how-long">How long</label>
          <MinutesField id="how-long" minutes={minutes} onChange={setMinutes} />
        </div>
        <div>
          <p>When</p>
          <Choices
            label="When"
            options={choices}
            value={when}
            onChange={setWhen}
            className="*:flex-1 *:px-1"
          />
        </div>
        {when === "pick" && (
          <div className="grid grid-cols-2 gap-4">
            <DateField
              label="First day"
              value={firstPicked ?? addDays(now, 0)}
              onChange={setFirstPicked}
            />
            <DateField
              label="Last day"
              value={lastPicked ?? addDays(now, 6)}
              onChange={setLastPicked}
            />
          </div>
        )}
      </div>

      <section aria-label="Free times" className="mt-8 border-t border-line pt-6">
        {added && (
          <p role="status" className="mb-6 wrap-anywhere">
            Added {added.title} on {formatDate(added.start)}.{" "}
            <Link href="/" className="underline">
              See your calendar
            </Link>
          </p>
        )}
        {error && (
          <p role="alert">
            {error}{" "}
            <button type="button" onClick={refresh} className="underline">
              Try again
            </button>
          </p>
        )}
        {problem && friends && friends.length > 0 && <p className="text-quiet">{problem}</p>}
        {!problem && !error && !answer && <p className="text-quiet">Looking...</p>}
        {!problem && !loadError && answer && (
          <>
            <p className="text-quiet">
              {answer.times.length > 0
                ? `You're all free at these times. It only looks between ${formatTime(`${toDay(now)}T${DAY_START}`)} and ${formatTime(`${toDay(now)}T${DAY_END}`)}.`
                : "There's no time when you're all free. Try a shorter time, or other days."}
            </p>
            {groupByDay(answer.times).map(([day, times]) => (
              <div key={day} className="mt-6">
                <h2 className="text-xl">{formatDate(`${day}T00:00`)}</h2>
                <ul className="mt-2 space-y-2">
                  {times.map((time) => (
                    <li key={time.start} className="flex items-center justify-between gap-4">
                      <p>
                        {formatTime(time.start)} to {formatTime(time.end)}
                      </p>
                      <button
                        type="button"
                        aria-label={`Add event on ${formatDate(time.start)} at ${formatTime(time.start)}`}
                        // These are for the last search until the new one is back.
                        disabled={answer.asked !== asked}
                        onClick={() =>
                          setDraft({ day, time: time.start.slice(11), minutes, invited: usernames })
                        }
                        className="h-11 shrink-0 border border-edge px-4"
                      >
                        Add event
                      </button>
                    </li>
                  ))}
                </ul>
              </div>
            ))}
          </>
        )}
      </section>

      {draft && (
        <EventDialog
          draft={draft}
          onSaved={setAdded}
          onClose={() => {
            setDraft(undefined);
            refresh();
          }}
        />
      )}
    </>
  );
}

function DateField({
  label,
  value,
  onChange,
}: {
  label: string;
  value: string;
  onChange: (day: string) => void;
}) {
  return (
    <label>
      {label}
      <input
        type="date"
        value={value}
        onChange={(change) => onChange(change.target.value)}
        className="block h-11 w-full border border-field px-2"
      />
    </label>
  );
}

function addDays(date: Date, days: number) {
  return toDay(new Date(date.getFullYear(), date.getMonth(), date.getDate() + days));
}

// They come from Python in time order, and never run past the end of a day.
function groupByDay(times: FreeTime[]) {
  const days = new Map<string, FreeTime[]>();
  for (const time of times) {
    const day = time.start.slice(0, 10);
    days.set(day, [...(days.get(day) ?? []), time]);
  }
  return [...days];
}
