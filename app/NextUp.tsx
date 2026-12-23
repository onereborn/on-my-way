"use client";

import { formatDate, formatLength, toDay } from "./format";
import type { SavedEvent, TravelMode, Trip } from "./requests";
import { useFormatTime, ways } from "./settings";
import { useNow } from "./useNow";

const MINUTE = 60_000;

// The blue panel: always about the next event, whichever day is picked below.
export default function NextUp({
  loading,
  empty,
  next,
  leaveBy,
  travelMinutes,
  following,
  onward,
  mode,
}: {
  loading: boolean;
  empty: boolean; // loaded, with nothing coming up
  next?: SavedEvent;
  leaveBy?: string; // local time from Python, like "2027-01-08T08:30"
  travelMinutes: number; // 0 when nobody knows, so leaveBy is just when it starts
  following?: SavedEvent; // the event straight after this one
  onward?: Trip; // the way there from this one
  mode: TravelMode;
}) {
  const now = useNow();
  const formatTime = useFormatTime();

  return (
    <section
      aria-label="Next event"
      className="flex flex-col bg-accent px-4 pt-6 pb-8 text-white md:w-[30%] md:min-w-104 md:pt-10 md:pb-12"
    >
      <div className="flex flex-wrap justify-between gap-x-6 text-lg">
        {next && now && (
          <p className="wrap-anywhere">
            {next.title} at {next.place}, {dayName(next.start, now)}
          </p>
        )}
        <p>{now ? `Now ${formatTime(now)}, ${formatDate(now)}` : "\u00a0"}</p>
      </div>

      {loading && <p className="mt-4 text-3xl">Loading...</p>}
      {empty && <p className="mt-4 text-3xl">Nothing coming up</p>}
      {next && leaveBy && now && (
        <>
          <h2 className="mt-3 text-[clamp(3.5rem,4.7vw,6rem)] leading-none md:mt-4">
            {travelMinutes > 0 ? "Leave by" : "Starts at"}{" "}
            <span className="block whitespace-nowrap">{formatTime(leaveBy)}</span>
          </h2>
          {/* Leaving the day before, for events just after midnight. */}
          {leaveBy.slice(0, 10) !== next.start.slice(0, 10) && (
            <p className="mt-2 text-xl">on {formatDate(leaveBy)}</p>
          )}
          <Countdown now={now} leaveBy={leaveBy} travelling={travelMinutes > 0} />
          <Timeline event={next} leaveBy={leaveBy} travelMinutes={travelMinutes} />
          {following && (
            <div className="mt-6 border-t border-white/40 pt-4 wrap-anywhere">
              <p className="text-xl">
                Then {following.title} at {formatTime(following.start)}
              </p>
              {onward && (
                <p>
                  {formatLength(onward.minutes)} {ways[mode]} from {next.title}, so leave by{" "}
                  {formatTime(onward.leaveBy)}
                </p>
              )}
            </div>
          )}
        </>
      )}
    </section>
  );
}

function Countdown({
  now,
  leaveBy,
  travelling,
}: {
  now: Date;
  leaveBy: string;
  travelling: boolean;
}) {
  const minutes = Math.round((new Date(leaveBy).getTime() - now.getTime()) / MINUTE);
  if (minutes <= 0) {
    return <p className="mt-5 text-4xl md:mt-7">{travelling ? "Leave now" : "Starting now"}</p>;
  }

  return (
    <div className="mt-5 md:mt-7">
      <p className="text-4xl">{formatLength(minutes)}</p>
      <p className="text-lg">{travelling ? "until you leave" : "until it starts"}</p>
    </div>
  );
}

function Timeline({
  event,
  leaveBy,
  travelMinutes,
}: {
  event: SavedEvent;
  leaveBy: string;
  travelMinutes: number;
}) {
  const formatTime = useFormatTime();

  return (
    <ol className="mt-auto flex pt-7 md:pt-10">
      {travelMinutes > 0 && (
        <Step
          time={formatTime(leaveBy)}
          label={`Travel, ${formatLength(travelMinutes)}`}
          marker={<span className="size-5.5 rounded-full bg-white" />}
        />
      )}
      <Step
        last
        time={formatTime(event.start)}
        label={`${event.title} starts`}
        marker={
          <svg aria-hidden="true" viewBox="0 0 24 32" className="h-8 w-6">
            <path
              d="M12 0a12 12 0 0 0-12 12c0 7 8 13 12 20 4-7 12-13 12-20A12 12 0 0 0 12 0z"
              className="fill-white"
            />
            <path d="M12 6v7h5" className="fill-none stroke-accent" strokeWidth="2.5" />
          </svg>
        }
      />
    </ol>
  );
}

function Step({
  time,
  label,
  marker,
  last = false,
}: {
  time: string;
  label: string;
  marker: React.ReactNode;
  last?: boolean;
}) {
  return (
    <li className={last ? "" : "min-w-max flex-1"}>
      <div className="flex h-8 items-center">
        {marker}
        {!last && <span className="h-0.75 flex-1 bg-white" />}
      </div>
      <p className="text-xl">{time}</p>
      <p className={last ? "wrap-anywhere" : "pr-4"}>{label}</p>
    </li>
  );
}

function dayName(start: string, now: Date) {
  const day = start.slice(0, 10);
  const tomorrow = new Date(now.getFullYear(), now.getMonth(), now.getDate() + 1);
  if (day === toDay(now)) return "today";
  if (day === toDay(tomorrow)) return "tomorrow";
  return formatDate(start);
}
