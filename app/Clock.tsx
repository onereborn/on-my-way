"use client";

import { useSyncExternalStore } from "react";
import { formatDate, formatTime } from "./format";

const MINUTE = 60_000;

function everySecond(check: () => void) {
  const timer = setInterval(check, 1000);
  return () => clearInterval(timer);
}

// The time right now, from the visitor's own device.
export default function Clock() {
  // Checked every second, but only redrawn when the minute changes.
  // Empty until the page has loaded, as the server's clock may differ.
  const minute = useSyncExternalStore(
    everySecond,
    () => Math.floor(Date.now() / MINUTE),
    () => null,
  );
  const now = minute === null ? null : new Date(minute * MINUTE);

  return (
    <section aria-label="Time and date now" className="shrink-0 p-4">
      <p className="text-xl">{now ? formatTime(now) : "\u00a0"}</p>
      <p className="text-neutral-600">{now ? formatDate(now) : "\u00a0"}</p>
    </section>
  );
}
