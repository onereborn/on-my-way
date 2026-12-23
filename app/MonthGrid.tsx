"use client";

import { useState } from "react";
import { formatDate, toDay } from "./format";
import type { SavedEvent } from "./requests";
import { useSettings } from "./settings";

const weekdays = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];

export default function MonthGrid({
  events,
  today,
  picked,
  onPick,
  onAdd,
}: {
  events: SavedEvent[];
  today: Date;
  picked: string; // a day, like "2027-01-08"
  onPick: (day: string) => void;
  onAdd: () => void;
}) {
  // Months away from this one: 0 is this month, 1 is next month.
  const [offset, setOffset] = useState(0);
  const first = new Date(today.getFullYear(), today.getMonth() + offset, 1);
  const year = first.getFullYear();
  const month = first.getMonth();
  const dayCount = new Date(year, month + 1, 0).getDate();
  const weekStart = useSettings().weekStart === "monday" ? 1 : 0;

  return (
    <>
      {/* On a phone, Add event gets its own full-width row. */}
      <div className="flex items-center max-md:flex-wrap">
        <h2 className="text-[1.625rem]/8 max-md:mr-auto">
          {first.toLocaleDateString("en-US", { month: "long", year: "numeric" })}
        </h2>
        <Arrow label="Previous month" onClick={() => setOffset(offset - 1)}>
          <path d="M15 5l-7 7 7 7" />
        </Arrow>
        <Arrow label="Next month" onClick={() => setOffset(offset + 1)}>
          <path d="M9 5l7 7-7 7" />
        </Arrow>
        <button onClick={onAdd} className="ml-auto h-12 shrink-0 bg-ink px-5.5 whitespace-nowrap text-white max-md:mt-2 max-md:w-full">
          Add event
        </button>
      </div>

      <div aria-hidden="true" className="mt-3.5 grid grid-cols-7 text-sm text-quiet">
        {[...weekdays.slice(weekStart), ...weekdays.slice(0, weekStart)].map((weekday) => (
          <p key={weekday} className="text-center md:px-2 md:text-left">
            {weekday}
          </p>
        ))}
      </div>
      <ol className="mt-1 grid grid-cols-7">
        {Array.from({ length: dayCount }, (_, index) => {
          const date = new Date(year, month, index + 1);
          const day = toDay(date);
          const titles = events
            .filter((event) => event.start.startsWith(day))
            .map((event) => event.title);
          return (
            <li
              key={day}
              style={
                index === 0
                  ? { gridColumnStart: ((first.getDay() - weekStart + 7) % 7) + 1 }
                  : undefined
              }
            >
              <button
                aria-label={[formatDate(date), ...titles].join(", ")}
                aria-pressed={day === picked}
                title={titles.join(", ") || undefined}
                onClick={() => onPick(day)}
                className={[
                  "relative flex h-12 w-full cursor-pointer items-center justify-center border-2 text-lg",
                  "md:h-23.5 md:items-start md:justify-start md:px-1.5 md:pt-1.5",
                  day === picked ? "border-accent" : "border-transparent",
                  titles.length ? "bg-neutral-200" : "",
                  day < toDay(today) ? "text-[#6b6b6b]" : "",
                ].join(" ")}
              >
                {index + 1}
                {/* Under the number, and placed so the number doesn't move. */}
                {titles.length > 0 && (
                  <span className="absolute bottom-0.5 left-1/2 size-2 -translate-x-1/2 rounded-full bg-accent md:top-9 md:left-2 md:translate-x-0" />
                )}
              </button>
            </li>
          );
        })}
      </ol>
    </>
  );
}

function Arrow({
  label,
  onClick,
  children,
}: {
  label: string;
  onClick: () => void;
  children: React.ReactNode;
}) {
  return (
    <button aria-label={label} onClick={onClick} className="ml-1 p-3 first-of-type:ml-5.5">
      <svg
        aria-hidden="true"
        viewBox="0 0 24 24"
        className="size-5 fill-none stroke-current"
        strokeWidth="2.5"
      >
        {children}
      </svg>
    </button>
  );
}
