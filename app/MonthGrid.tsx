"use client";

import { useState } from "react";
import { formatDate, toDay } from "./format";
import type { SavedEvent } from "./requests";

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

  return (
    <>
      <div className="flex items-center">
        <h2 className="text-[1.625rem]/8">
          {first.toLocaleDateString("en-US", { month: "long", year: "numeric" })}
        </h2>
        <Arrow label="Previous month" onClick={() => setOffset(offset - 1)}>
          <path d="M15 5l-7 7 7 7" />
        </Arrow>
        <Arrow label="Next month" onClick={() => setOffset(offset + 1)}>
          <path d="M9 5l7 7-7 7" />
        </Arrow>
        <button onClick={onAdd} className="ml-auto h-12 shrink-0 bg-ink px-5.5 whitespace-nowrap text-white">
          Add event
        </button>
      </div>

      <div aria-hidden="true" className="mt-3.5 grid grid-cols-7 text-sm text-quiet">
        {weekdays.map((weekday) => (
          <p key={weekday} className="px-2">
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
              style={index === 0 ? { gridColumnStart: first.getDay() + 1 } : undefined}
            >
              <button
                aria-label={[formatDate(date), ...titles].join(", ")}
                aria-pressed={day === picked}
                title={titles.join(", ") || undefined}
                onClick={() => onPick(day)}
                className={[
                  "flex h-14 w-full cursor-pointer border-2 px-1.5 pt-1.5 text-lg md:h-23.5",
                  day === picked ? "border-accent" : "border-transparent",
                  titles.length ? "bg-neutral-200" : "",
                  day < toDay(today) ? "text-[#6b6b6b]" : "",
                ].join(" ")}
              >
                {index + 1}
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
