"use client";

import { useState } from "react";
import type { SavedEvent } from "./requests";

export default function MonthGrid({
  events,
  today,
}: {
  events: SavedEvent[];
  today: Date;
}) {
  // Months away from this one: 0 is this month, 1 is next month.
  const [offset, setOffset] = useState(0);
  const first = new Date(today.getFullYear(), today.getMonth() + offset, 1);
  const year = first.getFullYear();
  const month = first.getMonth();
  const dayCount = new Date(year, month + 1, 0).getDate();

  const eventsOn = (day: number) =>
    events.filter(
      (event) =>
        new Date(event.start).toDateString() ===
        new Date(year, month, day).toDateString(),
    );

  return (
    <div className="mt-4">
      <div className="flex items-center justify-between text-xl">
        <button aria-label="Previous month" onClick={() => setOffset(offset - 1)}>
          &lt;
        </button>
        <p>
          {first.toLocaleDateString("en-US", { month: "long", year: "numeric" })}
        </p>
        <button aria-label="Next month" onClick={() => setOffset(offset + 1)}>
          &gt;
        </button>
      </div>
      <ol className="mt-2 grid grid-cols-7 gap-1 text-center text-lg">
        {Array.from({ length: dayCount }, (_, index) => {
          const titles = eventsOn(index + 1).map((event) => event.title);
          return (
            <li
              key={index}
              title={titles.join(", ") || undefined}
              style={index === 0 ? { gridColumnStart: first.getDay() + 1 } : undefined}
              className={titles.length ? "bg-neutral-300 py-2" : "py-2"}
            >
              {index + 1}
              {titles.length > 0 && (
                <span className="sr-only">: {titles.join(", ")}</span>
              )}
            </li>
          );
        })}
      </ol>
    </div>
  );
}
