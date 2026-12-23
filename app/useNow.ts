"use client";

import { useSyncExternalStore } from "react";

const MINUTE = 60_000;

function everySecond(check: () => void) {
  const timer = setInterval(check, 1000);
  return () => clearInterval(timer);
}

// The time right now on the visitor's own device, to the minute.
// Checked every second, but only redrawn when the minute changes.
// Empty until the page has loaded, as the server's clock may differ.
export function useNow() {
  const minute = useSyncExternalStore(
    everySecond,
    () => Math.floor(Date.now() / MINUTE),
    () => null,
  );
  return minute === null ? undefined : new Date(minute * MINUTE);
}
